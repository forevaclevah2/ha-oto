"""Live zone map as an image entity (SVG), redrawn when anything on it changes."""

from __future__ import annotations

import hashlib
import re

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_LABEL_0, CONF_LABEL_180, CONF_ROTATION, DEFAULT_LABEL_0, DEFAULT_LABEL_180, DEFAULT_ROTATION
from .coordinator import OtoConfigEntry
from .entity import OtoEntity
from .yardmap import render_svg

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: OtoConfigEntry, add: AddEntitiesCallback) -> None:
    coord = entry.runtime_data
    add(OtoZoneMap(hass, coord, did, entry) for did in coord.devices)


class OtoZoneMap(OtoEntity, ImageEntity):
    _attr_translation_key = "zone_map"
    _attr_content_type = "image/svg+xml"

    def __init__(self, hass, coord, did, entry: OtoConfigEntry) -> None:
        OtoEntity.__init__(self, coord, did)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = f"{did}_zone_map"
        self._opts = entry.options
        self._svg = b""
        self._hash = ""
        self._render()

    def _render(self) -> None:
        dev = self.device
        now = dt_util.utcnow()
        svg = render_svg(
            dev.zones,
            dev.events,
            now,
            watering=dev.watering,
            rotation_deg=float(self._opts.get(CONF_ROTATION, DEFAULT_ROTATION)),
            label_0=self._opts.get(CONF_LABEL_0, DEFAULT_LABEL_0),
            label_180=self._opts.get(CONF_LABEL_180, DEFAULT_LABEL_180),
            title=f"OtO {dev.name}",
            local_now=dt_util.as_local(now),
        )
        # ignore the clock in the header so the picture only "changes" when the map does
        h = hashlib.sha1(re.sub(r" · [A-Z][a-z]{2} \d+, [^<]*<", "<", svg).encode()).hexdigest()
        self._svg = svg.encode()
        if h != self._hash:
            self._hash = h
            self._attr_image_last_updated = now

    @callback
    def _handle_coordinator_update(self) -> None:
        self._render()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        return self._svg
