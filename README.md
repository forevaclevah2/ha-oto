# OtO Smart Sprinkler for Home Assistant (unofficial)

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=forevaclevah2&repository=ha-oto&category=integration)

[![Validate](https://github.com/forevaclevah2/ha-oto/actions/workflows/validate.yml/badge.svg)](https://github.com/forevaclevah2/ha-oto/actions/workflows/validate.yml)
[![HACS custom repository](https://img.shields.io/badge/HACS-custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)
<!-- ha-marketplace:exclude-end -->

Brings an **OtO robotic sprinkler** into Home Assistant: whether it is watering, which zone,
its run history and water estimates, a "Water now" button per zone, and a dashboard card
that draws your zones on satellite imagery.

![The map card with demo zones](images/card-map.png)

> **Unofficial.** OtO has no public API. This integration talks to the same private cloud
> service the OtO app uses, so an app or backend change can break it without warning. It is
> not affiliated with, endorsed by, or supported by OtO or Rain Bird.

## What is OtO?

OtO is a robotic sprinkler: a single nozzle on a hose that turns and changes its throw
distance to water the shapes you draw in the OtO phone app, instead of a fixed circle. You
draw each zone by walking the nozzle to a few pins; the app stores those pins in OtO's cloud,
along with the schedule and the history of every run. This integration reads that data and
can start a zone the same way the app's **Water now** does.

## Install

Requires Home Assistant 2024.12 or newer and an OtO that already works in the OtO app.

<!-- ha-marketplace:exclude-start -->
### Marketplace or HACS (custom repository)

Click the **Open in Home Assistant** badge above, or [this link](https://my.home-assistant.io/redirect/hacs_repository/?owner=forevaclevah2&repository=ha-oto&category=integration), and confirm adding the
repository. Or by hand:

1. Open **Settings → Marketplace** (HACS on Home Assistant before 2026.11), open the menu (⋮)
   and choose **Custom repositories**.
2. Add `https://github.com/forevaclevah2/ha-oto` with type **Integration**.
3. Find **OtO Smart Sprinkler (unofficial)**, download it, and restart Home Assistant.

### Manual

1. Download **Source code (zip)** from the [latest release](https://github.com/forevaclevah2/ha-oto/releases/latest) and unzip it.
2. Copy the `custom_components/oto` folder into your Home Assistant `config/custom_components/`
   folder, so you have `config/custom_components/oto/manifest.json`.
3. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Set up

**Settings → Devices & services → Add integration → OtO Smart Sprinkler (unofficial)**,
then sign in with the email and password you use in the OtO app. Each OtO on the account
becomes a device. If OtO later rejects the password (you changed it in the app), Home
Assistant shows a **Reconfigure / re-authenticate** prompt.

### Options

Open the integration and press **Configure**:

| Option | Default | What it does |
|---|---|---|
| Water now depth | 12.7 mm (0.5 in) | How much water each **Water now** press applies. OtO turns depth into run time from the zone's area. |
| Map rotation | 0° | Turns the zone map image clockwise. 0 puts the nozzle's home direction at the top. |
| Map labels | blank | Optional names for the two ends of the wall, e.g. "toward house". |

## Entities

Entity IDs start with your device's name, for example `binary_sensor.oto_back_yard_watering`.

Per OtO:

| Entity | What it shows |
|---|---|
| **Watering** (binary sensor) | On while the OtO is running any zone. Checked every minute. |
| **Watering zone** (sensor) | The zone running now, or `idle`. Best guess from OtO's run history. |
| **Last run** (sensor) | Time of the most recent run. Attributes: zone, outcome, runtime, OtO's water estimate, and the last 15 runs. |
| **Water last 7 days (OtO estimate)** (sensor) | Gallons applied by completed runs, using OtO's own estimate. |
| **Last watering start / end** (sensors) | When Home Assistant saw watering begin and end. |
| **Zone map** (image) | Live SVG drawing of your zones (below). |
| **Cloud status** (diagnostic sensor) | Raw status from the cloud: battery, Wi-Fi strength, firmware and more. |
| **Push schedule (best-effort stop)** (button) | Re-sends the schedule to the OtO. OtO has no stop command; this often ends a manual run, but not always. |

Per zone:

| Entity | What it shows |
|---|---|
| **⟨zone⟩ last run** (sensor) | Time of the zone's last run. Attributes: watering days, enabled, target depth, rain skip, zone type, area (m²), runs and gallons over the last 89 days, and the zone's pins. |
| **Water now: ⟨zone⟩** (button) | Starts that zone right away at the configured depth. **This runs real water.** |

Zones added or removed in the OtO app show up in Home Assistant within about 15 minutes.

## Satellite map card

The integration ships a dashboard card that draws your zones over satellite imagery. It
loads automatically once the integration is set up; there is nothing to add under
**Resources**. Add it from the card picker (search "OtO") or in YAML:

```yaml
type: custom:oto-map-card
entity: image.oto_back_yard_zone_map
```

| Option | Default | |
|---|---|---|
| `entity` | | Your OtO's **Zone map** image entity (required) |
| `height` | `420` | Map height in pixels |
| `labels` | `true` | Show zone names on the map |
| `max_native_zoom` | detected | Deepest imagery zoom to request. By default the card asks Esri which levels exist at your OtO's spot |

Zones are shaded by how recently they were watered. The running zone is green, disabled
zones are dashed, and a zone whose last run ended in an error has a red outline. Tap a zone
to see when it was last watered.

<img src="images/card-zone-popup.png" alt="Zone details popup" width="520">

### Lining it up

Zones start at your Home Assistant home location, pointing north. OtO only knows angles
relative to its nozzle, so you place it once. As an admin, press **Align**, then:

![Aligning the map](images/card-align.gif)

1. Drag the orange dot onto the spot where your OtO is mounted.
2. Drag the arrow to turn the zones until they sit on your lawn and beds. The dashed line is
   the wall or fence the OtO is mounted on, which usually makes this quick.
3. Fine-tune with the turn and move buttons, and the scale slider (90–110%) if the imagery is
   a little off.
4. Press **Save**. The position is stored in the integration, so every dashboard and device
   sees the same alignment. **Cancel** leaves the saved position as it was.

Size needs no setting: pins are stored in meters, so zones are drawn to scale.

### Zone map image

The **Zone map** image entity is the same map without imagery, for a **Picture entity**
card or for notifications. It is drawn around the OtO, with the mounting wall as a hatched
bar and rings every 2 m. Use the **Map rotation** option to turn it.

![Zone map image](images/zone-map-demo.png)

## Limits

- **Cloud only.** Everything goes through OtO's cloud. If the cloud or your OtO's Wi-Fi is
  down, entities go unavailable until it is back.
- **Device-level state.** OtO reports that it is watering, not which zone. The **Watering
  zone** sensor and the green zone on the map are a best guess from the run history.
- **Estimates, not meters.** Gallons are OtO's own estimate (target depth × zone area).
- **No stop command.** The best-effort stop only re-sends the schedule.
- **Refresh rates.** Status every 60 s. Zones, schedule and history every 15 minutes, and
  every 5 minutes while watering. History covers the last 89 days (the cloud refuses more).
- **Imagery.** Esri's satellite imagery can be a few years old or offset by a meter or two;
  that is what the scale slider and fine-tune buttons are for.

## Troubleshooting

- **"Invalid authentication" or a re-authenticate prompt.** Sign in to the OtO app with the
  same email and password to check them, then re-enter the password in Home Assistant.
- **Entities unavailable.** Check that the OtO app can see the sprinkler. The log notes when
  the OtO cloud is unreachable and when it comes back.
- **"Custom element doesn't exist: oto-map-card".** Reload the browser page (on the phone
  app: Settings → Companion app → Debugging → Reset frontend cache). The card does not load
  in Home Assistant's safe mode.
- **Map is at the wrong place.** Press **Align** and move it; see above. Only admins see Align.
- **Something else.** Turn on debug logging, reproduce the problem, and open an
  [issue](https://github.com/forevaclevah2/ha-oto/issues) with the log and the diagnostics file:

  ```yaml
  logger:
    logs:
      custom_components.oto: debug
  ```

  Diagnostics: **Settings → Devices & services → OtO → ⋮ → Download diagnostics**. The file
  leaves out your email, password, account and device IDs, and the map's coordinates; read
  it before you post it.

## Privacy

- **OtO's cloud.** Your OtO email and password are stored in Home Assistant's config entry,
  like other cloud integrations. Home Assistant signs in to OtO's cloud (Google Firebase
  sign-in and OtO's own Google Cloud services) to read status, zones, schedule and run
  history, and to send Water now and schedule pushes. Nothing else is sent to OtO.
- **Esri.** The map card is loaded by your browser, and your browser fetches the satellite
  tiles straight from Esri's ArcGIS Online servers, as any web map does. Esri sees the tiles'
  area (around your yard), your IP address and the usual browser headers. Home Assistant
  itself sends nothing to Esri.
- **Nothing else.** No analytics, no other servers. The map's position is stored in your Home
  Assistant only.

## Remove

**Settings → Devices & services → OtO → ⋮ → Delete**, then remove the repository in HACS (or
delete `config/custom_components/oto`) and restart. Delete any `oto-map-card` cards from your
dashboards. Your OtO and its app are not affected.

## Credits

The cloud sign-in and endpoints are ported from
[homebridge-oto](https://github.com/jonnadul/homebridge-oto) by jonnadul (Apache-2.0). The
map card bundles [Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause). Imagery: Esri World
Imagery. See [NOTICE](NOTICE). Run history, the maps and the Home Assistant entities are new
in this project.

## License

[Apache License 2.0](LICENSE)
