"""Constants for the unofficial OtO integration.

Endpoints and the Firebase web key come from homebridge-oto (Apache-2.0,
github.com/jonnadul/homebridge-oto), which reverse-engineered the OtO app.
OtO has no public API, so any app update can break this.
"""

from datetime import timedelta

DOMAIN = "oto"

FIREBASE_API_KEY = "AIzaSyBlkDTR_GZSnGJuXdWAtH65ceeXyHtSrIs"
IDENTITY_TOOLKIT = "https://identitytoolkit.googleapis.com/v1"
SECURE_TOKEN = "https://securetoken.googleapis.com/v1"
EMS = "https://oto-cloud-service-ems-prod-716180884817.us-central1.run.app"
SCHEDULER = "https://oto-cloud-service-scheduler-prod-716180884817.us-central1.run.app"

CONF_DEPTH_MM = "water_now_depth_mm"
DEFAULT_DEPTH_MM = 12.7  # about 0.5 inch, the homebridge-oto default

# Zone map. OtO angles are relative to the nozzle's home direction, not north.
# Rotation turns the drawing clockwise; the labels name the two ends of the wall.
CONF_ROTATION = "map_rotation_deg"
CONF_LABEL_0 = "map_label_home"
CONF_LABEL_180 = "map_label_opposite"
DEFAULT_ROTATION = 0
DEFAULT_LABEL_0 = ""
DEFAULT_LABEL_180 = ""

STATUS_INTERVAL = timedelta(seconds=60)
ZONE_REFRESH_EVERY = 15  # refresh zone list every N status polls
EVENTS_WHILE_WATERING_EVERY = 5  # while watering, refetch run history every N polls
EVENT_DAYS = 89  # history window fetched (API rejects ranges over 90 days)
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]  # wateringArray order, confirmed 2026-12-17

# Satellite map card: where the OtO sits and which compass bearing its home direction faces.
CONF_ANCHORS = "map_anchors"  # {device_id: {"lat", "lon", "bearing", "scale"}}
STATIC_URL = "/oto_static"
