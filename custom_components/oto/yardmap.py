"""Draw the OtO zone map as SVG from the cloud's zone geometry.

Pins are (nozzle angle, throw distance) pairs. Angle 0 is the nozzle's home
direction and angles grow clockwise, the same frame the OtO app draws in.
`rotation_deg` turns the whole drawing clockwise so it reads like the yard.
"""

from __future__ import annotations

import math
from datetime import datetime
from html import escape
from typing import Any

L_PER_GAL = 3.78541
PX_PER_M = 42
DONE = "DONE"


def pins_m(zone: dict[str, Any]) -> list[tuple[float, float]]:
    """Pins as (x, y) meters in the nozzle frame: y toward 0 deg, x toward 90 deg."""
    out = []
    for a, r in zip(zone.get("nozzleAngleCoords_cdeg") or [], zone.get("throwDistanceCoords_cm") or [], strict=False):
        t = math.radians(a / 100)
        out.append(((r / 100) * math.sin(t), (r / 100) * math.cos(t)))
    return out


def area_m2(zone: dict[str, Any]) -> float | None:
    p = pins_m(zone)
    if zone.get("pathType") != 0 or len(p) < 3:
        return None
    s = sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))
    return round(abs(s) / 2, 1)


def _ts(e: dict) -> str | None:
    return e.get("executed_timestamp") or e.get("scheduledStart_timestamp")


def _parse(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def active_zone_id(events: list[dict], now: datetime) -> str | None:
    """Best guess at the zone running now (call only while the OtO reports watering)."""
    started = [e for e in events if e.get("executed_timestamp") and not e.get("end_timestamp")]
    if started:
        return max(started, key=lambda e: e["executed_timestamp"]).get("zoneId")
    live = []
    for e in events:
        s, f = _parse(e.get("scheduledStart_timestamp")), _parse(e.get("scheduledEnd_timestamp"))
        if (
            s
            and f
            and s <= now
            and (now - f).total_seconds() < 1800
            and "CANCEL" not in (e.get("scheduleItemStatus") or "")
        ):
            live.append((s, e))
    return max(live, key=lambda t: t[0])[1].get("zoneId") if live else None


def zone_history(events: list[dict], zone_id: str) -> dict[str, Any]:
    done = [e for e in events if e.get("zoneId") == zone_id and e.get("scheduleItemStatus") == DONE]
    ran = [
        e
        for e in events
        if e.get("zoneId") == zone_id and e.get("scheduleItemStatus") in (DONE, "USER_STOPPED", "IRRIGATION_ERROR")
    ]
    gal = 0.0
    for e in done:
        L = ((e.get("irrigationQuantity") or {}).get("path") or {}).get("waterVolume_L")
        gal += L / L_PER_GAL if isinstance(L, (int, float)) else 0
    return {
        "last_done": _parse(_ts(done[-1])) if done else None,
        "last_status": ran[-1].get("scheduleItemStatus") if ran else None,
        "runs": len(done),
        "gallons": round(gal),
    }


SHADES = [(3, "#1f6fb2", "≤ 3 days"), (7, "#5d9fd8", "≤ 1 week"), (14, "#a9cdef", "≤ 2 weeks")]
OLD = ("#e3e9ef", "older")
ACTIVE = "#17a34a"


def _shade(last: datetime | None, now: datetime) -> str:
    if last is None:
        return OLD[0]
    days = (now - last).total_seconds() / 86400
    for lim, col, _ in SHADES:
        if days <= lim:
            return col
    return OLD[0]


def fit_wall(points: list[tuple[float, float]]) -> tuple[float, float, int]:
    """Fit the mounting wall: the tightest straight line behind all pins.

    Returns (tilt_deg, offset_m, side). The wall runs at tilt_deg clockwise from
    the nozzle's home direction, offset_m behind the nozzle on `side` (+1 = +x).
    Pins drawn along the wall base (bed edges, wall vines) define it.
    """
    if not points:
        return 0.0, 0.0, 1
    side = -1 if sum(x for x, _ in points) > 0 else 1
    best = (math.inf, 0.0)
    for i in range(-150, 151):  # search +/-15 deg in 0.1 deg steps
        th = math.radians(i / 10)
        nx, ny = side * math.cos(th), -side * math.sin(th)
        d = max(x * nx + y * ny for x, y in points)
        if d < best[0]:
            best = (d, i / 10)
    return best[1], max(best[0], 0.0), side


def wall_line(points: list[tuple[float, float]]) -> dict[str, Any] | None:
    """The fitted wall as a segment in the nozzle frame, a bit longer than the pins."""
    if not points:
        return None
    tilt, off, side = fit_wall(points)
    off += 0.05
    th = math.radians(tilt)
    ux, uy = math.sin(th), math.cos(th)
    nx, ny = side * math.cos(th), -side * math.sin(th)
    along = [x * ux + y * uy for x, y in points] + [0.0]
    lo, hi = min(along) - 0.8, max(along) + 0.8
    return {
        "a": [round(nx * off + ux * hi, 3), round(ny * off + uy * hi, 3)],
        "b": [round(nx * off + ux * lo, 3), round(ny * off + uy * lo, 3)],
        "normal": [round(nx, 4), round(ny, 4)],
    }


def zone_features(
    zones: list[dict[str, Any]], events: list[dict[str, Any]], now: datetime, *, watering: bool
) -> list[dict[str, Any]]:
    """Zones as plain data for the map card: pins in meters (nozzle frame) plus status."""
    active = active_zone_id(events, now) if watering else None
    out = []
    for z in sorted(zones, key=lambda z: -(area_m2(z) or 0)):
        ps = pins_m(z)
        if not ps:
            continue
        zid = z.get("zoneId")
        hist = zone_history(events, zid)
        disabled = bool(z.get("disabled"))
        kind = {0: "area", 1: "line", 2: "spot"}.get(z.get("pathType"), "spot")
        if kind == "area" and len(ps) < 3:
            kind = "line" if len(ps) == 2 else "spot"
        out.append(
            {
                "id": zid,
                "name": z.get("zoneName") or "",
                "kind": kind,
                "pins": [[round(x, 3), round(y, 3)] for x, y in ps],
                "color": ACTIVE if zid == active else ("none" if disabled else _shade(hist["last_done"], now)),
                "active": zid == active,
                "disabled": disabled,
                "error": hist["last_status"] == "IRRIGATION_ERROR" and not disabled,
                "last_done": hist["last_done"].isoformat() if hist["last_done"] else None,
                "area_m2": area_m2(z),
            }
        )
    return out


def legend() -> list[dict[str, str]]:
    return [{"color": c, "label": label} for _, c, label in SHADES] + [{"color": OLD[0], "label": OLD[1]}]


def render_svg(
    zones: list[dict[str, Any]],
    events: list[dict[str, Any]],
    now: datetime,
    *,
    watering: bool,
    rotation_deg: float = 0.0,
    label_0: str = "",
    label_180: str = "",
    title: str = "OtO zones",
    local_now: datetime | None = None,
) -> str:
    allpins = [p for z in zones for p in pins_m(z)]
    tilt, off, side = fit_wall(allpins)
    off += 0.05  # pins sit at the wall base, the wall face is just behind them
    rot = math.radians(rotation_deg - tilt)  # turn so the wall is straight
    cr, sr = math.cos(rot), math.sin(rot)

    def tf(x: float, y: float) -> tuple[float, float]:
        # rotate clockwise on screen, then flip y for SVG
        xr, yr = x * cr + y * sr, -x * sr + y * cr
        return xr, -yr

    th = math.radians(tilt)
    ux, uy = math.sin(th), math.cos(th)  # along the wall, toward the home end
    nx, ny = side * math.cos(th), -side * math.sin(th)  # out of the yard

    active = active_zone_id(events, now) if watering else None
    # big areas first so smaller overlapping zones stay visible on top
    drawn = sorted(((z, pins_m(z)) for z in zones), key=lambda zp: -(area_m2(zp[0]) or 0))
    pts = [tf(*p) for _, ps in drawn for p in ps] + [(0.0, 0.0)]
    reach = max((math.hypot(*p) for p in pts), default=5) + 0.8
    wall_a = tf(nx * off + ux * reach, ny * off + uy * reach)
    wall_b = tf(nx * off - ux * reach, ny * off - uy * reach)
    pts += [wall_a, wall_b]
    minx, maxx = min(p[0] for p in pts) - 1.2, max(p[0] for p in pts) + 1.2
    miny, maxy = min(p[1] for p in pts) - 1.2, max(p[1] for p in pts) + 1.2
    S = PX_PER_M
    top, legend_h = 34, 64
    W = max(360, (maxx - minx) * S)
    H = (maxy - miny) * S + top + legend_h

    def P(x: float, y: float) -> tuple[float, float]:
        return (x - minx) * S + (W - (maxx - minx) * S) / 2, (y - miny) * S + top

    def pt(p: tuple[float, float]) -> str:
        return f"{p[0]:.1f},{p[1]:.1f}"

    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" '
        'font-family="-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif">',
        "<defs><pattern id='h' width='6' height='6' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>"
        "<line x1='0' y1='0' x2='0' y2='6' stroke='#9aa3ab' stroke-width='2'/></pattern></defs>",
        f'<rect width="{W:.0f}" height="{H:.0f}" fill="#fbfcf8"/>',
    ]

    # range rings every 2 m
    cx, cy = P(0, 0)
    for r in range(2, int(reach) + 1, 2):
        o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r * S}" fill="none" stroke="#e6e9e2" stroke-width="1"/>')

    # wall: hatched strip on the side away from the zones
    hx, hy = tf(nx * 0.35, ny * 0.35)
    quad = [wall_a, wall_b, (wall_b[0] + hx, wall_b[1] + hy), (wall_a[0] + hx, wall_a[1] + hy)]
    o.append(
        f'<polygon points="{" ".join(pt(P(*q)) for q in quad)}" fill="url(#h)" stroke="#7d868e" stroke-width="1.5"/>'
    )
    for q, lab in ((wall_a, label_0), (wall_b, label_180)):
        if lab:
            x, y = P(*q)
            dy = -6 if y < cy else 14
            o.append(
                f'<text x="{x:.1f}" y="{y + dy:.1f}" font-size="11" fill="#5b636a" text-anchor="middle">{escape(lab)}</text>'
            )

    labels = []
    for z, ps in drawn:
        if not ps:
            continue
        zid = z.get("zoneId")
        hist = zone_history(events, zid)
        disabled = bool(z.get("disabled"))
        col = ACTIVE if zid == active else ("none" if disabled else _shade(hist["last_done"], now))
        stroke = (
            "#c62828"
            if hist["last_status"] == "IRRIGATION_ERROR" and not disabled
            else ("#8a949c" if disabled else "#2f4b63")
        )
        dash = ' stroke-dasharray="5 4"' if disabled else ""
        sp = [P(*tf(*p)) for p in ps]
        kind = z.get("pathType")
        pulse = (
            '<animate attributeName="opacity" values="1;0.45;1" dur="1.6s" repeatCount="indefinite"/>'
            if zid == active
            else ""
        )
        if kind == 0 and len(sp) >= 3:
            o.append(
                f'<polygon points="{" ".join(pt(p) for p in sp)}" fill="{col}" fill-opacity="{0.72 if col != "none" else 0}" '
                f'stroke="{stroke}" stroke-width="1.6"{dash}>{pulse}</polygon>'
            )
            lx, ly = sum(p[0] for p in sp) / len(sp), sum(p[1] for p in sp) / len(sp)
        elif kind == 1 or (kind == 0 and len(sp) == 2):
            line_col = col if col != "none" else "#b7bec4"
            o.append(
                f'<polyline points="{" ".join(pt(p) for p in sp)}" fill="none" stroke="{stroke}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"{dash}/>'
            )
            o.append(
                f'<polyline points="{" ".join(pt(p) for p in sp)}" fill="none" stroke="{line_col}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">{pulse}</polyline>'
            )
            mid = sp[len(sp) // 2]
            lx, ly = mid[0], mid[1] - 10
        else:
            for p in sp:
                o.append(
                    f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="7" fill="{col if col != "none" else "#fff"}" stroke="{stroke}" stroke-width="1.6"{dash}>{pulse}</circle>'
                )
            lx, ly = sp[0][0], sp[0][1] - 11
        labels.append((lx, ly, z.get("zoneName") or "", disabled))

    placed: list[tuple[float, float]] = []
    for i, (lx, ly, name, disabled) in enumerate(labels):
        for _ in range(6):  # nudge down until clear of earlier labels
            if all(abs(ly - py) > 15 or abs(lx - px) > 7 * (len(name) + 4) for px, py in placed):
                break
            ly += 15
        placed.append((lx, ly))
        labels[i] = (lx, ly, name, disabled)
    for lx, ly, name, disabled in labels:
        o.append(
            f'<text x="{lx:.1f}" y="{ly + 4:.1f}" font-size="12" font-weight="600" text-anchor="middle" '
            f'fill="{"#7b858d" if disabled else "#1d2b36"}" stroke="#fbfcf8" stroke-width="3.5" paint-order="stroke">{escape(name)}</text>'
        )

    # the OtO itself
    o.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6.5" fill="{ACTIVE if watering else "#333"}" stroke="#fff" stroke-width="2"/>'
    )
    o.append(
        f'<text x="{cx:.1f}" y="{cy - 10:.1f}" font-size="11" font-weight="700" text-anchor="middle" fill="#333" stroke="#fbfcf8" stroke-width="3" paint-order="stroke">OtO</text>'
    )

    # header
    when = (local_now or now).strftime("%b %-d, %-I:%M %p")
    state = (
        "watering"
        + (
            f" · {escape(next((z.get('zoneName') or '' for z in zones if z.get('zoneId') == active), ''))}"
            if active
            else ""
        )
        if watering
        else "idle"
    )
    o.append(f'<text x="12" y="22" font-size="14" font-weight="700" fill="#1d2b36">{escape(title)}</text>')
    o.append(f'<text x="{W - 12:.0f}" y="22" font-size="11" text-anchor="end" fill="#5b636a">{state} · {when}</text>')

    # legend
    ly = H - legend_h + 18
    x = 12
    o.append(f'<text x="{x}" y="{ly:.0f}" font-size="11" fill="#5b636a">Last watered:</text>')
    x += 82
    for _, col, lab in SHADES + [(0, *OLD)]:
        o.append(
            f'<rect x="{x}" y="{ly - 10:.0f}" width="14" height="12" fill="{col}" stroke="#2f4b63" stroke-width="0.8"/>'
        )
        o.append(f'<text x="{x + 18}" y="{ly:.0f}" font-size="11" fill="#333">{lab}</text>')
        x += 26 + 7 * len(lab)
    ly += 22
    x = 12
    for sw, lab in (
        (f'<rect x="{{x}}" y="{ly - 10:.0f}" width="14" height="12" fill="{ACTIVE}"/>', "watering now"),
        (
            f'<rect x="{{x}}" y="{ly - 10:.0f}" width="14" height="12" fill="none" stroke="#8a949c" stroke-dasharray="3 2"/>',
            "disabled",
        ),
        (
            f'<rect x="{{x}}" y="{ly - 10:.0f}" width="14" height="12" fill="#e3e9ef" stroke="#c62828" stroke-width="1.6"/>',
            "last run errored",
        ),
    ):
        o.append(sw.replace("{x}", str(x)))
        o.append(f'<text x="{x + 18}" y="{ly:.0f}" font-size="11" fill="#333">{lab}</text>')
        x += 30 + 6.5 * len(lab)
    # 2 m scale bar
    bx = W - 12 - 2 * S
    o.append(
        f'<line x1="{bx:.0f}" y1="{ly - 4:.0f}" x2="{W - 12:.0f}" y2="{ly - 4:.0f}" stroke="#333" stroke-width="2"/>'
    )
    o.append(
        f'<text x="{bx + S:.0f}" y="{ly + 9:.0f}" font-size="10" text-anchor="middle" fill="#333">2 m · rings every 2 m</text>'
    )
    o.append("</svg>")
    return "".join(o)
