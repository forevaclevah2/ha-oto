"""Run history, water estimate and zone sensors."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DAY_NAMES
from .coordinator import OtoConfigEntry
from .entity import OtoEntity
from .yardmap import active_zone_id, area_m2, zone_history

PARALLEL_UPDATES = 0

L_PER_GAL = 3.78541
ZONE_TYPES = {0: "area", 1: "line", 2: "spot"}


def _ts(e: dict) -> str | None:
    return e.get("executed_timestamp") or e.get("scheduledStart_timestamp")


def _gal(e: dict) -> float | None:
    L = ((e.get("irrigationQuantity") or {}).get("path") or {}).get("waterVolume_L")
    return round(L / L_PER_GAL, 1) if isinstance(L, (int, float)) else None


def _summary(e: dict | None) -> dict[str, Any]:
    if not e:
        return {}
    return {
        "zone": e.get("zoneName"),
        "status": e.get("scheduleItemStatus"),
        "type": e.get("scheduleItemType"),
        "runtime_min": round(e["actual_runtime_min"], 1)
        if isinstance(e.get("actual_runtime_min"), (int, float))
        else None,
        "oto_estimated_gallons": _gal(e) if e.get("scheduleItemStatus") == "DONE" else None,
        "started": _ts(e),
        "ended": e.get("end_timestamp"),
    }


async def async_setup_entry(hass: HomeAssistant, entry: OtoConfigEntry, add: AddEntitiesCallback) -> None:
    coord = entry.runtime_data
    ents: list[SensorEntity] = []
    for did, dev in coord.devices.items():
        ents += [
            OtoLastStart(coord, did),
            OtoLastEnd(coord, did),
            OtoStatusRaw(coord, did),
            OtoLastRun(coord, did),
            OtoWater7d(coord, did),
            OtoWateringZone(coord, did),
        ]
        ents += [OtoZoneLastRun(coord, did, z["zoneId"]) for z in dev.zones if z.get("zoneId")]
    add(ents)


class OtoLastRun(OtoEntity, SensorEntity):
    """Most recent run from OtO's event history (any zone, any outcome)."""

    _attr_translation_key = "last_run"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_last_run"

    def _last(self):
        ev = [
            e for e in self.device.events if e.get("scheduleItemStatus") in ("DONE", "USER_STOPPED", "IRRIGATION_ERROR")
        ]
        return ev[-1] if ev else None

    @property
    def native_value(self):
        e = self._last()
        return dt_util.parse_datetime(_ts(e)) if e and _ts(e) else None

    @property
    def extra_state_attributes(self):
        return {**_summary(self._last()), "recent_runs": [_summary(e) for e in self.device.events[-15:]]}


class OtoWater7d(OtoEntity, SensorEntity):
    """OtO's own estimate (planned path volume) of water applied by completed runs in the last 7 days."""

    _attr_translation_key = "water_7d"
    _attr_device_class = SensorDeviceClass.WATER
    _attr_native_unit_of_measurement = UnitOfVolume.GALLONS

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_water_7d"

    @property
    def native_value(self):
        cutoff = dt_util.utcnow() - timedelta(days=7)
        tot = 0.0
        for e in self.device.events:
            t = dt_util.parse_datetime(_ts(e) or "")
            if e.get("scheduleItemStatus") == "DONE" and t and t >= cutoff:
                tot += _gal(e) or 0
        return round(tot, 1)


class OtoZoneLastRun(OtoEntity, SensorEntity):
    _attr_translation_key = "zone_last_run"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coord, did, zid) -> None:
        super().__init__(coord, did)
        self._zid = zid
        self._attr_unique_id = f"{did}_{zid}_last_run"
        self._attr_translation_placeholders = {"zone": (self.zone(zid) or {}).get("zoneName") or zid}

    def _last(self):
        ev = [
            e
            for e in self.device.events
            if e.get("zoneId") == self._zid and e.get("scheduleItemStatus") != "FORECAST_CANCELLED"
        ]
        return ev[-1] if ev else None

    @property
    def available(self) -> bool:
        return super().available and self.zone(self._zid) is not None

    @property
    def native_value(self):
        e = self._last()
        return dt_util.parse_datetime(_ts(e)) if e and _ts(e) else None

    @property
    def extra_state_attributes(self):
        z = self.zone(self._zid) or {}
        days = z.get("wateringArray") or []
        hist = zone_history(self.device.events, self._zid)
        pins = [
            {"angle_deg": round(a / 100, 1), "throw_m": round(r / 100, 2)}
            for a, r in zip(z.get("nozzleAngleCoords_cdeg") or [], z.get("throwDistanceCoords_cm") or [], strict=False)
        ]
        return {
            "last": _summary(self._last()),
            "watering_days": [DAY_NAMES[i] for i, d in enumerate(days[:7]) if d],
            "enabled": not z.get("disabled", False),
            "target_depth_mm": z.get("wateringQuantity"),
            "rain_skip": z.get("rainIntelligence"),
            "zone_type": ZONE_TYPES.get(z.get("pathType")),
            "area_m2": area_m2(z),
            "runs_last_89_days": hist["runs"],
            "gallons_last_89_days": hist["gallons"],
            "pins": pins,
        }


class OtoWateringZone(OtoEntity, SensorEntity):
    """Zone being watered now (best guess from the event list), else 'idle'."""

    _attr_translation_key = "watering_zone"

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_watering_zone"

    @property
    def native_value(self):
        dev = self.device
        if not dev.watering:
            return "idle"
        zid = active_zone_id(dev.events, dt_util.utcnow())
        z = self.zone(zid) if zid else None
        return (z or {}).get("zoneName") or "unknown zone"


class OtoLastStart(OtoEntity, SensorEntity):
    _attr_translation_key = "last_watering_start"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_last_start"

    @property
    def native_value(self):
        return self.device.last_watering_start


class OtoLastEnd(OtoEntity, SensorEntity):
    _attr_translation_key = "last_watering_end"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_last_end"

    @property
    def native_value(self):
        return self.device.last_watering_end


class OtoStatusRaw(OtoEntity, SensorEntity):
    """Diagnostic: raw status fields from the cloud."""

    _attr_translation_key = "status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coord, did) -> None:
        super().__init__(coord, did)
        self._attr_unique_id = f"{did}_status"

    @property
    def native_value(self):
        return "watering" if self.device.watering else "idle"

    @property
    def extra_state_attributes(self):
        return {k: v for k, v in self.device.status.items() if k != "extra"}
