"""Websocket commands for the satellite map card."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import CONF_ANCHORS, DOMAIN
from .yardmap import legend, pins_m, wall_line, zone_features


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_map)
    websocket_api.async_register_command(hass, ws_set_anchor)
    websocket_api.async_register_command(hass, ws_clear_anchor)


def _resolve(hass: HomeAssistant, entity_id: str):
    """Map the card's zone-map entity to (config entry, device id)."""
    ent = er.async_get(hass).async_get(entity_id)
    if not ent or ent.platform != DOMAIN or not ent.unique_id.endswith("_zone_map"):
        raise ValueError("not an OtO zone map entity")
    entry = hass.config_entries.async_get_entry(ent.config_entry_id)
    if not entry or not getattr(entry, "runtime_data", None):
        raise ValueError("OtO integration is not loaded")
    did = ent.unique_id.removesuffix("_zone_map")
    if did not in entry.runtime_data.devices:
        raise ValueError("OtO device not found")
    return entry, did


@websocket_api.websocket_command({vol.Required("type"): "oto/map", vol.Required("entity_id"): str})
@callback
def ws_map(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        entry, did = _resolve(hass, msg["entity_id"])
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    dev = entry.runtime_data.devices[did]
    now = dt_util.utcnow()
    connection.send_result(
        msg["id"],
        {
            "name": f"OtO {dev.name}",
            "watering": dev.watering,
            "zones": zone_features(dev.zones, dev.events, now, watering=dev.watering),
            "wall": wall_line([p for z in dev.zones for p in pins_m(z)]),
            "anchor": (entry.options.get(CONF_ANCHORS) or {}).get(did),
            "legend": legend(),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "oto/set_anchor",
        vol.Required("entity_id"): str,
        vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
        vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
        vol.Required("bearing"): vol.All(vol.Coerce(float), vol.Range(min=-720, max=720)),
        vol.Optional("scale", default=1.0): vol.All(vol.Coerce(float), vol.Range(min=0.8, max=1.2)),
    }
)
@websocket_api.require_admin
@callback
def ws_set_anchor(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        entry, did = _resolve(hass, msg["entity_id"])
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    anchor = {
        "lat": round(msg["lat"], 8),
        "lon": round(msg["lon"], 8),
        "bearing": round(msg["bearing"] % 360, 2),
        "scale": round(msg["scale"], 4),
    }
    anchors = {**(entry.options.get(CONF_ANCHORS) or {}), did: anchor}
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_ANCHORS: anchors})
    connection.send_result(msg["id"], {"anchor": anchor})


@websocket_api.websocket_command({vol.Required("type"): "oto/clear_anchor", vol.Required("entity_id"): str})
@websocket_api.require_admin
@callback
def ws_clear_anchor(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        entry, did = _resolve(hass, msg["entity_id"])
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    anchors = {k: v for k, v in (entry.options.get(CONF_ANCHORS) or {}).items() if k != did}
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_ANCHORS: anchors})
    connection.send_result(msg["id"], {"anchor": None})
