"""Polling coordinator: device status every minute, zones every ~15 minutes."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import OtoApiError, OtoAuthError, OtoClient
from datetime import timedelta

from .const import DOMAIN, EVENT_DAYS, STATUS_INTERVAL, ZONE_REFRESH_EVERY

_LOGGER = logging.getLogger(__name__)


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


class OtoCoordinator(DataUpdateCoordinator[dict[str, OtoDevice]]):
    def __init__(self, hass: HomeAssistant, client: OtoClient) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=STATUS_INTERVAL)
        self.client = client
        self._polls = 0
        self.devices: dict[str, OtoDevice] = {}
        self._any_watering_changed_last_poll = False

    async def _async_events(self) -> None:
        end = dt_util.utcnow() + timedelta(days=1)
        start = end - timedelta(days=EVENT_DAYS)
        events = await self.client.async_events(start.date().isoformat(), end.date().isoformat())
        events.sort(key=lambda e: e.get("executed_timestamp") or e.get("scheduledStart_timestamp") or "")
        for dev in self.devices.values():
            dev.events = [e for e in events if e.get("deviceId") == dev.id]

    async def _async_update_data(self) -> dict[str, OtoDevice]:
        try:
            if not self.devices or self._polls % ZONE_REFRESH_EVERY == 0:
                for d in await self.client.async_devices():
                    did = d.get("unitName")
                    if not did:
                        continue
                    dev = self.devices.get(did) or OtoDevice(did, d.get("userName") or did, d)
                    dev.raw = d
                    dev.name = d.get("userName") or did
                    dev.zones = await self.client.async_zones(did)
                    self.devices[did] = dev
                await self._async_events()
            elif self._any_watering_changed_last_poll or any(d.watering for d in self.devices.values()):
                await self._async_events()
            self._polls += 1
            self._any_watering_changed_last_poll = False
            now = dt_util.utcnow()
            for dev in self.devices.values():
                was = dev.watering
                dev.status = await self.client.async_status(dev.id)
                if dev.watering != was:
                    self._any_watering_changed_last_poll = True
                if dev.watering and not was:
                    dev.watering_since = dev.last_watering_start = now
                elif was and not dev.watering:
                    dev.watering_since = None
                    dev.last_watering_end = now
        except OtoAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (OtoApiError, aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(str(err)) from err
        return self.devices
