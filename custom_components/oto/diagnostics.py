"""Diagnostics download. Credentials, account and device IDs, and the map location are redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_ANCHORS
from .coordinator import OtoConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    "title",
    "unique_id",
    "uid",
    "userId",
    "user_id",
    "localId",
    "deviceSecret",
    "secret",
    "token",
    "idToken",
    "refreshToken",
    "macAddress",
    "mac",
    "ssid",
    "wifiSsid",
    "ip",
    "ipAddress",
    "serialNumber",
    "lat",
    "lon",
    "latitude",
    "longitude",
    "address",
    "timezone",
    "email",
    # the app's push-notification history: not needed to debug, may be personal
    "notification",
    "notificationData",
    "manualUpdateUrl",
}
RECENT_EVENTS = 20


def _scrub(obj: Any, secrets: dict[str, str]) -> Any:
    """Replace identifiers anywhere they appear, including dict keys and inside strings."""
    if isinstance(obj, dict):
        return {_scrub(k, secrets): _scrub(v, secrets) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v, secrets) for v in obj]
    if isinstance(obj, str):
        for value, label in secrets.items():
            if value and value in obj:
                obj = obj.replace(value, label)
        return obj
    return obj


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: OtoConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    secrets: dict[str, str] = {}
    for i, did in enumerate(coordinator.devices, 1):
        secrets[did] = f"**device_{i}**"
    if coordinator.client.uid:
        secrets[coordinator.client.uid] = REDACTED
    if entry.unique_id:
        secrets[entry.unique_id] = REDACTED
    if entry.data.get(CONF_EMAIL):
        secrets[entry.data[CONF_EMAIL]] = REDACTED

    options = dict(entry.options)
    if CONF_ANCHORS in options:
        options[CONF_ANCHORS] = {
            did: {k: (REDACTED if k in ("lat", "lon") else v) for k, v in (a or {}).items()}
            for did, a in options[CONF_ANCHORS].items()
        }

    devices = {
        did: {
            "name": dev.name,
            "watering": dev.watering,
            "status": dev.status,
            "device": dev.raw,
            "zones": dev.zones,
            "event_count": len(dev.events),
            "recent_events": dev.events[-RECENT_EVENTS:],
            "last_watering_start": dev.last_watering_start,
            "last_watering_end": dev.last_watering_end,
        }
        for did, dev in coordinator.devices.items()
    }

    data = {
        "entry": {"title": entry.title, "version": entry.version, "data": dict(entry.data), "options": options},
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception) if coordinator.last_exception else None,
            "update_interval": str(coordinator.update_interval),
        },
        "devices": devices,
    }
    return _scrub(async_redact_data(data, TO_REDACT), secrets)
