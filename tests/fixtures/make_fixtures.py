"""Regenerate the test fixtures: an invented yard in the OtO cloud's response shapes.

The shapes (keys and types) follow real responses; every value is made up.
Run from the repo root: python tests/fixtures/make_fixtures.py
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).parent
DEVICE = "oto0000001"
UID = "testuid0000000000000000000001"


def pins(*xy):
    """(x, y) meters in the nozzle frame -> OtO's angle (centi-degrees) and throw (cm) arrays."""
    a, r = [], []
    for x, y in xy:
        a.append(round(math.degrees(math.atan2(x, y)) % 360 * 100))
        r.append(round(math.hypot(x, y) * 100))
    return {"nozzleAngleCoords_cdeg": a, "throwDistanceCoords_cm": r}


def zone(zid, name, path_type, xy, disabled=False, days=(1, 0, 0, 1, 0, 0, 0)):
    return {
        "zoneId": zid,
        "zoneName": name,
        "pathType": path_type,
        "disabled": disabled,
        "wateringArray": list(days),
        "wateringQuantity": 6.35,
        "wateringTime": 5,
        "rainIntelligence": True,
        **pins(*xy),
    }


zones = [
    zone("zone-lawn", "Front lawn", 0, [(-1.5, -2), (-6, -2), (-6, 3), (-1.5, 3)]),
    zone("zone-roses", "Rose bed", 1, [(-0.3, 4), (-3, 6), (-6, 6.5)]),
    zone("zone-lemon", "Lemon tree", 2, [(-5, -5)]),
    zone("zone-side", "Side bed", 0, [(-0.4, -4), (-2, -4), (-2, -6), (-0.4, -6)], disabled=True),
]

devices = [
    {
        "unitName": DEVICE,
        "userName": "Test Yard",
        "deviceSecret": "fake-device-secret-0001",
        "timezone": "UTC",
        "notificationData": [{"url": "https://example.com/private-note"}],
    }
]

status_idle = {
    "pathIndex": None,
    "scheduleId": None,
    "version": "1.2.3-test",
    "batterySoC_pct": 87,
    "wifiStrength": -60,
    "lastUpdate": "2026-07-14T05:59:00.000000+00:00",
    "endpoint": "prod",
}
status_watering = {**status_idle, "pathIndex": 0, "scheduleId": "sched-test-1"}


def event(zid, name, status, start, minutes, liters, end=True):
    e = {
        "deviceId": DEVICE,
        "zoneId": zid,
        "zoneName": name,
        "scheduleItemStatus": status,
        "scheduleItemType": "SCHEDULED",
        "scheduleId": "sched-test-0",
        "scheduledStart_timestamp": start,
        "scheduledEnd_timestamp": start,
        "executed_timestamp": start,
        "actual_runtime_min": minutes,
        "irrigationQuantity": {"path": {"waterVolume_L": liters}},
    }
    if end:
        e["end_timestamp"] = start
    return e


events = {
    "events": [
        event("zone-lawn", "Front lawn", "DONE", "2026-07-10T13:00:00+00:00", 30.0, 113.6),
        event("zone-roses", "Rose bed", "DONE", "2026-07-10T13:35:00+00:00", 4.0, 7.6),
        event("zone-lemon", "Lemon tree", "IRRIGATION_ERROR", "2026-07-10T13:40:00+00:00", 0.2, 3.8),
        event("zone-roses", "Rose bed", "FORECAST_CANCELLED", "2026-07-12T13:35:00+00:00", 0, 7.6),
        {
            **event("zone-lawn", "Front lawn", "DONE", "2026-07-14T13:10:00+00:00", 0, 113.6, end=False),
            "scheduleItemStatus": "IN_PROGRESS",
        },
        {**event("zone-other", "Other device", "DONE", "2026-07-11T13:00:00+00:00", 3, 10), "deviceId": "oto0000099"},
    ]
}

for name, data in {
    "devices.json": devices,
    "zones.json": zones,
    "status_idle.json": status_idle,
    "status_watering.json": status_watering,
    "events.json": events,
    "login.json": {
        "idToken": "fake-id-token",
        "refreshToken": "fake-refresh-token",
        "localId": UID,
        "expiresIn": "3600",
    },
}.items():
    (HERE / name).write_text(json.dumps(data, indent=2) + "\n")
