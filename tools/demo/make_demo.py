#!/usr/bin/env python3
"""Build the demo data for screenshots: a made-up OtO account in a public park.

Everything here is invented. The garden is drawn at the edge of a lawn in the
Boston Public Garden (a public park), with the OtO "mounted" on the edge of a
path and generic zone names. No real yard, device, account or location is used.

Writes:
  tools/demo/demo_zones.json      zones as the OtO cloud returns them
  tools/demo/demo_events.json     ~4 weeks of schedule events, cloud shape
  custom_components/oto/frontend_files/test/demo.json       the `oto/map` websocket result
  custom_components/oto/frontend_files/test/demo-home.json  a fake HA home location
  images/zone-map-demo.svg / .png the static zone map (image entity) for the README

    python3 tools/demo/make_demo.py

The PNG step needs rsvg-convert and oxipng (both optional; the SVG is always written).
"""

from __future__ import annotations

import importlib.util
import json
import math
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tools" / "demo"
TEST = ROOT / "custom_components" / "oto" / "frontend_files" / "test"
IMAGES = ROOT / "images"

# yardmap.py only needs the standard library; load it without the HA package __init__.
_spec = importlib.util.spec_from_file_location("oto_yardmap", ROOT / "custom_components" / "oto" / "yardmap.py")
yardmap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(yardmap)

# A fixed "now" so the fixtures never change; demo.html shifts the page clock to it.
NOW = datetime(2026, 6, 16, 17, 20, tzinfo=UTC)
DEVICE_ID = "DEMO-0000-0000"
DEVICE_NAME = "Demo Garden"

# Where the demo OtO sits: the east edge of a lawn in the Boston Public Garden,
# with its home direction pointing along the path (SSE), zones to its west.
ANCHOR = {"lat": 42.354114, "lon": -71.070707, "bearing": 159.6, "scale": 1.0}
HOME = {"latitude": 42.3541, "longitude": -71.0702}

# Zones drawn in meters in the nozzle frame: x away from the wall into the lawn,
# y along the wall toward the nozzle's home direction. All pins are on the +x side
# (the OtO is wall-mounted), within ~12 m of the nozzle.
ZONES_M = [
    # name, pathType (0 area, 1 line, 2 spot), pins, disabled, days (Mon..Sun), depth mm
    (
        "Front lawn",
        0,
        [(1.6, -5.8), (8.2, -6.6), (10.6, -2.4), (10.4, 3.6), (7.2, 7.0), (1.6, 6.2)],
        False,
        [1, 0, 1, 0, 1, 0, 0],
        12.7,
    ),
    ("Rose bed", 0, [(0.3, -9.6), (1.4, -9.6), (1.4, -6.9), (0.3, -6.9)], False, [0, 1, 0, 1, 0, 1, 0], 10.0),
    ("Vegetable beds", 0, [(2.2, 7.6), (5.6, 7.6), (5.6, 10.4), (2.2, 10.4)], False, [1, 0, 1, 0, 1, 0, 1], 8.0),
    ("Side bed", 0, [(0.3, 6.9), (1.5, 6.9), (1.5, 9.8), (0.3, 9.8)], True, [0, 0, 0, 0, 0, 0, 0], 8.0),
    ("Hedge", 1, [(6.6, -9.6), (9.0, -7.4), (10.9, -4.6)], False, [0, 0, 1, 0, 0, 0, 0], 15.0),
    ("Lemon tree", 2, [(5.0, -8.8)], False, [0, 0, 0, 0, 0, 1, 0], 20.0),
]


def to_cloud(i: int, name: str, kind: int, pins, disabled: bool, days, depth: float) -> dict:
    """One zone in the cloud's shape: pins as (nozzle angle cdeg, throw cm)."""
    ang, dist = [], []
    for x, y in pins:
        ang.append(round(math.degrees(math.atan2(x, y)) * 100))
        dist.append(round(math.hypot(x, y) * 100))
    return {
        "zoneId": f"demo-zone-{i}",
        "zoneName": name,
        "pathType": kind,
        "disabled": disabled,
        "nozzleAngleCoords_cdeg": ang,
        "throwDistanceCoords_cm": dist,
        "wateringArray": [bool(d) for d in days],
        "wateringQuantity": depth,
        "rainIntelligence": True,
    }


def iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def make_events(zones: list[dict]) -> list[dict]:
    """About four weeks of runs on each zone's days, early morning, one zone after another."""
    by_name = {z["zoneName"]: z for z in zones}
    order = ["Front lawn", "Rose bed", "Vegetable beds", "Hedge", "Lemon tree"]
    minutes = {"Front lawn": 22, "Rose bed": 9, "Vegetable beds": 12, "Hedge": 14, "Lemon tree": 6}
    litres_per_min = {"Front lawn": 11.0, "Rose bed": 6.5, "Vegetable beds": 7.5, "Hedge": 8.0, "Lemon tree": 9.0}
    events = []
    day0 = (NOW - timedelta(days=27)).replace(hour=0, minute=0, second=0, microsecond=0)
    rain_days = {6, 7, 24}  # days (from day0) the forecast cancelled the schedule
    for d in range(28):
        date = day0 + timedelta(days=d)
        t = date.replace(hour=10, minute=5)  # 6:05 am Boston summer time, in UTC
        for name in order:
            z = by_name[name]
            if not z["wateringArray"][date.weekday()] or z["disabled"]:
                continue
            start = t
            run = minutes[name]
            t = t + timedelta(minutes=run + 1)
            if start >= NOW:
                continue
            ev = {
                "deviceId": DEVICE_ID,
                "zoneId": z["zoneId"],
                "zoneName": name,
                "scheduledStart_timestamp": iso(start),
                "scheduledEnd_timestamp": iso(start + timedelta(minutes=run)),
            }
            if d in rain_days:
                ev["scheduleItemStatus"] = "FORECAST_CANCELLED"
            elif name == "Rose bed" and d >= 20:
                # the rose bed's last runs failed (say, low water pressure)
                ev.update(
                    scheduleItemStatus="IRRIGATION_ERROR",
                    executed_timestamp=iso(start),
                    end_timestamp=iso(start + timedelta(minutes=1)),
                    actual_runtime_min=0.8,
                    irrigationQuantity={"path": {"waterVolume_L": 0.0}},
                )
            else:
                rt = run - (d % 3) * 0.4
                ev.update(
                    scheduleItemStatus="DONE",
                    executed_timestamp=iso(start),
                    end_timestamp=iso(start + timedelta(minutes=rt)),
                    actual_runtime_min=round(rt, 1),
                    irrigationQuantity={"path": {"waterVolume_L": round(rt * litres_per_min[name], 1)}},
                )
            events.append(ev)
    # Front lawn is watering right now: started, no end yet (a manual run this afternoon)
    start = NOW - timedelta(minutes=6)
    events.append(
        {
            "deviceId": DEVICE_ID,
            "zoneId": by_name["Front lawn"]["zoneId"],
            "zoneName": "Front lawn",
            "scheduledStart_timestamp": iso(start),
            "scheduledEnd_timestamp": iso(start + timedelta(minutes=20)),
            "executed_timestamp": iso(start),
            "scheduleItemStatus": "IN_PROGRESS",
        }
    )
    events.sort(key=lambda e: e.get("executed_timestamp") or e.get("scheduledStart_timestamp") or "")
    return events


def main() -> None:
    zones = [to_cloud(i + 1, *z) for i, z in enumerate(ZONES_M)]
    events = make_events(zones)
    (HERE / "demo_zones.json").write_text(json.dumps(zones, indent=2) + "\n")
    (HERE / "demo_events.json").write_text(json.dumps(events, indent=2) + "\n")

    watering = True
    result = {
        "name": f"OtO {DEVICE_NAME}",
        "watering": watering,
        "zones": yardmap.zone_features(zones, events, NOW, watering=watering),
        "wall": yardmap.wall_line([p for z in zones for p in yardmap.pins_m(z)]),
        "anchor": ANCHOR,
        "legend": yardmap.legend(),
        "demo_now": iso(NOW),  # not part of the real result; demo.html uses it to set the page clock
    }
    TEST.mkdir(parents=True, exist_ok=True)
    (TEST / "demo.json").write_text(json.dumps(result, indent=2) + "\n")
    (TEST / "demo-home.json").write_text(json.dumps(HOME) + "\n")

    local = NOW - timedelta(hours=4)  # EDT, for the header text only
    svg = yardmap.render_svg(
        zones, events, NOW, watering=watering, rotation_deg=90, title=f"OtO {DEVICE_NAME}", local_now=local
    )
    (IMAGES / "zone-map-demo.svg").write_text(svg)
    png = IMAGES / "zone-map-demo.png"
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-z", "2", "-o", str(png), str(IMAGES / "zone-map-demo.svg")], check=True)
        if shutil.which("oxipng"):
            subprocess.run(["oxipng", "-q", "-o", "4", "--strip", "all", str(png)], check=True)
    for z in result["zones"]:
        print(
            f"{z['name']:15} {z['kind']:5} color={z['color']:8} active={z['active']} error={z['error']} last={z['last_done']}"
        )


if __name__ == "__main__":
    main()
