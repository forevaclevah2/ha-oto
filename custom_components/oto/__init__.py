"""Unofficial OtO Smart Sprinkler integration (cloud polling)."""

from __future__ import annotations

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OtoClient
from .const import CONF_ANCHORS, DOMAIN
from .coordinator import OtoConfigEntry, OtoCoordinator
from .frontend import async_register_frontend
from .websocket import async_register

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.BUTTON, Platform.IMAGE]
ZONE_ENTITY_SUFFIXES = ("_last_run", "_water_now")

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async_register(hass)
    await async_register_frontend(hass)
    return True


def _reload_options(options) -> dict:
    # saving the map position from the card should not restart the integration
    return {k: v for k, v in options.items() if k != CONF_ANCHORS}


async def async_setup_entry(hass: HomeAssistant, entry: OtoConfigEntry) -> bool:
    client = OtoClient(async_get_clientsession(hass), entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD])
    coordinator = OtoCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.reload_options = _reload_options(entry.options)
    _remove_orphan_zone_entities(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Zones and devices come from the OtO app. When one is added or removed there, reload so
    # the entities follow (the zone list refreshes every ~15 minutes).
    layout = coordinator.layout()

    @callback
    def _check_layout() -> None:
        if coordinator.last_update_success and coordinator.layout() != layout:
            hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(coordinator.async_add_listener(_check_layout))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


@callback
def _remove_orphan_zone_entities(hass: HomeAssistant, entry: OtoConfigEntry, coordinator: OtoCoordinator) -> None:
    """Drop per-zone entities whose zone was deleted in the OtO app."""
    ent_reg = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        for did, dev in coordinator.devices.items():
            rest = ent.unique_id.removeprefix(f"{did}_")
            if rest == ent.unique_id:
                continue
            for suffix in ZONE_ENTITY_SUFFIXES:
                zid = rest.removesuffix(suffix)
                if zid != rest and zid not in dev.zone_ids:
                    ent_reg.async_remove(ent.entity_id)


async def _async_options_updated(hass: HomeAssistant, entry: OtoConfigEntry) -> None:
    if _reload_options(entry.options) == getattr(entry.runtime_data, "reload_options", None):
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: OtoConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: OtoConfigEntry, device_entry: dr.DeviceEntry
) -> bool:
    """Allow deleting an OtO that is no longer on the account."""
    coordinator = getattr(entry, "runtime_data", None)
    devices = coordinator.devices if coordinator else {}
    return not any(ident[0] == DOMAIN and ident[1] in devices for ident in device_entry.identifiers)
