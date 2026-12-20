"""Sensor platform for Protect Vagt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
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
    """Set up Protect Vagt sensor entities."""
    coordinator: ProtectVagtCoordinator = entry.runtime_data
    async_add_entities(
        [
            SenesteHaendelseSensor(coordinator),
            SenesteNummerpladeSensor(coordinator),
            HaendelserIDagSensor(coordinator),
        ]
    )


class SenesteHaendelseSensor(ProtectVagtEntity, SensorEntity):
    """Sensor reporting the most recent security event."""

    _attr_icon = "mdi:history"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "seneste_haendelse", "sensor")

    @property
    def native_value(self) -> str:
        return self.coordinator.state.last_event

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return dict(self.coordinator.state.last_event_attrs)


class SenesteNummerpladeSensor(ProtectVagtEntity, SensorEntity):
    """Sensor reporting the most recent observed license plate and history."""

    _attr_icon = "mdi:card-text-outline"

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "seneste_nummerplade", "sensor")

    @property
    def native_value(self) -> str:
        return self.coordinator.state.last_plate

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = dict(self.coordinator.state.last_plate_attrs)
        if "history" not in attrs:
            attrs["history"] = list(self.coordinator.state.plate_history)
        return attrs


class HaendelserIDagSensor(ProtectVagtEntity, SensorEntity):
    """Sensor counting total Protect Vagt events today."""

    _attr_icon = "mdi:counter"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: ProtectVagtCoordinator) -> None:
        super().__init__(coordinator, "haendelser_i_dag", "sensor")

    @property
    def native_value(self) -> int:
        return self.coordinator.state.events_today
