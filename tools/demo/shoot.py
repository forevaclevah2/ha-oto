#!/usr/bin/env python3
"""Screenshot the map card with the demo data, and record the Align flow as a GIF.

Serve the frontend files first, then run this with Playwright available:

    (cd custom_components/oto/frontend_files && python3 -m http.server 8765 --bind 127.0.0.1) &
    uv run --no-project --with playwright python tools/demo/shoot.py
    # first time only: uv run --no-project --with playwright python -m playwright install chromium

Writes images/card-map.png, card-align.png, card-zone-popup.png and card-align.gif.
Needs gifski, exiftool and oxipng on PATH. The map tiles come from Esri World Imagery.
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

from playwright.async_api import Page, async_playwright

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "images"

TILES_DONE = """() => {
  const r = card.shadowRoot; if (!r) return false;
  const t = [...r.querySelectorAll('img.leaflet-tile')];
  return t.length > 0 && t.every((i) => i.classList.contains('leaflet-tile-loaded') || i.complete);
}"""

# page position of the point `m` meters (nozzle frame) from an anchor, like the card's toLatLng
TO_PAGE = """([a, m]) => {
  const r = (d) => d * Math.PI / 180, b = r(a.bearing), s = a.scale ?? 1;
  const east = s * (m[0] * Math.cos(b) + m[1] * Math.sin(b));
  const north = s * (-m[0] * Math.sin(b) + m[1] * Math.cos(b));
  const mLat = 111132.92 - 559.82 * Math.cos(2 * r(a.lat)) + 1.175 * Math.cos(4 * r(a.lat));
  const mLon = 111412.84 * Math.cos(r(a.lat)) - 93.5 * Math.cos(3 * r(a.lat));
  const p = card._map.latLngToContainerPoint([a.lat + north / mLat, a.lon + east / mLon]);
  const box = card._el.map.getBoundingClientRect();
  return [box.left + p.x, box.top + p.y];
}"""


async def settle(page: Page, extra: int = 400) -> None:
    await page.wait_for_function(TILES_DONE, timeout=30000)
    await page.wait_for_timeout(extra)


async def open_card(page: Page, url: str) -> None:
    await page.goto(url)
    await page.wait_for_function("() => window.card && card._map && card._data && card._fitted", timeout=30000)
    await page.wait_for_timeout(1500)  # the deepest-zoom probe may redraw the tiles
    await settle(page)


def optimize(png: Path) -> None:
    subprocess.run(["oxipng", "-q", "-o", "4", "--strip", "all", str(png)], check=True)


async def stills(pw, base: str) -> None:
    browser = await pw.chromium.launch()
    page = await browser.new_page(viewport={"width": 820, "height": 900}, device_scale_factor=2)
    await open_card(page, base + "?height=460")
    card = page.locator("oto-map-card")
    await card.screenshot(path=str(IMAGES / "card-map.png"))

    # tap the rose bed (its last run errored) to show the popup
    zone = await page.evaluate("() => card._data.zones.find((z) => z.name === 'Rose bed').pins")
    cx = sum(p[0] for p in zone) / len(zone)
    cy = sum(p[1] for p in zone) / len(zone)
    x, y = await page.evaluate(TO_PAGE, [await page.evaluate("() => card._anchor"), [cx, cy]])
    await page.mouse.click(x, y)
    await page.wait_for_timeout(600)  # popup auto-pan
    await settle(page)
    await card.screenshot(path=str(IMAGES / "card-zone-popup.png"))

    # Align mode, from a slightly misplaced start so the handles have work to do
    await open_card(page, base + "?height=460&misplace=1.5,-1,-12")
    await page.get_by_role("button", name="Align").click()
    await page.wait_for_timeout(700)
    await settle(page)
    await card.screenshot(path=str(IMAGES / "card-align.png"))
    await browser.close()
    for n in ("card-map.png", "card-zone-popup.png", "card-align.png"):
        optimize(IMAGES / n)


async def gif(pw, base: str, fps: int, width: int) -> None:
    browser = await pw.chromium.launch()
    page = await browser.new_page(viewport={"width": 820, "height": 760}, device_scale_factor=1)
    await open_card(page, base + "?height=400&cursor=1&misplace=3,-4,-35")
    box = await page.locator("oto-map-card").bounding_box()
    tmp = Path(tempfile.mkdtemp(prefix="oto-gif-"))
    frames: list[Path] = []
    # one fixed clip for every frame: the card with the Align panel open
    clip = {"x": box["x"] - 8, "y": box["y"] - 8, "width": box["width"] + 16, "height": 0}
    pos = [box["x"] + box["width"] * 0.55, box["y"] + 260]

    async def shot(n: int = 1) -> None:
        for _ in range(n):
            f = tmp / f"f{len(frames):04d}.png"
            await page.screenshot(path=str(f), clip=clip)
            frames.append(f)

    async def glide(to, steps: int, drag: bool = False) -> None:
        x0, y0 = pos
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)  # ease in-out
            await page.mouse.move(x0 + (to[0] - x0) * t, y0 + (to[1] - y0) * t)
            await page.wait_for_timeout(40 if drag else 15)
            await shot()
        pos[:] = to

    # measure the card with the panel open, then start over for the recording
    await page.get_by_role("button", name="Align").click()
    await page.wait_for_timeout(500)
    open_box = await page.locator("oto-map-card").bounding_box()
    clip["height"] = open_box["height"] + 16
    await open_card(page, base + "?height=400&cursor=1&misplace=3,-4,-35")
    await page.mouse.move(*pos)

    await shot(8)  # misplaced: zones off the beds
    btn = await page.get_by_role("button", name="Align").bounding_box()
    await glide([btn["x"] + btn["width"] / 2, btn["y"] + btn["height"] / 2], 8)
    await page.mouse.down()
    await shot(1)
    await page.mouse.up()
    for _ in range(5):  # zoom-out animation
        await page.wait_for_timeout(80)
        await shot()
    await settle(page, 200)
    await shot(4)

    true_a = await page.evaluate("() => window.trueAnchor")
    cur = await page.evaluate("() => ({...card._anchor})")
    dot = await page.evaluate(TO_PAGE, [cur, [0, 0]])
    await glide(dot, 8)
    await page.mouse.down()
    await shot(2)
    target = await page.evaluate(TO_PAGE, [true_a, [0, 0]])
    await glide(target, 16, drag=True)
    await page.mouse.up()
    await shot(3)

    # turn with the arrow handle, sweeping round to the true bearing
    reach = await page.evaluate("() => card._reach() + 1.5")
    cur = await page.evaluate("() => ({...card._anchor})")
    hp = await page.evaluate(TO_PAGE, [cur, [0, reach]])
    await glide(hp, 8)
    await page.mouse.down()
    await shot(2)
    b0, b1 = cur["bearing"], true_a["bearing"]
    d = ((b1 - b0 + 540) % 360) - 180
    steps = 18
    for i in range(1, steps + 1):
        t = i / steps
        t = t * t * (3 - 2 * t)
        p = await page.evaluate(TO_PAGE, [{**cur, "bearing": b0 + d * t}, [0, reach]])
        await page.mouse.move(*p)
        pos[:] = p
        await page.wait_for_timeout(40)
        await shot()
    await page.mouse.up()
    await settle(page, 200)
    await shot(4)

    save = await page.get_by_role("button", name="Save").bounding_box()
    await glide([save["x"] + save["width"] / 2, save["y"] + save["height"] / 2], 8)
    await page.mouse.down()
    await shot(1)
    await page.mouse.up()
    await page.wait_for_timeout(300)
    await settle(page, 200)
    await page.mouse.move(2, 2)  # park the cursor outside the frame
    await shot(18)  # hold on the aligned map
    await browser.close()

    out = IMAGES / "card-align.gif"
    subprocess.run(
        [
            "gifski",
            "--quiet",
            "--fps",
            str(fps),
            "--width",
            str(width),
            "--quality",
            "80",
            "-o",
            str(out),
            *map(str, frames),
        ],
        check=True,
    )
    shutil.rmtree(tmp)
    # drop gifski's comment block so the GIF carries no metadata
    subprocess.run(["exiftool", "-q", "-all=", "-overwrite_original", str(out)], check=True)
    print(f"{out.name}: {len(frames)} frames, {len(frames) / fps:.1f} s, {out.stat().st_size / 1e6:.2f} MB")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8765/test/demo.html")
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--width", type=int, default=720)
    ap.add_argument("--only", choices=["stills", "gif"])
    args = ap.parse_args()
    async with async_playwright() as pw:
        if args.only != "gif":
            await stills(pw, args.url)
        if args.only != "stills":
            await gif(pw, args.url, args.fps, args.width)


if __name__ == "__main__":
    asyncio.run(main())
