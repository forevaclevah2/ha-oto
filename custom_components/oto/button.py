"""Water now and best-effort stop buttons. Both act on the real sprinkler."""

from __future__ import annotations

import logging

import aiohttp
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import OtoApiError
from .const import CONF_DEPTH_MM, DEFAULT_DEPTH_MM, DOMAIN
from .coordinator import OtoConfigEntry
from .entity import OtoEntity

PARALLEL_UPDATES = 1

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: OtoConfigEntry, add: AddEntitiesCallback) -> None:
    coord = entry.runtime_data
    depth = entry.options.get(CONF_DEPTH_MM, DEFAULT_DEPTH_MM)
    ents: list[ButtonEntity] = []
    for did, dev in coord.devices.items():
        ents.append(OtoResync(coord, did))
        ents += [OtoWaterNow(coord, did, z["zoneId"], depth) for z in dev.zones if z.get("zoneId")]
    add(ents)


class OtoWaterNow(OtoEntity, ButtonEntity):
    """Same call as the app's Water Now. Depth in mm comes from the integration options."""

    _attr_translation_key = "water_now"

    def __init__(self, coord, did, zid, depth) -> None:
        super().__init__(coord, did)
        self._zid, self._depth = zid, depth
        self._attr_unique_id = f"{did}_{zid}_water_now"
        self._attr_translation_placeholders = {"zone": (self.zone(zid) or {}).get("zoneName") or zid}
        self.last_result: dict = {}

    async def async_press(self) -> None:
        try:
            res = await self.coordinator.client.async_water_now(self._device_id, self._zid, self._depth)
        except (OtoApiError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="water_now_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        item = (res or {}).get("schedule_item") or {}
        self.last_result = {
            "runtime_min": item.get("runtime_min"),
            "water_volume_l": ((item.get("irrigationQuantity") or {}).get("path") or {}).get("waterVolume_L"),
            "depth_mm": self._depth,
        }
        _LOGGER.info("OtO Water Now %s: %s", self._zid, self.last_result)
        self.async_write_ha_state()
        await self.coordinator.async_request_refresh()

    @property
    def available(self) -> bool:
        return super().available and self.zone(self._zid) is not None

    @property
    def extra_state_attributes(self):
        return {"depth_mm": self._depth, **{f"last_{k}": v for k, v in self.last_result.items()}}


class OtoResync(OtoEntity, ButtonEntity):
    """OtO has no stop endpoint; pushing the schedule makes the device re-sync, which may end a run."""

    _attr_translation_key = "resync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_resync"

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.async_resync(self._device_id)
        except (OtoApiError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="resync_failed", translation_placeholders={"error": str(err)}
            ) from err
        await self.coordinator.async_request_refresh()
