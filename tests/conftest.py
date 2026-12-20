"""Shared pytest fixtures and helpers for Protect Vagt tests."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.protect_vagt.const import DEFAULT_OPTIONS, DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom_components in all tests."""
    yield


async def setup_protect_vagt(
    hass: HomeAssistant, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    """Create and set up a Protect Vagt config entry."""
    merged = dict(DEFAULT_OPTIONS)
    if options:
        merged.update(options)
    entry = MockConfigEntry(domain=DOMAIN, title="Protect Vagt", data={}, options=merged)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
