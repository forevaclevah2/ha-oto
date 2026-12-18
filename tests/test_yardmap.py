"""Zone map geometry and SVG."""

import math
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

import pytest

from custom_components.oto import yardmap

from .conftest import load

NOW = datetime(2026, 7, 14, 13, 15, tzinfo=UTC)


@pytest.fixture
def zones():
    return load("zones.json")


@pytest.fixture
def events():
    return [e for e in load("events.json")["events"] if e["deviceId"] == "oto0000001"]


def test_pins_round_trip(zones):
    lawn = zones[0]
    pts = yardmap.pins_m(lawn)
    assert pts[0] == pytest.approx((-1.5, -2), abs=0.01)
    assert pts[2] == pytest.approx((-6, 3), abs=0.01)


def test_pin_frame_orientation():
    # angle 0 is the nozzle home direction (+y); angles grow clockwise toward +x
    z = {"nozzleAngleCoords_cdeg": [0, 9000, 27000], "throwDistanceCoords_cm": [100, 200, 300]}
    pts = yardmap.pins_m(z)
    assert pts[0] == pytest.approx((0, 1))
    assert pts[1] == pytest.approx((2, 0), abs=1e-9)
    assert pts[2] == pytest.approx((-3, 0), abs=1e-9)


def test_area(zones):
    assert yardmap.area_m2(zones[0]) == 22.5
    assert yardmap.area_m2(zones[1]) is None  # a line
    assert yardmap.area_m2(zones[2]) is None  # a spot


def test_fit_wall_behind_all_pins(zones):
    pts = [p for z in zones for p in yardmap.pins_m(z)]
    tilt, offset, side = yardmap.fit_wall(pts)
    assert side == 1  # pins are all on -x, so the wall is on +x
    assert -15 <= tilt <= 15
    th = math.radians(tilt)
    normal = (side * math.cos(th), -side * math.sin(th))
    assert all(x * normal[0] + y * normal[1] <= offset + 1e-9 for x, y in pts)
    assert 0 <= offset <= 0.4  # the wall hugs the pins nearest the nozzle


def test_wall_line_spans_pins(zones):
    pts = [p for z in zones for p in yardmap.pins_m(z)]
    w = yardmap.wall_line(pts)
    ys = [w["a"][1], w["b"][1]]
    assert max(ys) > max(y for _, y in pts) and min(ys) < min(y for _, y in pts)
    assert yardmap.wall_line([]) is None


def test_zone_features(zones, events):
    feats = {f["id"]: f for f in yardmap.zone_features(zones, events, NOW, watering=True)}
    assert feats["zone-lawn"]["active"] and feats["zone-lawn"]["color"] == yardmap.ACTIVE
    assert feats["zone-lemon"]["error"] and feats["zone-lemon"]["kind"] == "spot"
    assert feats["zone-side"]["disabled"] and feats["zone-side"]["color"] == "none"
    assert feats["zone-roses"]["kind"] == "line"
    assert feats["zone-roses"]["color"] == yardmap.SHADES[1][1]  # 4 days ago: within a week
    idle = {f["id"]: f for f in yardmap.zone_features(zones, events, NOW, watering=False)}
    assert not idle["zone-lawn"]["active"]


def test_zone_history(events):
    h = yardmap.zone_history(events, "zone-lawn")
    assert h["runs"] == 1
    assert h["gallons"] == 30


def test_active_zone_from_schedule_window():
    events = [
        {
            "zoneId": "a",
            "scheduledStart_timestamp": "2026-07-14T13:00:00+00:00",
            "scheduledEnd_timestamp": "2026-07-14T13:10:00+00:00",
            "scheduleItemStatus": "SCHEDULED",
        },
        {
            "zoneId": "b",
            "scheduledStart_timestamp": "2026-07-14T13:12:00+00:00",
            "scheduledEnd_timestamp": "2026-07-14T13:20:00+00:00",
            "scheduleItemStatus": "FORECAST_CANCELLED",
        },
    ]
    assert yardmap.active_zone_id(events, NOW) == "a"
    assert yardmap.active_zone_id([], NOW) is None


def test_render_svg_is_valid_xml(zones, events):
    svg = yardmap.render_svg(
        zones,
        events,
        NOW,
        watering=True,
        rotation_deg=180,
        label_0="house",
        label_180="<fence>",
        title="OtO Test & Yard",
        local_now=NOW,
    )
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert "&lt;fence&gt;" in svg and "Test &amp; Yard" in svg


def test_legend():
    assert [x["label"] for x in yardmap.legend()][-1] == "older"
