# Changelog

All notable changes. Versions follow [Semantic Versioning](https://semver.org); the version
in `manifest.json` matches the release tag.

## 0.4.3 - 2026-12-28

### Fixed
- An unexpected reply from the OtO cloud to the zone or device list no longer counts as "all
  deleted", which removed the zone entities. It is now treated as a failed update, and the
  entities stay until the next good reply. Thanks to @frenck for the report.

### Changed
- CI: newer pytest-homeassistant, which pins a matching Bluetooth library.

## 0.4.2 - 2026-12-19

### Fixed
- Map card: zone names no longer pile on top of each other. A name that would overlap another
  is hidden, keeping the zone that is watering and the bigger zones; zoom in to see the rest.
- Map card: faint light lines between satellite tiles at in-between zoom levels (backport of
  Leaflet's fix: tiles are placed with a 2D transform).

### Changed
- Simpler icon: three corner handles instead of six, with a heavier outline and nozzle, so it
  reads at 32 px.

## 0.4.1 - 2026-12-19

- README: one-click "Open in Home Assistant" link to add the repository in the Marketplace or
  HACS; badges and install steps are hidden on the Marketplace's own page.
- No code changes from 0.4.0.

## 0.4.0 - 2026-12-19

### Added
- Diagnostics download, with email, password, account and device IDs, entry title and map
  coordinates redacted.
- Brand icon and logo ("Drawn zone"), shipped in the integration's `brand/` folder.
- Help text in the setup and options forms; icons for every entity.
- Zones and devices added or removed in the OtO app are picked up without a restart, and
  entities for deleted zones are removed. Devices no longer on the account can be deleted.
- Tests (pytest-homeassistant), ruff, and test and lint jobs in CI.

### Changed
- New entries are titled after the OtO (e.g. "OtO Back yard") instead of the account email.
- Re-authentication checks that the new login is for the same OtO account.
- A cloud outage is logged once, not on every poll, and errors are translated.
- Firebase rate limits ("too many attempts") no longer ask for a new password.
- Error messages and logs no longer include the account or device ID.
- Run history is fetched every 5 minutes while watering instead of every minute.

## 0.3.1 - 2026-12-18
- Map card: grows with the Align panel; zone names hide when zoomed out.

## 0.3.0 - 2026-12-18
- Satellite map card (`custom:oto-map-card`) with Align mode, bundled Leaflet 1.9.4 and Esri
  World Imagery. Websocket commands `oto/map`, `oto/set_anchor`, `oto/clear_anchor`.

## 0.2.0 - 2026-12-17
- First release: config and options flow, watering and run-history sensors, per-zone last
  run, OtO's 7-day water estimate, zone map image, Water now and best-effort stop buttons.
