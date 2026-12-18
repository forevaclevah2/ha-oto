#!/usr/bin/env python3
"""Draw the ha-oto brand mark as SVG and render the PNGs Home Assistant uses.

The mark is our own drawing (not OtO's or Rain Bird's logo, no Home Assistant
branding): a wall-mounted nozzle throwing an arc of droplets over a lawn sweep
split into two zones, like the zone map the integration draws.

Writes images/brand-src/{icon,dark_icon,logo,dark_logo}.svg, then renders
custom_components/oto/brand/*.png with rsvg-convert, trims them, pads icons to a
square, strips metadata and optimizes losslessly (interlaced) with oxipng.

Needs: rsvg-convert, ImageMagick (magick), oxipng. The wordmark uses the
"Avenir Next" font (macOS); elsewhere fontconfig substitutes a similar sans.

    python3 images/brand-src/make_brand.py
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "images" / "brand-src"
OUT = ROOT / "custom_components" / "oto" / "brand"

LIGHT = {
    "near": "#2e7d32",  # inner lawn zone
    "far": "#7cc576",  # outer lawn zone
    "drop": "#1e88e5",
    "wall": "#37474f",
    "nozzle": "#263238",
    "ring": "#ffffff",
    "eye": "#4fc3f7",
    "text": "#1d2b36",
    "sub": "#2e7d32",
}
DARK = {
    **LIGHT,
    "near": "#43a047",
    "far": "#9be08f",
    "drop": "#42a5f5",
    "wall": "#b0bec5",
    "nozzle": "#eceff1",
    "ring": "#263238",
    "eye": "#1e88e5",
    "text": "#eceff1",
    "sub": "#9be08f",
}

PX, PY = 128.0, 230.0  # nozzle (pivot) in the 256 x 256 icon box
SPAN = 52  # half-angle of the sweep, degrees from straight up


def _pt(r: float, deg: float) -> tuple[float, float]:
    t = math.radians(deg)
    return PX + r * math.sin(t), PY - r * math.cos(t)


def _band(r0: float, r1: float) -> str:
    """An annular sector (r0 = 0 gives a plain sector) as an SVG path."""
    a0, a1 = -SPAN, SPAN
    x1, y1 = _pt(r1, a0)
    x2, y2 = _pt(r1, a1)
    d = f"M{x1:.2f},{y1:.2f} A{r1},{r1} 0 0 1 {x2:.2f},{y2:.2f} "
    if r0 <= 0:
        d += f"L{PX},{PY} Z"
    else:
        x3, y3 = _pt(r0, a1)
        x4, y4 = _pt(r0, a0)
        d += f"L{x3:.2f},{y3:.2f} A{r0},{r0} 0 0 0 {x4:.2f},{y4:.2f} Z"
    return d


def _drop(cx: float, cy: float, s: float, deg: float, fill: str) -> str:
    """A teardrop centered on its round part, tip pointing away from the nozzle."""
    path = (
        f"M0,{-1.9 * s:.2f} C{0.55 * s:.2f},{-1.1 * s:.2f} {s:.2f},{-0.45 * s:.2f} {s:.2f},0 "
        f"A{s:.2f},{s:.2f} 0 0 1 {-s:.2f},0 C{-s:.2f},{-0.45 * s:.2f} {-0.55 * s:.2f},{-1.1 * s:.2f} 0,{-1.9 * s:.2f} Z"
    )
    return f'<path transform="translate({cx:.2f},{cy:.2f}) rotate({deg})" d="{path}" fill="{fill}"/>'


def mark(c: dict[str, str]) -> str:
    """The icon artwork in a 256 x 256 box (not yet trimmed)."""
    o = [
        f'<path d="{_band(0, 92)}" fill="{c["near"]}"/>',
        f'<path d="{_band(104, 150)}" fill="{c["far"]}"/>',
    ]
    for deg, r, s in ((-34, 186, 13), (0, 192, 15), (34, 186, 13)):
        x, y = _pt(r, deg)
        o.append(_drop(x, y, s, deg, c["drop"]))
    # the wall the nozzle is mounted on, and the nozzle itself
    o.append(f'<rect x="40" y="{PY + 6}" width="176" height="18" rx="9" fill="{c["wall"]}"/>')
    o.append(f'<circle cx="{PX}" cy="{PY}" r="25" fill="{c["nozzle"]}" stroke="{c["ring"]}" stroke-width="6"/>')
    o.append(f'<circle cx="{PX}" cy="{PY - 6}" r="8" fill="{c["eye"]}"/>')
    return "".join(o)


def icon_svg(c: dict[str, str]) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">' + mark(c) + "</svg>"
    )


def logo_svg(c: dict[str, str]) -> str:
    # icon at the left, wordmark to the right; trimmed after rendering
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 256" width="1000" height="256">'
        + mark(c)
        + f'<text x="282" y="160" font-family="Avenir Next, Avenir, Helvetica Neue, Arial, sans-serif" '
        f'font-weight="700" font-size="128" letter-spacing="-2" fill="{c["text"]}">OtO</text>'
        + f'<text x="290" y="226" font-family="Avenir Next, Avenir, Helvetica Neue, Arial, sans-serif" '
        f'font-weight="600" font-size="60" letter-spacing="1" fill="{c["sub"]}">Sprinkler</text>' + "</svg>"
    )


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True)


def render(svg: Path, png: Path, *, square: int | None = None, height: int | None = None) -> None:
    """Render big, trim, then scale to the target size (icons padded to a square)."""
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.png"
        run("rsvg-convert", "-z", "8", "-b", "none", "-o", str(raw), str(svg))
        trim = ["magick", str(raw), "-trim", "+repage"]
        if square:
            # fit the trimmed art in the square, centered, transparent padding only on the short axis
            trim += [
                "-resize",
                f"{square}x{square}",
                "-background",
                "none",
                "-gravity",
                "center",
                "-extent",
                f"{square}x{square}",
            ]
        else:
            trim += ["-resize", f"x{height}"]
        run(*trim, "-strip", f"PNG32:{png}")
    run("oxipng", "-q", "-o", "max", "-i", "1", "--strip", "all", str(png))


def main() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, c in (("", LIGHT), ("dark_", DARK)):
        (SRC / f"{name}icon.svg").write_text(icon_svg(c))
        (SRC / f"{name}logo.svg").write_text(logo_svg(c))
        render(SRC / f"{name}icon.svg", OUT / f"{name}icon.png", square=256)
        render(SRC / f"{name}icon.svg", OUT / f"{name}icon@2x.png", square=512)
        render(SRC / f"{name}logo.svg", OUT / f"{name}logo.png", height=256)
        render(SRC / f"{name}logo.svg", OUT / f"{name}logo@2x.png", height=512)
    for p in sorted(OUT.glob("*.png")):
        print(
            p.relative_to(ROOT),
            subprocess.run(["magick", "identify", "-format", "%wx%h", str(p)], capture_output=True, text=True).stdout,
            p.stat().st_size,
            "bytes",
        )


if __name__ == "__main__":
    if not all(shutil.which(t) for t in ("rsvg-convert", "magick", "oxipng")):
        raise SystemExit("needs rsvg-convert, magick and oxipng on PATH")
    main()
