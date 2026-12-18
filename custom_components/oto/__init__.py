"""Unofficial OtO Smart Sprinkler integration (cloud polling)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OtoClient
from .const import CONF_ANCHORS, DOMAIN
from .coordinator import OtoCoordinator
from .frontend import async_register_frontend
from .websocket import async_register

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.BUTTON, Platform.IMAGE]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register(hass)
    await async_register_frontend(hass)
    return True


def _reload_key(options) -> dict:
    # saving the map position from the card should not restart the integration
    return {k: v for k, v in options.items() if k != CONF_ANCHORS}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = OtoClient(async_get_clientsession(hass), entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
    coordinator = OtoCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.reload_key = _reload_key(entry.options)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if _reload_key(entry.options) == getattr(entry.runtime_data, "reload_key", None):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
