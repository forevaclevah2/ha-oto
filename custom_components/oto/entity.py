from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OtoCoordinator, OtoDevice


class OtoEntity(CoordinatorEntity[OtoCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: OtoCoordinator, device_id: str) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        dev = coordinator.devices[device_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=f"OtO {dev.name}",
            manufacturer="OtO / Rain Bird",
            model="OtO Smart Sprinkler",
            serial_number=device_id,
            sw_version=str(dev.status.get("version") or "") or None,
        )

    @property
    def device(self) -> OtoDevice:
        return self.coordinator.devices[self._device_id]

    @property
    def available(self) -> bool:
        return super().available and self._device_id in self.coordinator.devices

    def zone(self, zone_id: str) -> dict | None:
        return next((z for z in self.device.zones if z.get("zoneId") == zone_id), None)
