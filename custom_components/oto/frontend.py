"""Serve the satellite map card and load it on every dashboard."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN, STATIC_URL

FILES = Path(__file__).parent / "frontend_files"


async def async_register_frontend(hass: HomeAssistant) -> None:
    version = (await async_get_integration(hass, DOMAIN)).version
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(FILES), True)])
    add_extra_js_url(hass, f"{STATIC_URL}/oto-map-card.js?v={version}")
