#!/usr/bin/env python3
"""Regenerate this variant's PNGs (and preview.png) from its SVGs.

Needs: rsvg-convert, magick (ImageMagick 7), oxipng, exiftool.
Run from anywhere: python3 make.py
"""

import base64
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIANT = HERE.name
TITLE = {"B1": "Plotted zone", "B2": "Drawn zone"}.get(VARIANT, VARIANT)
RENDER = 2048  # render big, then trim and downsample


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def render_trimmed(svg, tmp):
    big = tmp / (svg.stem + "_big.png")
    run("rsvg-convert", "-h", RENDER, "-o", big, svg)
    trimmed = tmp / (svg.stem + "_trim.png")
    run("magick", big, "-trim", "+repage", trimmed)
    return trimmed


def finish(png):
    run("exiftool", "-q", "-all=", "-overwrite_original", png)
    run("oxipng", "-q", "-o", "max", "--strip", "all", png)


def make_icon(stem, tmp):
    t = render_trimmed(HERE / f"{stem}.svg", tmp)
    sq = tmp / f"{stem}_sq.png"
    # pad the trimmed mark to a square (transparent), centred
    run("magick", t, "-background", "none", "-gravity", "center", "-extent", "%[fx:max(w,h)]x%[fx:max(w,h)]", sq)
    for size, name in ((256, f"{stem}.png"), (512, f"{stem}@2x.png")):
        out = HERE / name
        run("magick", sq, "-filter", "Lanczos", "-resize", f"{size}x{size}", "-define", "png:color-type=6", out)
        finish(out)


def make_logo(stem, tmp):
    t = render_trimmed(HERE / f"{stem}.svg", tmp)
    for h, name in ((128, f"{stem}.png"), (256, f"{stem}@2x.png")):
        out = HERE / name
        run("magick", t, "-filter", "Lanczos", "-resize", f"x{h}", "-define", "png:color-type=6", out)
        finish(out)


def uri(p):
    return "data:image/png;base64," + base64.b64encode(Path(p).read_bytes()).decode()


def make_preview(tmp):
    W, H = 1400, 700
    L, D = "#FFFFFF", "#111111"
    font = "font-family='Helvetica Neue, Helvetica, Arial, sans-serif'"
    parts = [
        f'<rect width="{W}" height="{H}" fill="#EEF0F2"/>',
        f'<rect x="0" y="56" width="700" height="{H - 56}" fill="{L}"/>',
        f'<rect x="700" y="56" width="700" height="{H - 56}" fill="{D}"/>',
        f'<text x="28" y="37" {font} font-size="22" font-weight="700" fill="#1b1f23">{VARIANT} · {TITLE}</text>',
        f'<text x="1372" y="37" {font} font-size="15" fill="#5b636b" text-anchor="end">'
        "icon 256 / 64 / 32 px · logo · 40 px integration tile</text>",
    ]
    for ox, _bg, pre, fg, sub, tile_bg, tile_bd in (
        (0, L, "", "#1b1f23", "#6a737d", "#FFFFFF", "#E1E4E8"),
        (700, D, "dark_", "#E6E6E6", "#9aa0a6", "#1C1C1C", "#2E2E2E"),
    ):
        ic2 = uri(HERE / f"{pre}icon@2x.png")
        ic1 = uri(HERE / f"{pre}icon.png")
        lg = uri(HERE / f"{pre}logo@2x.png")
        # sizes row
        parts.append(f'<image x="{ox + 40}" y="86" width="256" height="256" href="{ic2}"/>')
        parts.append(f'<image x="{ox + 340}" y="182" width="64" height="64" href="{ic1}"/>')
        parts.append(f'<image x="{ox + 440}" y="198" width="32" height="32" href="{ic1}"/>')
        for x, lab in ((ox + 168, "256"), (ox + 372, "64"), (ox + 456, "32")):
            parts.append(f'<text x="{x}" y="368" {font} font-size="13" fill="{sub}" text-anchor="middle">{lab}</text>')
        # integration list entry mock
        tx, ty = ox + 500, 150
        parts.append(f'<rect x="{tx}" y="{ty}" width="170" height="64" rx="12" fill="{tile_bg}" stroke="{tile_bd}"/>')
        parts.append(
            f'<rect x="{tx + 12}" y="{ty + 12}" width="40" height="40" rx="10" fill="{tile_bg}" stroke="{tile_bd}"/>'
        )
        parts.append(f'<image x="{tx + 16}" y="{ty + 16}" width="32" height="32" href="{ic1}"/>')
        parts.append(
            f'<text x="{tx + 64}" y="{ty + 30}" {font} font-size="15" font-weight="600" fill="{fg}">ha-oto</text>'
        )
        parts.append(
            f'<text x="{tx + 64}" y="{ty + 49}" {font} font-size="12" fill="{sub}">{VARIANT} · 1 device</text>'
        )
        # logo
        lw, lh = (
            int(s)
            for s in subprocess.run(
                ["magick", "identify", "-format", "%w %h", str(HERE / f"{pre}logo@2x.png")],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.split()
        )
        h = 120
        w = lw * h / lh
        if w > 620:
            w, h = 620, lh * 620 / lw
        parts.append(
            f'<image x="{ox + (700 - w) / 2:.1f}" y="{430 + (150 - h) / 2:.1f}" '
            f'width="{w:.1f}" height="{h:.1f}" href="{lg}"/>'
        )
        parts.append(
            f'<text x="{ox + 350}" y="668" {font} font-size="13" fill="{sub}" '
            f'text-anchor="middle">{"on #111111" if pre else "on white"}</text>'
        )
    s = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}">' + "".join(parts) + "</svg>"
    p = tmp / "preview.svg"
    p.write_text(s)
    out = HERE / "preview.png"
    run("rsvg-convert", "-o", out, p)
    finish(out)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for stem in ("icon", "dark_icon"):
            make_icon(stem, tmp)
        for stem in ("logo", "dark_logo"):
            make_logo(stem, tmp)
        make_preview(tmp)
    print(f"{VARIANT}: PNGs + preview.png written")
