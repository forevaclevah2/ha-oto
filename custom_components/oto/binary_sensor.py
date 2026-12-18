"""Watering binary sensor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import OtoConfigEntry
from .entity import OtoEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: OtoConfigEntry, add: AddEntitiesCallback) -> None:
    coord = entry.runtime_data
    add(OtoWatering(coord, did) for did in coord.devices)


class OtoWatering(OtoEntity, BinarySensorEntity):
    """On while the device runs any zone (OtO reports device-level activity only)."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = "watering"

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_watering"

    @property
    def is_on(self) -> bool:
        return self.device.watering

    @property
    def extra_state_attributes(self):
        s = self.device.status
        return {"path_index": s.get("pathIndex"), "schedule_id": s.get("scheduleId")}
