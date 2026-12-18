# Contributing

Issues and pull requests are welcome. This is a hobby project for an unofficial, reverse
engineered API, so replies may be slow.

## Develop

```bash
uv venv --python 3.14 && uv pip install pytest-homeassistant==2026.12.2 pytest-cov ruff
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

- Tests use the made-up yard in `tests/fixtures` (regenerate with
  `python tests/fixtures/make_fixtures.py`). Nothing in the tests talks to OtO.
- The map card (`custom_components/oto/frontend_files/oto-map-card.js`) is plain JavaScript
  with no build step and no dependencies beyond the bundled Leaflet. Keep it that way.
- Screenshots come from `tools/demo` (fake data at a public park).

## Privacy

Never commit real data: your zones, pins, run history, device ID, `deviceSecret`, tokens,
email, or coordinates. That includes captured API responses, debug output and screenshots.
Use the fixtures or invent data instead.

## Safety

**Water now** and the schedule push act on a real sprinkler. Don't press them to "test"
unless you mean to water.

## Releases

Bump `version` in `custom_components/oto/manifest.json` and `pyproject.toml`, add a
CHANGELOG entry, then tag `vX.Y.Z` and publish a GitHub release with the same notes.
