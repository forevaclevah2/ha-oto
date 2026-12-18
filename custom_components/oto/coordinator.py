"""Polling coordinator: device status every minute, zones every ~15 minutes."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import OtoApiError, OtoAuthError, OtoClient
from .const import DOMAIN, EVENT_DAYS, EVENTS_WHILE_WATERING_EVERY, STATUS_INTERVAL, ZONE_REFRESH_EVERY

try:  # HA 2026.12+: logged once, at info level, while the cloud is unreachable
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:  # pragma: no cover - older Home Assistant
    UpdateFailedUnreachable = UpdateFailed

_LOGGER = logging.getLogger(__name__)

type OtoConfigEntry = ConfigEntry[OtoCoordinator]


@dataclass
class OtoDevice:
    id: str
    name: str
    raw: dict[str, Any]
    zones: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    status: dict[str, Any] = field(default_factory=dict)
    watering_since: Any = None
    last_watering_start: Any = None
    last_watering_end: Any = None

    @property
    def watering(self) -> bool:
        return self.status.get("pathIndex") is not None

    @property
    def zone_ids(self) -> frozenset[str]:
        return frozenset(z["zoneId"] for z in self.zones if z.get("zoneId"))


class OtoCoordinator(DataUpdateCoordinator[dict[str, OtoDevice]]):
    config_entry: OtoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: OtoConfigEntry, client: OtoClient) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=STATUS_INTERVAL)
        self.client = client
        self._polls = 0
        self.devices: dict[str, OtoDevice] = {}
        self._events_due = False
        self.reload_options: dict[str, Any] = {}

    def layout(self) -> dict[str, frozenset[str]]:
        """Devices and their zone ids. Entities exist per item, so a change means a reload."""
        return {did: dev.zone_ids for did, dev in self.devices.items()}

    async def _async_events(self) -> None:
        end = dt_util.utcnow() + timedelta(days=1)
        start = end - timedelta(days=EVENT_DAYS)
        events = await self.client.async_events(start.date().isoformat(), end.date().isoformat())
        events.sort(key=lambda e: e.get("executed_timestamp") or e.get("scheduledStart_timestamp") or "")
        for dev in self.devices.values():
            dev.events = [e for e in events if e.get("deviceId") == dev.id]

    async def _async_devices(self) -> None:
        seen: dict[str, OtoDevice] = {}
        for d in await self.client.async_devices():
            did = d.get("unitName")
            if not did:
                continue
            dev = self.devices.get(did) or OtoDevice(did, d.get("userName") or did, d)
            dev.raw = d
            dev.name = d.get("userName") or did
            dev.zones = await self.client.async_zones(did)
            seen[did] = dev
        self.devices = seen

    async def _async_update_data(self) -> dict[str, OtoDevice]:
        try:
            if not self.devices or self._polls % ZONE_REFRESH_EVERY == 0:
                await self._async_devices()
                await self._async_events()
            elif self._events_due or (
                any(d.watering for d in self.devices.values()) and self._polls % EVENTS_WHILE_WATERING_EVERY == 0
            ):
                await self._async_events()
            self._polls += 1
            self._events_due = False
            now = dt_util.utcnow()
            for dev in self.devices.values():
                was = dev.watering
                dev.status = await self.client.async_status(dev.id)
                if dev.watering != was:
                    self._events_due = True  # fetch the run's history entry on the next poll
                if dev.watering and not was:
                    dev.watering_since = dev.last_watering_start = now
                elif was and not dev.watering:
                    dev.watering_since = None
                    dev.last_watering_end = now
        except OtoAuthError as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="auth_failed") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="cloud_unreachable",
                translation_placeholders={"error": str(err) or type(err).__name__},
            ) from err
        except OtoApiError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cloud_error",
                translation_placeholders={"error": str(err)},
            ) from err
        return self.devices
