"""End-to-end entity, button, switch, service, diagnostics, and unload tests."""

from __future__ import annotations

from custom_components.protect_vagt.const import (
    ATTR_MINUTES,
    ATTR_PLATE,
    CONF_KNOWN_PLATES,
    CONF_PERSISTENT_NOTIFICATIONS,
    DOMAIN,
    SERVICE_PAUSE,
    SERVICE_RESUME,
    SERVICE_TEST_PLATE,
)
from custom_components.protect_vagt.diagnostics import async_get_config_entry_diagnostics
from tests.conftest import setup_protect_vagt

EXPECTED_ENTITIES = {
    "switch.protect_vagt_personvagt_aktiv",
    "switch.protect_vagt_nummerpladevagt_aktiv",
    "binary_sensor.protect_vagt_person_detekteret",
    "binary_sensor.protect_vagt_ukendt_nummerplade",
    "binary_sensor.protect_vagt_pauset",
    "sensor.protect_vagt_seneste_haendelse",
    "sensor.protect_vagt_seneste_nummerplade",
    "sensor.protect_vagt_haendelser_i_dag",
    "button.protect_vagt_pause_30_min",
    "button.protect_vagt_nulstil_pause",
}


async def test_all_entities_created_switches_buttons_services_and_unload(hass):
    """Verify exact entity IDs, switches, buttons, services, diagnostics, and unload."""
    entry = await setup_protect_vagt(
        hass,
        {
            CONF_KNOWN_PLATES: "AB12345=Familie",
            CONF_PERSISTENT_NOTIFICATIONS: False,
        },
    )

    for entity_id in EXPECTED_ENTITIES:
        assert hass.states.get(entity_id) is not None, f"Missing {entity_id}"

    assert hass.states.get("switch.protect_vagt_personvagt_aktiv").state == "on"
    assert hass.states.get("switch.protect_vagt_nummerpladevagt_aktiv").state == "on"
    assert hass.states.get("binary_sensor.protect_vagt_pauset").state == "off"
    assert hass.states.get("sensor.protect_vagt_haendelser_i_dag").state == "0"

    # Toggle switches off and back on
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.protect_vagt_personvagt_aktiv"},
        blocking=True,
    )
    assert hass.states.get("switch.protect_vagt_personvagt_aktiv").state == "off"

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.protect_vagt_personvagt_aktiv"},
        blocking=True,
    )
    assert hass.states.get("switch.protect_vagt_personvagt_aktiv").state == "on"

    # Press pause button -> pauset becomes on
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.protect_vagt_pause_30_min"},
        blocking=True,
    )
    pauset = hass.states.get("binary_sensor.protect_vagt_pauset")
    assert pauset.state == "on"
    assert pauset.attributes["remaining_minutes"] >= 29

    # Press reset pause button -> pauset becomes off
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.protect_vagt_nulstil_pause"},
        blocking=True,
    )
    assert hass.states.get("binary_sensor.protect_vagt_pauset").state == "off"

    # Service pause & resume
    await hass.services.async_call(DOMAIN, SERVICE_PAUSE, {ATTR_MINUTES: 10}, blocking=True)
    assert hass.states.get("binary_sensor.protect_vagt_pauset").state == "on"
    assert hass.states.get("binary_sensor.protect_vagt_pauset").attributes["remaining_minutes"] <= 10

    await hass.services.async_call(DOMAIN, SERVICE_RESUME, {}, blocking=True)
    assert hass.states.get("binary_sensor.protect_vagt_pauset").state == "off"

    # Service test_plate
    await hass.services.async_call(DOMAIN, SERVICE_TEST_PLATE, {ATTR_PLATE: "ZZ99999"}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.protect_vagt_ukendt_nummerplade").state == "on"
    assert hass.states.get("sensor.protect_vagt_seneste_nummerplade").state == "ZZ99999"

    # Diagnostics redacts known plates
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["options"][CONF_KNOWN_PLATES] == "**REDACTED**"
    assert diag["state"]["known_plates_count"] == 1

    # Unload removes services cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not hass.services.has_service(DOMAIN, SERVICE_PAUSE)
    assert not hass.services.has_service(DOMAIN, SERVICE_RESUME)
    assert not hass.services.has_service(DOMAIN, SERVICE_TEST_PLATE)
