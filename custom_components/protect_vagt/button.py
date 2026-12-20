"""Button platform for Protect Vagt."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DEFAULT_BUTTON_PAUSE_MINUTES
from .coordinator import ProtectVagtCoordinator
from .entity import ProtectVagtEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Protect Vagt button entities."""
    coordinator: ProtectVagtCoordinator = entry.runtime_data
    async_add_entities(
        [
            Pause30MinButton(coordinator),
            NulstilPauseButton(coordinator),
        ]
    )


class Pause30MinButton(ProtectVagtEntity, ButtonEntity):
    """Button to pause Protect Vagt notifications for 30 minutes."""

    _attr_icon = "mdi:bell-sleep-outline"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "pause_30_min", "button")

    async def async_press(self) -> None:
        await self.coordinator.async_pause(DEFAULT_BUTTON_PAUSE_MINUTES)


class NulstilPauseButton(ProtectVagtEntity, ButtonEntity):
    """Button to cancel any active notification pause immediately."""

    _attr_icon = "mdi:bell-ring-outline"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "nulstil_pause", "button")

    async def async_press(self) -> None:
        await self.coordinator.async_resume()
