"""Tests for Protect Vagt config flow and options flow."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.protect_vagt.const import (
    CONF_ACTIVE_END,
    CONF_ACTIVE_START,
    CONF_COOLDOWN_SECONDS,
    CONF_KNOWN_PLATES,
    CONF_PAUSE_MINUTES,
    CONF_PERSON_ENTITIES,
    CONF_PLATE_SENSOR,
    CONF_PRESENCE_ENTITY,
    CONF_UNKNOWN_PLATE_ALERT,
    DOMAIN,
)
from tests.conftest import setup_protect_vagt


async def test_user_flow_success_and_single_instance(hass):
    """Test creating an entry via user config flow and blocking duplicates."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_PERSON_ENTITIES: ["binary_sensor.indkorsel_person"],
            CONF_PRESENCE_ENTITY: "alarm_control_panel.hus",
            CONF_PAUSE_MINUTES: 45,
            CONF_COOLDOWN_SECONDS: 60,
            CONF_ACTIVE_START: "22:00",
            CONF_ACTIVE_END: "06:00",
            CONF_PLATE_SENSOR: "sensor.indkorsel_nummerplade",
            CONF_KNOWN_PLATES: "AB12345=Familie",
            CONF_UNKNOWN_PLATE_ALERT: True,
        },
    )
    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Protect Vagt"
    assert result2["options"][CONF_PAUSE_MINUTES] == 45
    assert result2["options"][CONF_KNOWN_PLATES] == "AB12345=Familie"

    # Second instance must abort
    dup = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert dup["type"] is FlowResultType.ABORT
    assert dup["reason"] == "single_instance_allowed"


async def test_user_flow_invalid_time(hass):
    """Test invalid HH:MM validation in user config flow."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_ACTIVE_START: "25:99",
            CONF_ACTIVE_END: "06:00",
        },
    )
    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {"base": "invalid_time"}


async def test_options_flow_updates_whitelist_and_settings(hass):
    """Test updating options via the options flow."""
    entry = await setup_protect_vagt(hass)

    opt_init = await hass.config_entries.options.async_init(entry.entry_id)
    assert opt_init["type"] is FlowResultType.FORM
    assert opt_init["step_id"] == "init"

    # Invalid time first
    bad = await hass.config_entries.options.async_configure(
        opt_init["flow_id"],
        {
            CONF_ACTIVE_START: "bad",
            CONF_ACTIVE_END: "23:59",
        },
    )
    assert bad["type"] is FlowResultType.FORM
    assert bad["errors"] == {"base": "invalid_time"}

    # Valid update
    good = await hass.config_entries.options.async_configure(
        opt_init["flow_id"],
        {
            CONF_PERSON_ENTITIES: ["binary_sensor.forhave_person"],
            CONF_PAUSE_MINUTES: 15,
            CONF_COOLDOWN_SECONDS: 120,
            CONF_ACTIVE_START: "00:00",
            CONF_ACTIVE_END: "23:59",
            CONF_KNOWN_PLATES: "AB12345=Familie, CD67890=Gæst",
            CONF_UNKNOWN_PLATE_ALERT: False,
        },
    )
    assert good["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert entry.options[CONF_PAUSE_MINUTES] == 15
    assert entry.options[CONF_UNKNOWN_PLATE_ALERT] is False
    assert "CD67890=Gæst" in entry.options[CONF_KNOWN_PLATES]
