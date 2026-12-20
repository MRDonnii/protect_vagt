"""Tests for Protect Vagt Personvagt behavior."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

from homeassistant.util import dt as dt_util

from custom_components.protect_vagt.const import (
    CONF_ACTIVE_END,
    CONF_ACTIVE_START,
    CONF_COOLDOWN_SECONDS,
    CONF_NOTIFY_SERVICES,
    CONF_PERSISTENT_NOTIFICATIONS,
    CONF_PERSON_ENTITIES,
    CONF_PRESENCE_ENTITY,
    CONF_PRESENCE_MODE,
    DOMAIN,
    PRESENCE_MODE_ACTIVE_ON,
    SERVICE_PAUSE,
)
from custom_components.protect_vagt.coordinator import is_within_time_window
from tests.conftest import setup_protect_vagt


async def test_personvagt_triggers_cooldown_and_pause(hass):
    """Verify person detection, cooldown suppression, and pause notification gating."""
    notify_calls = []

    async def _fake_notify(call):
        notify_calls.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_telefon", _fake_notify)
    hass.states.async_set("binary_sensor.indkorsel_person", "off", {"friendly_name": "Indkørsel"})
    hass.states.async_set("alarm_control_panel.hus", "armed_away")

    await setup_protect_vagt(
        hass,
        {
            CONF_PERSON_ENTITIES: ["binary_sensor.indkorsel_person"],
            CONF_PRESENCE_ENTITY: "alarm_control_panel.hus",
            CONF_COOLDOWN_SECONDS: 90,
            CONF_ACTIVE_START: "00:00",
            CONF_ACTIVE_END: "23:59",
            CONF_NOTIFY_SERVICES: ["notify.mobile_app_telefon"],
            CONF_PERSISTENT_NOTIFICATIONS: False,
        },
    )

    # First person detection triggers alert + notification
    hass.states.async_set("binary_sensor.indkorsel_person", "on", {"friendly_name": "Indkørsel"})
    await hass.async_block_till_done()

    assert hass.states.get("binary_sensor.protect_vagt_person_detekteret").state == "on"
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "1"
    assert "Indkørsel" in hass.states.get("sensor.protect_vagt_seneste_haendelse").state
    assert len(notify_calls) == 1

    # Clear and re-trigger within cooldown -> event recorded, no second notification
    hass.states.async_set("binary_sensor.indkorsel_person", "off", {"friendly_name": "Indkørsel"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.protect_vagt_person_detekteret").state == "off"

    hass.states.async_set("binary_sensor.indkorsel_person", "on", {"friendly_name": "Indkørsel"})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "2"
    assert len(notify_calls) == 1

    # Advance past cooldown while paused -> notification still suppressed
    await hass.services.async_call(DOMAIN, SERVICE_PAUSE, {"minutes": 30}, blocking=True)
    hass.states.async_set("binary_sensor.indkorsel_person", "off", {"friendly_name": "Indkørsel"})
    await hass.async_block_till_done()

    future = dt_util.utcnow() + timedelta(seconds=120)
    with patch("custom_components.protect_vagt.coordinator.dt_util.utcnow", return_value=future):
        hass.states.async_set("binary_sensor.indkorsel_person", "on", {"friendly_name": "Indkørsel"})
        await hass.async_block_till_done()

    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "3"
    assert len(notify_calls) == 1


async def test_personvagt_respects_presence_and_switch(hass):
    """Verify person detection is ignored when disarmed or switched off."""
    hass.states.async_set("binary_sensor.forhave_person", "off", {"friendly_name": "Forhave"})
    hass.states.async_set("binary_sensor.ingen_hjemme", "off")

    await setup_protect_vagt(
        hass,
        {
            CONF_PERSON_ENTITIES: ["binary_sensor.forhave_person"],
            CONF_PRESENCE_ENTITY: "binary_sensor.ingen_hjemme",
            CONF_PRESENCE_MODE: PRESENCE_MODE_ACTIVE_ON,
            CONF_PERSISTENT_NOTIFICATIONS: False,
        },
    )

    # Presence is off -> not armed -> detection updates live sensor but does not log guard event
    hass.states.async_set("binary_sensor.forhave_person", "on", {"friendly_name": "Forhave"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.protect_vagt_person_detekteret").state == "on"
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "0"

    # Reset and arm presence -> now logs guard event
    hass.states.async_set("binary_sensor.forhave_person", "off", {"friendly_name": "Forhave"})
    hass.states.async_set("binary_sensor.ingen_hjemme", "on")
    await hass.async_block_till_done()

    hass.states.async_set("binary_sensor.forhave_person", "on", {"friendly_name": "Forhave"})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "1"

    # Turn off Personvagt switch -> does not increment
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.protect_vagt_personvagt_aktiv"},
        blocking=True,
    )
    hass.states.async_set("binary_sensor.forhave_person", "off", {"friendly_name": "Forhave"})
    await hass.async_block_till_done()
    hass.states.async_set("binary_sensor.forhave_person", "on", {"friendly_name": "Forhave"})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "1"


def test_overnight_and_same_day_time_windows():
    """Verify time window helper across midnight and daytime ranges."""
    tz = dt_util.DEFAULT_TIME_ZONE
    assert is_within_time_window(datetime(2026, 12, 20, 23, 30, tzinfo=tz), "22:00", "06:00")
    assert is_within_time_window(datetime(2026, 12, 20, 5, 45, tzinfo=tz), "22:00", "06:00")
    assert not is_within_time_window(datetime(2026, 12, 20, 14, 0, tzinfo=tz), "22:00", "06:00")
    assert is_within_time_window(datetime(2026, 12, 20, 12, 0, tzinfo=tz), "08:00", "17:00")
    assert not is_within_time_window(datetime(2026, 12, 20, 19, 0, tzinfo=tz), "08:00", "17:00")
