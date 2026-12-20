"""Switch platform for Protect Vagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .coordinator import ProtectVagtCoordinator
from .entity import ProtectVagtEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Protect Vagt switch entities."""
    coordinator: ProtectVagtCoordinator = entry.runtime_data
    async_add_entities(
        [
            PersonvagtAktivSwitch(coordinator),
            NummerpladevagtAktivSwitch(coordinator),
        ]
    )


class PersonvagtAktivSwitch(ProtectVagtEntity, RestoreEntity, SwitchEntity):
    """Switch controlling whether Personvagt is active."""

    _attr_icon = "mdi:shield-account"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "personvagt_aktiv", "switch")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None:
            await self.coordinator.async_set_personvagt_enabled(last_state.state != STATE_OFF)

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.personvagt_enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "person_entities": self.coordinator.person_entities,
            "presence_entity": self.coordinator.presence_entity,
            "active_start": self.coordinator.active_start,
            "active_end": self.coordinator.active_end,
            "cooldown_seconds": self.coordinator.cooldown_seconds,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_personvagt_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_personvagt_enabled(False)


class NummerpladevagtAktivSwitch(ProtectVagtEntity, RestoreEntity, SwitchEntity):
    """Switch controlling whether Nummerpladevagt is active."""

    _attr_icon = "mdi:car-shield"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "nummerpladevagt_aktiv", "switch")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None:
            await self.coordinator.async_set_nummerpladevagt_enabled(last_state.state != STATE_OFF)

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.nummerpladevagt_enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "plate_sensor": self.coordinator.plate_sensor,
            "known_plates_count": len(self.coordinator.known_plates),
            "unknown_plate_alert": self.coordinator.unknown_plate_alert,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_nummerpladevagt_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_nummerpladevagt_enabled(False)
