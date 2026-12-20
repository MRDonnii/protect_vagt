"""Coordinator and core logic for Protect Vagt."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time, async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ACTIVE_END,
    CONF_ACTIVE_START,
    CONF_COOLDOWN_SECONDS,
    CONF_KNOWN_PLATES,
    CONF_NOTIFY_KNOWN_PLATES,
    CONF_NOTIFY_SERVICES,
    CONF_PAUSE_MINUTES,
    CONF_PERSISTENT_NOTIFICATIONS,
    CONF_PERSON_ENTITIES,
    CONF_PLATE_SENSOR,
    CONF_PRESENCE_ENTITY,
    CONF_PRESENCE_MODE,
    CONF_UNKNOWN_PLATE_ALERT,
    DEFAULT_ACTIVE_END,
    DEFAULT_ACTIVE_START,
    DEFAULT_COOLDOWN_SECONDS,
    DEFAULT_NOTIFY_KNOWN_PLATES,
    DEFAULT_PAUSE_MINUTES,
    DEFAULT_PERSISTENT_NOTIFICATIONS,
    DEFAULT_UNKNOWN_PLATE_ALERT,
    DOMAIN,
    EVENT_PROTECT_VAGT,
    MAX_PLATE_HISTORY,
    PRESENCE_MODE_ACTIVE_ON,
    PRESENCE_MODE_AUTO,
)
from .models import PlateRecord, ProtectVagtState

_LOGGER = logging.getLogger(__name__)

_NEGATIVE_SENSOR_STATES = {
    "",
    "0",
    "clear",
    "false",
    "idle",
    "none",
    "off",
    "ikke aflæst",
    STATE_UNKNOWN,
    STATE_UNAVAILABLE,
}


def normalize_plate(plate: str) -> str:
    """Normalize a license plate string (uppercase, no spaces or hyphens)."""
    return re.sub(r"[\s-]+", "", plate.strip().upper())


def parse_known_plates(raw: str) -> dict[str, str]:
    """Parse comma- or newline-separated 'PLATE=Owner' entries."""
    result: dict[str, str] = {}
    if not raw:
        return result
    for chunk in re.split(r"[,\n;]+", raw):
        item = chunk.strip()
        if not item:
            continue
        if "=" in item:
            plate_part, owner_part = item.split("=", 1)
            plate = normalize_plate(plate_part)
            owner = owner_part.strip() or "Kendt"
        else:
            plate = normalize_plate(item)
            owner = "Kendt"
        if plate:
            result[plate] = owner
    return result


def parse_hhmm(value: str) -> tuple[int, int] | None:
    """Parse HH:MM (or HH:MM:SS) into (hour, minute), or None if invalid."""
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour, minute


def is_within_time_window(now_local: datetime, start_str: str, end_str: str) -> bool:
    """Check whether local datetime falls within [start_str, end_str]."""
    start = parse_hhmm(start_str)
    end = parse_hhmm(end_str)
    if start is None or end is None:
        return True
    if start == end:
        return True
    current = (now_local.hour, now_local.minute)
    if start < end:
        return start <= current <= end
    return current >= start or current <= end


def is_person_state_active(entity_id: str, state: State | None) -> bool:
    """Determine whether a monitored person entity currently indicates detection."""
    if state is None:
        return False
    val = str(state.state).strip().lower()
    if entity_id.startswith("binary_sensor."):
        return val == STATE_ON
    return val not in _NEGATIVE_SENSOR_STATES


def extract_plate_from_state(state: State | None) -> str:
    """Extract raw license plate text from a sensor state or its attributes."""
    if state is None:
        return ""
    attr_plate = state.attributes.get("license_plate")
    candidate = (
        attr_plate.strip()
        if isinstance(attr_plate, str) and attr_plate.strip()
        else str(state.state).strip()
    )
    if candidate.lower() in _NEGATIVE_SENSOR_STATES:
        return ""
    return normalize_plate(candidate)


def is_presence_armed(state: State | None, mode: str) -> bool:
    """Evaluate whether a presence/alarm entity puts Personvagt in armed mode."""
    if state is None:
        return False
    raw_val = str(state.state).strip().lower()
    if raw_val in (STATE_UNKNOWN, STATE_UNAVAILABLE, "none", ""):
        return False

    entity_id = state.entity_id
    if mode == PRESENCE_MODE_ACTIVE_ON:
        if entity_id.startswith("alarm_control_panel."):
            return raw_val.startswith("armed")
        return raw_val in {STATE_ON, "true", "yes", "away", "not_home"}

    # PRESENCE_MODE_AUTO and PRESENCE_MODE_AWAY share standard HA semantics
    if entity_id.startswith("alarm_control_panel."):
        return raw_val.startswith("armed")
    if entity_id.startswith("zone."):
        try:
            return int(float(raw_val)) == 0
        except ValueError:
            return False
    if entity_id.startswith(("person.", "device_tracker.")):
        return raw_val != "home"
    return raw_val == STATE_OFF


class ProtectVagtCoordinator:
    """Manages state tracking, event handling, pause timers, and notifications."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.signal_name = f"{DOMAIN}_update_{entry.entry_id}"
        self.state = ProtectVagtState()

        self._events_date: date = dt_util.as_local(dt_util.utcnow()).date()
        self._last_person_alert_ts: datetime | None = None
        self._last_plate_seen_ts: dict[str, datetime] = {}
        self._unsub_listeners: list[Callable[[], None]] = []
        self._unsub_pause_timer: Callable[[], None] | None = None

    def _opt(self, key: str, default: Any) -> Any:
        if key in self.entry.options:
            return self.entry.options[key]
        if key in self.entry.data:
            return self.entry.data[key]
        return default

    @property
    def person_entities(self) -> list[str]:
        """Configured camera person detection entities."""
        raw = self._opt(CONF_PERSON_ENTITIES, [])
        if isinstance(raw, list):
            return [str(e).strip() for e in raw if str(e).strip()]
        return []

    @property
    def presence_entity(self) -> str:
        """Optional presence or alarm control panel entity."""
        return str(self._opt(CONF_PRESENCE_ENTITY, "") or "").strip()

    @property
    def presence_mode(self) -> str:
        """Presence evaluation mode."""
        return str(self._opt(CONF_PRESENCE_MODE, PRESENCE_MODE_AUTO) or PRESENCE_MODE_AUTO)

    @property
    def pause_minutes(self) -> int:
        """Configured default pause duration in minutes."""
        try:
            return max(1, int(self._opt(CONF_PAUSE_MINUTES, DEFAULT_PAUSE_MINUTES)))
        except (TypeError, ValueError):
            return DEFAULT_PAUSE_MINUTES

    @property
    def cooldown_seconds(self) -> int:
        """Configured cooldown between alerts in seconds."""
        try:
            return max(0, int(self._opt(CONF_COOLDOWN_SECONDS, DEFAULT_COOLDOWN_SECONDS)))
        except (TypeError, ValueError):
            return DEFAULT_COOLDOWN_SECONDS

    @property
    def active_start(self) -> str:
        """Active window start HH:MM."""
        return str(self._opt(CONF_ACTIVE_START, DEFAULT_ACTIVE_START) or DEFAULT_ACTIVE_START)

    @property
    def active_end(self) -> str:
        """Active window end HH:MM."""
        return str(self._opt(CONF_ACTIVE_END, DEFAULT_ACTIVE_END) or DEFAULT_ACTIVE_END)

    @property
    def plate_sensor(self) -> str:
        """Configured license plate sensor entity ID."""
        return str(self._opt(CONF_PLATE_SENSOR, "") or "").strip()

    @property
    def known_plates(self) -> dict[str, str]:
        """Mapping of normalized known license plates to owner names."""
        return parse_known_plates(str(self._opt(CONF_KNOWN_PLATES, "") or ""))

    @property
    def unknown_plate_alert(self) -> bool:
        """Whether unknown plates raise alerts."""
        return bool(self._opt(CONF_UNKNOWN_PLATE_ALERT, DEFAULT_UNKNOWN_PLATE_ALERT))

    @property
    def notify_known_plates(self) -> bool:
        """Whether known plates send welcome notifications."""
        return bool(self._opt(CONF_NOTIFY_KNOWN_PLATES, DEFAULT_NOTIFY_KNOWN_PLATES))

    @property
    def notify_services(self) -> list[str]:
        """Configured Home Assistant notify service names."""
        raw = self._opt(CONF_NOTIFY_SERVICES, [])
        if isinstance(raw, list):
            return [str(s).strip() for s in raw if str(s).strip()]
        return []

    @property
    def persistent_notifications(self) -> bool:
        """Whether to also create Home Assistant persistent notifications."""
        return bool(self._opt(CONF_PERSISTENT_NOTIFICATIONS, DEFAULT_PERSISTENT_NOTIFICATIONS))

    @property
    def is_paused(self) -> bool:
        """Return True if notifications are currently paused."""
        if self.state.paused_until is None:
            return False
        if dt_util.utcnow() >= self.state.paused_until:
            self.state.paused_until = None
            return False
        return True

    @property
    def pause_remaining_minutes(self) -> int:
        """Return whole/rounded remaining pause minutes."""
        if not self.is_paused or self.state.paused_until is None:
            return 0
        delta = (self.state.paused_until - dt_util.utcnow()).total_seconds()
        return max(0, int((delta + 59) // 60))

    async def async_initialize(self) -> None:
        """Set up state change listeners and initial evaluation."""
        tracked: list[str] = []
        tracked.extend(self.person_entities)
        if self.presence_entity:
            tracked.append(self.presence_entity)
        if self.plate_sensor:
            tracked.append(self.plate_sensor)

        unique_tracked = sorted(set(tracked))
        if unique_tracked:
            self._unsub_listeners.append(
                async_track_state_change_event(self.hass, unique_tracked, self._async_on_state_change)
            )

        self._refresh_person_detected_flag()

    async def async_shutdown(self) -> None:
        """Remove all listeners and timers."""
        while self._unsub_listeners:
            unsub = self._unsub_listeners.pop()
            unsub()
        if self._unsub_pause_timer is not None:
            self._unsub_pause_timer()
            self._unsub_pause_timer = None

    @callback
    def async_notify_entities(self) -> None:
        """Push updated state to all subscribed Protect Vagt entities."""
        async_dispatcher_send(self.hass, self.signal_name)

    def _rollover_day_if_needed(self, now_utc: datetime) -> None:
        today = dt_util.as_local(now_utc).date()
        if today != self._events_date:
            self._events_date = today
            self.state.events_today = 0

    def _refresh_person_detected_flag(self) -> None:
        self.state.person_detected = any(
            is_person_state_active(eid, self.hass.states.get(eid)) for eid in self.person_entities
        )

    def _is_personvagt_armed(self, now_utc: datetime) -> bool:
        if not self.state.personvagt_enabled:
            return False
        now_local = dt_util.as_local(now_utc)
        if not is_within_time_window(now_local, self.active_start, self.active_end):
            return False
        if self.presence_entity:
            return is_presence_armed(self.hass.states.get(self.presence_entity), self.presence_mode)
        return True

    @callback
    def _async_on_state_change(self, event: Event[EventStateChangedData]) -> None:
        """Dispatch monitored entity state changes."""
        entity_id = event.data["entity_id"]
        new_state = event.data["new_state"]
        old_state = event.data["old_state"]

        if entity_id in self.person_entities:
            self.hass.async_create_task(self._async_handle_person_change(entity_id, old_state, new_state))
        elif entity_id == self.plate_sensor:
            self.hass.async_create_task(self._async_handle_plate_change(entity_id, new_state))
        elif entity_id == self.presence_entity:
            self.async_notify_entities()

    async def _async_handle_person_change(
        self,
        entity_id: str,
        old_state: State | None,
        new_state: State | None,
    ) -> None:
        """Process a state change on a monitored person detection entity."""
        self._refresh_person_detected_flag()
        was_active = is_person_state_active(entity_id, old_state)
        is_active = is_person_state_active(entity_id, new_state)

        if not is_active or was_active:
            self.async_notify_entities()
            return

        now_utc = dt_util.utcnow()
        if not self._is_personvagt_armed(now_utc):
            self.async_notify_entities()
            return

        self._rollover_day_if_needed(now_utc)
        self.state.events_today += 1

        friendly = (
            str(new_state.attributes.get("friendly_name"))
            if new_state and new_state.attributes.get("friendly_name")
            else entity_id
        )
        paused = self.is_paused
        cooldown = self.cooldown_seconds
        in_cooldown = (
            self._last_person_alert_ts is not None
            and cooldown > 0
            and (now_utc - self._last_person_alert_ts).total_seconds() < cooldown
        )
        will_notify = not paused and not in_cooldown

        self.state.last_event = f"Person registreret: {friendly}"
        self.state.last_event_attrs = {
            "event_type": "person",
            "entity_id": entity_id,
            "camera": friendly,
            "timestamp": now_utc.isoformat(),
            "paused": paused,
            "in_cooldown": in_cooldown,
            "notified": will_notify,
        }

        self.hass.bus.async_fire(
            EVENT_PROTECT_VAGT,
            {
                "type": "person",
                "entity_id": entity_id,
                "camera": friendly,
                "notified": will_notify,
            },
        )

        if will_notify:
            self._last_person_alert_ts = now_utc
            await self._async_send_notification(
                title="Protect Vagt: Person registreret",
                message=f"Person registreret ved {friendly}.",
                notification_id=f"{DOMAIN}_person",
            )

        self.async_notify_entities()

    async def _async_handle_plate_change(self, entity_id: str, new_state: State | None) -> None:
        """Process a state change on the configured license plate sensor."""
        if not self.state.nummerpladevagt_enabled:
            return
        plate = extract_plate_from_state(new_state)
        if not plate:
            return

        now_utc = dt_util.utcnow()
        cooldown = self.cooldown_seconds
        last_seen = self._last_plate_seen_ts.get(plate)
        if last_seen is not None and cooldown > 0 and (now_utc - last_seen).total_seconds() < cooldown:
            return

        self._last_plate_seen_ts[plate] = now_utc
        await self._async_process_plate(plate=plate, source=entity_id, is_test=False)

    async def async_test_plate(self, plate: str) -> None:
        """Evaluate a license plate manually via service call."""
        normalized = normalize_plate(plate)
        if not normalized:
            return
        await self._async_process_plate(plate=normalized, source="service.test_plate", is_test=True)

    async def _async_process_plate(self, plate: str, source: str, is_test: bool) -> None:
        """Evaluate a plate against known whitelist, update sensors, and notify."""
        now_utc = dt_util.utcnow()
        self._rollover_day_if_needed(now_utc)
        self.state.events_today += 1

        known_map = self.known_plates
        owner = known_map.get(plate, "")
        known = plate in known_map

        record = PlateRecord(
            plate=plate,
            known=known,
            owner=owner,
            timestamp=now_utc,
            source=source,
            is_test=is_test,
        )

        self.state.plate_history.insert(0, record.as_dict())
        del self.state.plate_history[MAX_PLATE_HISTORY:]

        self.state.last_plate = plate
        self.state.last_plate_attrs = {
            "known": known,
            "owner": owner,
            "timestamp": now_utc.isoformat(),
            "source": source,
            "test": is_test,
            "history": list(self.state.plate_history),
        }

        paused = self.is_paused
        if known:
            self.state.unknown_plate_active = False
            self.state.last_event = f"Kendt nummerplade: {plate} ({owner})"
            will_notify = not paused and self.notify_known_plates
            notify_title = "Protect Vagt: Kendt nummerplade"
            notify_msg = f"Velkommen {owner} ({plate})."
        else:
            self.state.unknown_plate_active = self.unknown_plate_alert
            self.state.last_event = f"Ukendt nummerplade: {plate}"
            will_notify = not paused and self.unknown_plate_alert
            notify_title = "Protect Vagt: Ukendt nummerplade"
            notify_msg = f"Ukendt bil registreret: {plate}."

        self.state.last_event_attrs = {
            "event_type": "plate",
            "plate": plate,
            "known": known,
            "owner": owner,
            "source": source,
            "test": is_test,
            "timestamp": now_utc.isoformat(),
            "paused": paused,
            "notified": will_notify,
        }

        self.hass.bus.async_fire(
            EVENT_PROTECT_VAGT,
            {
                "type": "plate",
                "plate": plate,
                "known": known,
                "owner": owner,
                "source": source,
                "test": is_test,
                "notified": will_notify,
            },
        )

        if will_notify:
            await self._async_send_notification(
                title=notify_title,
                message=notify_msg,
                notification_id=f"{DOMAIN}_plate",
            )

        self.async_notify_entities()

    async def async_set_personvagt_enabled(self, enabled: bool) -> None:
        """Enable or disable Personvagt."""
        self.state.personvagt_enabled = enabled
        self.async_notify_entities()

    async def async_set_nummerpladevagt_enabled(self, enabled: bool) -> None:
        """Enable or disable Nummerpladevagt."""
        self.state.nummerpladevagt_enabled = enabled
        if not enabled:
            self.state.unknown_plate_active = False
        self.async_notify_entities()

    async def async_pause(self, minutes: int | None = None) -> None:
        """Pause notifications for the specified number of minutes."""
        duration = max(1, int(minutes if minutes is not None else self.pause_minutes))
        pause_until = dt_util.utcnow() + timedelta(minutes=duration)
        self.state.paused_until = pause_until

        if self._unsub_pause_timer is not None:
            self._unsub_pause_timer()
            self._unsub_pause_timer = None

        self._unsub_pause_timer = async_track_point_in_utc_time(
            self.hass, self._async_on_pause_expired, pause_until
        )
        self.async_notify_entities()

    @callback
    def _async_on_pause_expired(self, _now: datetime) -> None:
        """Clear pause when scheduled timer expires."""
        self._unsub_pause_timer = None
        self.state.paused_until = None
        self.async_notify_entities()

    async def async_resume(self) -> None:
        """Cancel any active pause immediately."""
        if self._unsub_pause_timer is not None:
            self._unsub_pause_timer()
            self._unsub_pause_timer = None
        self.state.paused_until = None
        self.async_notify_entities()

    async def _async_send_notification(
        self,
        title: str,
        message: str,
        notification_id: str,
    ) -> None:
        """Dispatch alerts to persistent notifications and configured notify services."""
        if self.persistent_notifications and self.hass.services.has_service(
            "persistent_notification", "create"
        ):
            try:
                await self.hass.services.async_call(
                    "persistent_notification",
                    "create",
                    {
                        "title": title,
                        "message": message,
                        "notification_id": notification_id,
                    },
                    blocking=False,
                )
            except Exception as err:  # pragma: no cover - defensive logging
                _LOGGER.warning("Failed to create persistent notification: %s", err)

        for full_service in self.notify_services:
            if "." in full_service:
                domain, service = full_service.split(".", 1)
            else:
                domain, service = "notify", full_service
            if not self.hass.services.has_service(domain, service):
                _LOGGER.warning("Notify service %s.%s not available", domain, service)
                continue
            try:
                await self.hass.services.async_call(
                    domain,
                    service,
                    {"title": title, "message": message},
                    blocking=False,
                )
            except Exception as err:  # pragma: no cover - defensive logging
                _LOGGER.warning("Failed to call notify service %s.%s: %s", domain, service, err)
