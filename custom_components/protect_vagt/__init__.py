"""The Protect Vagt integration."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_MINUTES,
    ATTR_PLATE,
    DOMAIN,
    PLATFORMS,
    SERVICE_PAUSE,
    SERVICE_RESUME,
    SERVICE_TEST_PLATE,
)
from .coordinator import ProtectVagtCoordinator

SERVICE_PAUSE_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_MINUTES): vol.All(vol.Coerce(int), vol.Range(min=1, max=1440)),
    }
)

SERVICE_TEST_PLATE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_PLATE): cv.string,
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Protect Vagt from a config entry."""
    coordinator = ProtectVagtCoordinator(hass, entry)
    await coordinator.async_initialize()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Protect Vagt config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: ProtectVagtCoordinator = entry.runtime_data
        await coordinator.async_shutdown()

        remaining = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        ]
        if not remaining:
            hass.services.async_remove(DOMAIN, SERVICE_PAUSE)
            hass.services.async_remove(DOMAIN, SERVICE_RESUME)
            hass.services.async_remove(DOMAIN, SERVICE_TEST_PLATE)
    return unload_ok


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload Protect Vagt when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_register_services(hass: HomeAssistant) -> None:
    """Register Protect Vagt domain services."""
    if not hass.services.has_service(DOMAIN, SERVICE_PAUSE):

        async def _handle_pause(call: ServiceCall) -> None:
            minutes = call.data.get(ATTR_MINUTES)
            for entry in hass.config_entries.async_entries(DOMAIN):
                coordinator: ProtectVagtCoordinator | None = getattr(entry, "runtime_data", None)
                if coordinator is not None:
                    await coordinator.async_pause(minutes)

        hass.services.async_register(
            DOMAIN,
            SERVICE_PAUSE,
            _handle_pause,
            schema=SERVICE_PAUSE_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_RESUME):

        async def _handle_resume(_call: ServiceCall) -> None:
            for entry in hass.config_entries.async_entries(DOMAIN):
                coordinator: ProtectVagtCoordinator | None = getattr(entry, "runtime_data", None)
                if coordinator is not None:
                    await coordinator.async_resume()

        hass.services.async_register(DOMAIN, SERVICE_RESUME, _handle_resume)

    if not hass.services.has_service(DOMAIN, SERVICE_TEST_PLATE):

        async def _handle_test_plate(call: ServiceCall) -> None:
            plate = str(call.data[ATTR_PLATE])
            for entry in hass.config_entries.async_entries(DOMAIN):
                coordinator: ProtectVagtCoordinator | None = getattr(entry, "runtime_data", None)
                if coordinator is not None:
                    await coordinator.async_test_plate(plate)

        hass.services.async_register(
            DOMAIN,
            SERVICE_TEST_PLATE,
            _handle_test_plate,
            schema=SERVICE_TEST_PLATE_SCHEMA,
        )
