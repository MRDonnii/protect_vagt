"""Diagnostics support for Protect Vagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_KNOWN_PLATES, CONF_NOTIFY_SERVICES
from .coordinator import ProtectVagtCoordinator

TO_REDACT = {CONF_KNOWN_PLATES, CONF_NOTIFY_SERVICES, "plate", "owner"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a Protect Vagt config entry."""
    coordinator: ProtectVagtCoordinator = entry.runtime_data
    return {
        "entry": {
            "title": entry.title,
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "state": {
            "personvagt_enabled": coordinator.state.personvagt_enabled,
            "nummerpladevagt_enabled": coordinator.state.nummerpladevagt_enabled,
            "person_detected": coordinator.state.person_detected,
            "unknown_plate_active": coordinator.state.unknown_plate_active,
            "is_paused": coordinator.is_paused,
            "pause_remaining_minutes": coordinator.pause_remaining_minutes,
            "events_today": coordinator.state.events_today,
            "known_plates_count": len(coordinator.known_plates),
            "plate_history_count": len(coordinator.state.plate_history),
        },
    }
