"""Config flow and options flow for Protect Vagt."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector as sel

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
    DEFAULT_OPTIONS,
    DEFAULT_PAUSE_MINUTES,
    DEFAULT_PERSISTENT_NOTIFICATIONS,
    DEFAULT_UNKNOWN_PLATE_ALERT,
    DOMAIN,
    NAME,
    PRESENCE_MODE_AUTO,
    PRESENCE_MODES,
)
from .coordinator import parse_hhmm


def _available_notify_services(hass: HomeAssistant) -> list[str]:
    """Return sorted list of available notify.<service> names."""
    services = hass.services.async_services().get("notify", {})
    return sorted(f"notify.{name}" for name in services if name != "persistent_notification")


def _clean_optional_entity(value: Any) -> str:
    """Normalize optional entity selector output to string."""
    if not value:
        return ""
    return str(value).strip()


def _build_common_fields(
    defaults: dict[str, Any],
    hass: HomeAssistant | None = None,
    include_advanced: bool = False,
) -> dict[Any, Any]:
    """Build shared schema fields for ConfigFlow and OptionsFlow."""
    schema: dict[Any, Any] = {
        vol.Optional(
            CONF_PERSON_ENTITIES,
            default=defaults.get(CONF_PERSON_ENTITIES, []),
        ): sel.EntitySelector(
            sel.EntitySelectorConfig(domain=["binary_sensor", "sensor"], multiple=True)
        ),
        vol.Optional(
            CONF_PRESENCE_ENTITY,
            description={"suggested_value": defaults.get(CONF_PRESENCE_ENTITY, "")},
        ): sel.EntitySelector(
            sel.EntitySelectorConfig(
                domain=[
                    "binary_sensor",
                    "alarm_control_panel",
                    "person",
                    "zone",
                    "device_tracker",
                    "input_boolean",
                ]
            )
        ),
        vol.Optional(
            CONF_PAUSE_MINUTES,
            default=defaults.get(CONF_PAUSE_MINUTES, DEFAULT_PAUSE_MINUTES),
        ): sel.NumberSelector(
            sel.NumberSelectorConfig(
                min=1,
                max=1440,
                step=1,
                mode=sel.NumberSelectorMode.BOX,
                unit_of_measurement="min",
            )
        ),
        vol.Optional(
            CONF_COOLDOWN_SECONDS,
            default=defaults.get(CONF_COOLDOWN_SECONDS, DEFAULT_COOLDOWN_SECONDS),
        ): sel.NumberSelector(
            sel.NumberSelectorConfig(min=0, max=3600, step=5, mode=sel.NumberSelectorMode.BOX, unit_of_measurement="s")
        ),
        vol.Optional(
            CONF_ACTIVE_START,
            default=defaults.get(CONF_ACTIVE_START, DEFAULT_ACTIVE_START),
        ): sel.TextSelector(),
        vol.Optional(
            CONF_ACTIVE_END,
            default=defaults.get(CONF_ACTIVE_END, DEFAULT_ACTIVE_END),
        ): sel.TextSelector(),
        vol.Optional(
            CONF_PLATE_SENSOR,
            description={"suggested_value": defaults.get(CONF_PLATE_SENSOR, "")},
        ): sel.EntitySelector(sel.EntitySelectorConfig(domain=["sensor"])),
        vol.Optional(
            CONF_KNOWN_PLATES,
            default=defaults.get(CONF_KNOWN_PLATES, ""),
        ): sel.TextSelector(sel.TextSelectorConfig(multiline=True)),
        vol.Optional(
            CONF_UNKNOWN_PLATE_ALERT,
            default=defaults.get(CONF_UNKNOWN_PLATE_ALERT, DEFAULT_UNKNOWN_PLATE_ALERT),
        ): sel.BooleanSelector(),
    }

    if include_advanced:
        notify_options = _available_notify_services(hass) if hass is not None else []
        current_notify = defaults.get(CONF_NOTIFY_SERVICES, [])
        for svc in current_notify:
            if svc not in notify_options:
                notify_options.append(svc)

        schema.update(
            {
                vol.Optional(
                    CONF_PRESENCE_MODE,
                    default=defaults.get(CONF_PRESENCE_MODE, PRESENCE_MODE_AUTO),
                ): sel.SelectSelector(
                    sel.SelectSelectorConfig(
                        options=PRESENCE_MODES,
                        mode=sel.SelectSelectorMode.DROPDOWN,
                        translation_key="presence_mode",
                    )
                ),
                vol.Optional(
                    CONF_NOTIFY_KNOWN_PLATES,
                    default=defaults.get(CONF_NOTIFY_KNOWN_PLATES, DEFAULT_NOTIFY_KNOWN_PLATES),
                ): sel.BooleanSelector(),
                vol.Optional(
                    CONF_NOTIFY_SERVICES,
                    default=current_notify,
                ): sel.SelectSelector(
                    sel.SelectSelectorConfig(
                        options=notify_options,
                        multiple=True,
                        custom_value=True,
                        mode=sel.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_PERSISTENT_NOTIFICATIONS,
                    default=defaults.get(CONF_PERSISTENT_NOTIFICATIONS, DEFAULT_PERSISTENT_NOTIFICATIONS),
                ): sel.BooleanSelector(),
            }
        )

    return schema


def _normalize_submission(user_input: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Normalize form submission into options dictionary."""
    merged = dict(base)
    merged.update(
        {
            CONF_PERSON_ENTITIES: list(user_input.get(CONF_PERSON_ENTITIES, [])),
            CONF_PRESENCE_ENTITY: _clean_optional_entity(user_input.get(CONF_PRESENCE_ENTITY)),
            CONF_PAUSE_MINUTES: int(user_input.get(CONF_PAUSE_MINUTES, DEFAULT_PAUSE_MINUTES)),
            CONF_COOLDOWN_SECONDS: int(user_input.get(CONF_COOLDOWN_SECONDS, DEFAULT_COOLDOWN_SECONDS)),
            CONF_ACTIVE_START: str(user_input.get(CONF_ACTIVE_START, DEFAULT_ACTIVE_START)).strip(),
            CONF_ACTIVE_END: str(user_input.get(CONF_ACTIVE_END, DEFAULT_ACTIVE_END)).strip(),
            CONF_PLATE_SENSOR: _clean_optional_entity(user_input.get(CONF_PLATE_SENSOR)),
            CONF_KNOWN_PLATES: str(user_input.get(CONF_KNOWN_PLATES, "")).strip(),
            CONF_UNKNOWN_PLATE_ALERT: bool(
                user_input.get(CONF_UNKNOWN_PLATE_ALERT, DEFAULT_UNKNOWN_PLATE_ALERT)
            ),
        }
    )
    if CONF_PRESENCE_MODE in user_input:
        merged[CONF_PRESENCE_MODE] = str(user_input[CONF_PRESENCE_MODE])
    if CONF_NOTIFY_KNOWN_PLATES in user_input:
        merged[CONF_NOTIFY_KNOWN_PLATES] = bool(user_input[CONF_NOTIFY_KNOWN_PLATES])
    if CONF_NOTIFY_SERVICES in user_input:
        merged[CONF_NOTIFY_SERVICES] = list(user_input[CONF_NOTIFY_SERVICES])
    if CONF_PERSISTENT_NOTIFICATIONS in user_input:
        merged[CONF_PERSISTENT_NOTIFICATIONS] = bool(user_input[CONF_PERSISTENT_NOTIFICATIONS])
    return merged


class ProtectVagtConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle initial setup of Protect Vagt."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial configuration step."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: dict[str, str] = {}
        if user_input is not None:
            start_ok = parse_hhmm(str(user_input.get(CONF_ACTIVE_START, DEFAULT_ACTIVE_START)))
            end_ok = parse_hhmm(str(user_input.get(CONF_ACTIVE_END, DEFAULT_ACTIVE_END)))
            if start_ok is None or end_ok is None:
                errors["base"] = "invalid_time"
            else:
                options = _normalize_submission(user_input, dict(DEFAULT_OPTIONS))
                return self.async_create_entry(title=NAME, data={}, options=options)

        defaults = dict(DEFAULT_OPTIONS)
        if user_input:
            defaults.update(user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(_build_common_fields(defaults, include_advanced=False)),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ProtectVagtOptionsFlow:
        """Return the options flow handler."""
        return ProtectVagtOptionsFlow()


class ProtectVagtOptionsFlow(OptionsFlow):
    """Handle Protect Vagt options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure Protect Vagt options and plate whitelist."""
        errors: dict[str, str] = {}
        current = dict(DEFAULT_OPTIONS)
        current.update(self.config_entry.data)
        current.update(self.config_entry.options)

        if user_input is not None:
            start_ok = parse_hhmm(str(user_input.get(CONF_ACTIVE_START, DEFAULT_ACTIVE_START)))
            end_ok = parse_hhmm(str(user_input.get(CONF_ACTIVE_END, DEFAULT_ACTIVE_END)))
            if start_ok is None or end_ok is None:
                errors["base"] = "invalid_time"
            else:
                updated = _normalize_submission(user_input, current)
                return self.async_create_entry(title="", data=updated)

        if user_input:
            current.update(user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                _build_common_fields(current, hass=self.hass, include_advanced=True)
            ),
            errors=errors,
        )
