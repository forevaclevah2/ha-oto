# OtO Smart Sprinkler for Home Assistant (unofficial)

A Home Assistant custom integration for the OtO robotic
sprinkler. It shows whether the OtO is watering and its run history, draws a live map
of your zones, and has a "Water now" button for each zone.

> **Unofficial.** OtO has no public API. This integration uses the same private cloud
> service as the OtO app, so an app or backend update can break it without warning.
> It is not affiliated with, endorsed by, or supported by OtO or Rain Bird.

![Zone map (demo data)](images/zone-map-demo.png)

## Install

### HACS (custom repository)

1. In HACS, open the menu (⋮) and choose **Custom repositories**.
2. Add `https://github.com/forevaclevah2/ha-oto` with type **Integration**.
3. Install **OtO Smart Sprinkler (unofficial)** and restart Home Assistant.

### Manual

Copy `custom_components/oto` into your Home Assistant `config/custom_components/`
folder and restart.

## Set up

**Settings → Devices & services → Add integration → OtO Smart Sprinkler (unofficial)**,
then sign in with the email and password you use in the OtO app. Home Assistant keeps
the login in its config entry, the same way other cloud integrations do.

Options (the gear on the integration):

| Option | Default | What it does |
|---|---|---|
| Water Now depth | 12.7 mm (0.5 in) | Depth each **Water now** press applies |
| Map rotation | 0° | Turns the zone map clockwise so it matches how you see your yard |
| Map labels | blank | Names for the two ends of the wall, e.g. "toward house" |

## Entities

Per OtO device:

| Entity | Notes |
|---|---|
| **Watering** (binary sensor) | On while the OtO is watering. Polled every 60 s. |
| **Watering zone** | Name of the zone running now, or `idle` |
| **Last run** | Time of the most recent run, with its zone, outcome, runtime and a list of recent runs |
| **Water last 7 days (OtO estimate)** | Gallons from OtO's own per-run estimate |
| **Last watering start / end** | When Home Assistant saw watering begin and end |
| **Zone map** (image) | Live SVG map of your zones (see below) |
| **Cloud status** (diagnostic) | Raw status fields from the cloud, including battery |
| **Push schedule (best-effort stop)** (button) | Re-sends the schedule. There is no real stop command, so this may or may not end a run. |

Per zone:

| Entity | Notes |
|---|---|
| **⟨zone⟩ last run** | Time of the zone's last run. Attributes: watering days, enabled, target depth, rain skip, zone type, area (m²), runs and gallons over the last 89 days, and the zone's pins. |
| **Water now: ⟨zone⟩** (button) | Starts watering that zone right away. **This runs real water.** |

## Zone map

The map is drawn from the pins you placed when drawing each zone in the OtO app. Each pin
is a nozzle angle and a throw distance, so the map shows the zones at true scale around
the OtO.

- Zones are shaded by how recently they were watered. The zone being watered pulses green,
  disabled zones are dashed, and a zone whose last run ended in an error has a red outline.
- The hatched bar is the wall or fence the OtO is mounted on. The integration fits it as
  the straightest line behind all of your pins, so it lines up with zones drawn along the
  wall's base.
- Angles are measured from the nozzle's home direction, not from north. Use the rotation
  option to turn the map so it reads the way you see your yard.

Show it on a dashboard with a **Picture entity** card.

## Satellite map card

The integration also ships a dashboard card that draws your zones over satellite imagery.
Nothing extra to install: it loads automatically once the integration is set up.

```yaml
type: custom:oto-map-card
entity: image.your_oto_zone_map
```

| Option | Default | |
|---|---|---|
| `entity` | | Your OtO's zone map image entity |
| `height` | `420` | Map height in pixels |
| `labels` | `true` | Show zone names on the map |
| `max_native_zoom` | detected | Deepest imagery zoom level to request. By default the card asks Esri which levels exist where your OtO is |

**Lining it up.** The zones start out at your Home Assistant home location, facing north.
An admin presses **Align**, then:

1. Drags the orange dot onto the spot where the OtO is mounted.
2. Drags the arrow until the zones sit on the lawn and beds. The dashed line is the wall the
   OtO is mounted on, which usually makes this quick.
3. Fine-tunes with the turn and move buttons, and the scale slider (90 to 110%) if the
   imagery is a little off.
4. Presses **Save**. The position and heading are stored in the integration, so every
   dashboard and device uses them.

Size needs no setting: pins are stored in meters, so the zones are drawn at true scale.
Tap a zone to see when it was last watered.

Imagery: Esri World Imagery, free with attribution, which the card shows. Your browser loads
the tiles directly from Esri. No Google key is needed.

## Limits

- Volumes are OtO's estimates (target depth × zone area), not metered water.
- Zone, schedule and history data refresh every 15 minutes. History covers the last 89
  days (the cloud refuses longer ranges).
- The **Watering zone** sensor and the green highlight on the map use OtO's run history to
  guess which zone is running.

## Credits

The cloud transport (sign-in, endpoints, Water Now and schedule push) is ported from
[homebridge-oto](https://github.com/jonnadul/homebridge-oto) by jonnadul (Apache-2.0).
See [NOTICE](NOTICE). Run history, the zone map and the Home Assistant entities are new
in this project.

## License

[Apache License 2.0](LICENSE)
