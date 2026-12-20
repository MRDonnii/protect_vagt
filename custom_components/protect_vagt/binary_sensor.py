"""Binary sensor platform for Protect Vagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import ProtectVagtCoordinator
from .entity import ProtectVagtEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Protect Vagt binary sensor entities."""
    coordinator: ProtectVagtCoordinator = entry.runtime_data
    async_add_entities(
        [
            PersonDetekteretBinarySensor(coordinator),
            UkendtNummerpladeBinarySensor(coordinator),
            PausetBinarySensor(coordinator),
        ]
    )


class PersonDetekteretBinarySensor(ProtectVagtEntity, BinarySensorEntity):
    """Binary sensor indicating whether a person is currently detected."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "person_detekteret", "binary_sensor")

    @property
    def icon(self) -> str:
        return "mdi:account-alert" if self.is_on else "mdi:account-check-outline"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.person_detected

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "monitored_entities": self.coordinator.person_entities,
            "personvagt_aktiv": self.coordinator.state.personvagt_enabled,
        }


class UkendtNummerpladeBinarySensor(ProtectVagtEntity, BinarySensorEntity):
    """Binary sensor indicating an active unknown license plate alert."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "ukendt_nummerplade", "binary_sensor")

    @property
    def icon(self) -> str:
        return "mdi:car-alert" if self.is_on else "mdi:car-check"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.unknown_plate_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "last_plate": self.coordinator.state.last_plate,
            "known_plates_count": len(self.coordinator.known_plates),
            "unknown_plate_alert": self.coordinator.unknown_plate_alert,
        }


class PausetBinarySensor(ProtectVagtEntity, BinarySensorEntity):
    """Binary sensor indicating whether notifications are paused."""

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "pauset", "binary_sensor")

    @property
    def icon(self) -> str:
        return "mdi:bell-sleep" if self.is_on else "mdi:bell-outline"

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_paused

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        paused_until = self.coordinator.state.paused_until
        return {
            "paused_until": paused_until.isoformat() if paused_until is not None else None,
            "remaining_minutes": self.coordinator.pause_remaining_minutes,
        }
