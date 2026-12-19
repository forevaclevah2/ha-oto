"""Generate the B1/B2 SVGs (marks + wordmarks converted to paths).

Run: uv run --with fonttools python gen.py
Wordmark fonts (macOS system fonts, outlined to paths so SVGs are portable):
  B1: DIN Alternate Bold   B2: Avenir Next Demi Bold
"""

import math
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTCollection, TTFont

HERE = Path(__file__).parent


def load_font(path, index=None):
    return TTCollection(path).fonts[index] if index is not None else TTFont(path)


def text_path(font, text, size, x, baseline, tracking=0.0, kern=None):
    """Return (svg d, advance width) for text set at size px, baseline y."""
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm
    s = size / upm
    pen = SVGPathPen(gs)
    cx = x
    kern = kern or {}
    prev = None
    for ch in text:
        g = cmap[ord(ch)]
        if prev:
            cx += kern.get(prev + ch, 0) * size
        tp = TransformPen(pen, (s, 0, 0, -s, cx, baseline))
        gs[g].draw(tp)
        cx += gs[g].width * s + tracking * size
        prev = ch
    return pen.getCommands(), cx - x - tracking * size


def x_height(font, size):
    gs = font.getGlyphSet()
    bp = BoundsPen(gs)
    gs[font.getBestCmap()[ord("x")]].draw(bp)
    return bp.bounds[3] * size / font["head"].unitsPerEm


def poly_d(pts):
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z"


def rounded_poly_d(pts, r):
    """Polygon with corners rounded by radius-ish r (quadratic fillets)."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]

        def toward(a, b, d):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            return (a[0] + dx * d / L, a[1] + dy * d / L)

        a = toward(p1, p0, r)
        b = toward(p1, p2, r)
        out.append((a, p1, b))
    d = f"M{out[0][2][0]:.2f},{out[0][2][1]:.2f}"
    for i in range(1, n + 1):
        a, c, b = out[i % n]
        d += f" L{a[0]:.2f},{a[1]:.2f} Q{c[0]:.2f},{c[1]:.2f} {b[0]:.2f},{b[1]:.2f}"
    return d + " Z"


# ---------------------------------------------------------------- B1
# "Plotted zone": a square map tile (the satellite view) with one irregular,
# pin-cornered zone drawn on it, the nozzle inside, one throw line reaching
# exactly to the zone edge.
B1_PTS = [(58, 64), (190, 50), (206, 150), (150, 206), (60, 194), (94, 130)]
B1_NOZ = (130, 128)


def _edge_point(p, q, t):
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


def b1_mark(pal):
    nx, ny = B1_NOZ
    p, q = B1_PTS[1], B1_PTS[2]
    tx, ty = _edge_point(p, q, 0.42)
    # dimension tick at the end of the throw, lying along the zone edge
    ex, ey = q[0] - p[0], q[1] - p[1]
    L = math.hypot(ex, ey)
    ux, uy = ex / L * 17, ey / L * 17
    parts = [
        f'<rect width="256" height="256" rx="58" fill="{pal["tile"]}"/>',
        f'<path d="{rounded_poly_d(B1_PTS, 8)}" fill="{pal["zone"]}"/>',
        f'<line x1="{nx}" y1="{ny}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="{pal["mark"]}" stroke-width="12" stroke-linecap="round"/>',
        f'<line x1="{tx - ux:.1f}" y1="{ty - uy:.1f}" x2="{tx + ux:.1f}" y2="{ty + uy:.1f}" stroke="{pal["mark"]}" stroke-width="12" stroke-linecap="round"/>',
        f'<circle cx="{nx}" cy="{ny}" r="18" fill="{pal["mark"]}"/>',
    ]
    for x, y in B1_PTS:
        parts.append(f'<circle cx="{x}" cy="{y}" r="15" fill="{pal["mark"]}" stroke="{pal["tile"]}" stroke-width="6"/>')
    return "".join(parts)


# ---------------------------------------------------------------- B2
# "Drawn zone": a zone outline as it looks mid-edit in the map card: thick
# boundary, square handles on every other vertex (six read as noise at 32 px),
# nozzle with one throw line to a handled corner.
B2_PTS = [(34, 62), (160, 24), (230, 104), (200, 228), (118, 168), (30, 206)]
B2_NOZ = (96, 120)


def b2_mark(pal):
    line, fill, handle_fill, handle_ring, noz = (
        pal["line"],
        pal["fill"],
        pal["handle_fill"],
        pal["handle_ring"],
        pal["noz"],
    )
    nx, ny = B2_NOZ
    tx, ty = B2_PTS[2]
    parts = [
        f'<path d="{poly_d(B2_PTS)}" fill="{fill}" stroke="{line}" stroke-width="18" stroke-linejoin="round"/>',
        f'<line x1="{nx}" y1="{ny}" x2="{tx}" y2="{ty}" stroke="{noz}" stroke-width="14" stroke-linecap="round"/>',
        f'<circle cx="{nx}" cy="{ny}" r="28" fill="{noz}"/>',
        f'<circle cx="{nx}" cy="{ny}" r="10" fill="{pal["noz_core"]}"/>',
    ]
    h = 36
    for x, y in B2_PTS[::2]:
        parts.append(
            f'<rect x="{x - h / 2}" y="{y - h / 2}" width="{h}" height="{h}" rx="4" '
            f'fill="{handle_fill}" stroke="{handle_ring}" stroke-width="8"/>'
        )
    return "".join(parts)


VARIANTS = {
    "B1": dict(
        mark=b1_mark,
        font=("/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf", None),
        tracking=0.0,
        light=dict(tile="#123540", zone="#22B585", mark="#FFFFFF", word_a="#123540", word_b="#159E72"),
        dark=dict(tile="#1E4A55", zone="#3DD6A0", mark="#FFFFFF", word_a="#EAF4F1", word_b="#3DD6A0"),
    ),
    "B2": dict(
        mark=b2_mark,
        font=("/System/Library/Fonts/Avenir Next.ttc", 2),
        tracking=-0.01,
        light=dict(
            line="#16324A",
            fill="#CDEFD9",
            handle_fill="#FFFFFF",
            handle_ring="#16324A",
            noz="#F08A24",
            noz_core="#FFFFFF",
            word_a="#16324A",
            word_b="#F08A24",
        ),
        dark=dict(
            line="#DCE8F2",
            fill="#1E4A3A",
            handle_fill="#111111",
            handle_ring="#DCE8F2",
            noz="#FF9A3C",
            noz_core="#111111",
            word_a="#DCE8F2",
            word_b="#FF9A3C",
        ),
    ),
}


def svg(w, h, body, vb=None):
    vb = vb or f"0 0 {w} {h}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{vb}">{body}</svg>\n'


def build(name, cfg):
    out = HERE / name
    out.mkdir(exist_ok=True)
    font = load_font(*cfg["font"])
    for mode, prefix in (("light", ""), ("dark", "dark_")):
        pal = cfg[mode]
        mark = cfg["mark"](pal)
        (out / f"{prefix}icon.svg").write_text(svg(256, 256, mark))
        # logo: mark 256 tall + wordmark; x-height ~ 0.5 of mark
        size = 220
        xh = x_height(font, size)
        baseline = 128 + xh / 2 + 10  # optically centre the x-height on the mark
        gap = 44
        x0 = 256 + gap
        da, wa = text_path(font, "ha-", size, x0, baseline, cfg["tracking"])
        db, wb = text_path(font, "oto", size, x0 + wa + cfg["tracking"] * size, baseline, cfg["tracking"])
        W = int(math.ceil(x0 + wa + wb + 8))
        body = f'<g>{mark}</g><path d="{da}" fill="{pal["word_a"]}"/><path d="{db}" fill="{pal["word_b"]}"/>'
        (out / f"{prefix}logo.svg").write_text(svg(W, 256, body))


if __name__ == "__main__":
    for n, c in VARIANTS.items():
        build(n, c)
    print("ok")
