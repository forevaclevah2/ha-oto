"""The card is served from the integration and added to every dashboard."""

from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.oto import frontend
from custom_components.oto.const import STATIC_URL


async def test_register_frontend(hass):
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch.object(frontend, "add_extra_js_url") as add:
        await frontend.async_register_frontend(hass)
    (paths,), _ = hass.http.async_register_static_paths.call_args
    assert paths[0].url_path == STATIC_URL
    assert (frontend.FILES / "oto-map-card.js").is_file()
    assert (frontend.FILES / "leaflet" / "leaflet-src.esm.js").is_file()
    url = add.call_args.args[1]
    assert url.startswith(f"{STATIC_URL}/oto-map-card.js?v=")


def test_card_has_no_external_imports():
    js = (frontend.FILES / "oto-map-card.js").read_text()
    for line in js.splitlines():
        if line.lstrip().startswith("import ") or "import(" in line:
            assert "http" not in line, line
    assert "attribution" in js.lower()
