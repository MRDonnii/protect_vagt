"""Tests for Protect Vagt Nummerpladevagt behavior."""

from __future__ import annotations

from custom_components.protect_vagt.const import (
    ATTR_PLATE,
    CONF_COOLDOWN_SECONDS,
    CONF_KNOWN_PLATES,
    CONF_NOTIFY_KNOWN_PLATES,
    CONF_NOTIFY_SERVICES,
    CONF_PERSISTENT_NOTIFICATIONS,
    CONF_PLATE_SENSOR,
    CONF_UNKNOWN_PLATE_ALERT,
    DOMAIN,
    SERVICE_TEST_PLATE,
)
from tests.conftest import setup_protect_vagt


async def test_known_and_unknown_plates_via_sensor_and_service(hass):
    """Verify known welcome, unknown alert, normalization, and history."""
    notify_calls = []

    async def _fake_notify(call):
        notify_calls.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_telefon", _fake_notify)
    hass.states.async_set("sensor.indkorsel_nummerplade", "unknown")

    await setup_protect_vagt(
        hass,
        {
            CONF_PLATE_SENSOR: "sensor.indkorsel_nummerplade",
            CONF_KNOWN_PLATES: "AB12345=Familie, CD67890=Gæst",
            CONF_UNKNOWN_PLATE_ALERT: True,
            CONF_NOTIFY_KNOWN_PLATES: True,
            CONF_COOLDOWN_SECONDS: 60,
            CONF_NOTIFY_SERVICES: ["notify.mobile_app_telefon"],
            CONF_PERSISTENT_NOTIFICATIONS: False,
        },
    )

    # Known plate with lowercase/spaces/hyphens -> normalized and welcomed
    hass.states.async_set("sensor.indkorsel_nummerplade", "ab 12-345")
    await hass.async_block_till_done()

    plate_sensor = hass.states.get("sensor.protect_vagt_seneste_nummerplade")
    assert plate_sensor.state == "AB12345"
    assert plate_sensor.attributes["known"] is True
    assert plate_sensor.attributes["owner"] == "Familie"
    assert hass.states.get("binary_sensor.protect_vagt_ukendt_nummerplade").state == "off"
    assert len(notify_calls) == 1
    assert "Familie" in notify_calls[0]["message"]

    # Unknown plate via license_plate attribute -> raises ukendt_nummerplade
    hass.states.async_set(
        "sensor.indkorsel_nummerplade",
        "bil",
        {"license_plate": "xy-98765"},
    )
    await hass.async_block_till_done()

    plate_sensor = hass.states.get("sensor.protect_vagt_seneste_nummerplade")
    assert plate_sensor.state == "XY98765"
    assert plate_sensor.attributes["known"] is False
    assert hass.states.get("binary_sensor.protect_vagt_ukendt_nummerplade").state == "on"
    assert len(plate_sensor.attributes["history"]) == 2
    assert len(notify_calls) == 2

    # Known plate via test_plate service clears unknown alert
    await hass.services.async_call(
        DOMAIN, SERVICE_TEST_PLATE, {ATTR_PLATE: "CD67890"}, blocking=True
    )
    await hass.async_block_till_done()

    plate_sensor = hass.states.get("sensor.protect_vagt_seneste_nummerplade")
    assert plate_sensor.state == "CD67890"
    assert plate_sensor.attributes["owner"] == "Gæst"
    assert hass.states.get("binary_sensor.protect_vagt_ukendt_nummerplade").state == "off"
    assert len(plate_sensor.attributes["history"]) == 3
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "3"


async def test_unknown_plate_alert_disabled_and_switch_off(hass):
    """Verify unknown_plate_alert=False and switch off behavior."""
    hass.states.async_set("sensor.indkorsel_nummerplade", "unknown")
    await setup_protect_vagt(
        hass,
        {
            CONF_PLATE_SENSOR: "sensor.indkorsel_nummerplade",
            CONF_KNOWN_PLATES: "AB12345=Familie",
            CONF_UNKNOWN_PLATE_ALERT: False,
            CONF_PERSISTENT_NOTIFICATIONS: False,
        },
    )

    hass.states.async_set("sensor.indkorsel_nummerplade", "ZZ11111")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.protect_vagt_seneste_nummerplade").state == "ZZ11111"
    assert hass.states.get("binary_sensor.protect_vagt_ukendt_nummerplade").state == "off"

    # Turn off Nummerpladevagt switch -> sensor changes are ignored
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.protect_vagt_nummerpladevagt_aktiv"},
        blocking=True,
    )
    hass.states.async_set("sensor.indkorsel_nummerplade", "QQ22222")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.protect_vagt_seneste_nummerplade").state == "ZZ11111"
