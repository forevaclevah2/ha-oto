# Brand images

Design "Drawn zone": a zone outline with corner handles, as it looks while you edit it on the
map card, and the nozzle aiming one throw at a corner. Wordmark "ha-oto" in Avenir Next Demi
Bold, converted to paths, so the SVGs need no fonts.

- `gen.py` writes the SVGs (needs fontTools and the font: `uv run --with fonttools python gen.py`).
  It was written for two candidates; B2 is the one in use.
- `B2/make.py` renders the PNGs from the SVGs (rsvg-convert, ImageMagick, oxipng, exiftool).
  Copy the eight PNGs (`icon`, `logo`, `dark_icon`, `dark_logo`, each also `@2x`) to
  `custom_components/oto/brand/`.
