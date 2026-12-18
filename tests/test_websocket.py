"""Websocket commands used by the map card."""

from homeassistant.helpers import entity_registry as er

from .conftest import DEVICE_ID

MAP = "image.oto_test_yard_zone_map"


async def test_map(hass, hass_ws_client, loaded):
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "oto/map", "entity_id": MAP})
    msg = await ws.receive_json()
    assert msg["success"], msg
    res = msg["result"]
    assert res["name"] == "OtO Test Yard"
    assert {z["id"] for z in res["zones"]} == {"zone-lawn", "zone-roses", "zone-lemon", "zone-side"}
    assert res["wall"]["normal"]
    assert res["anchor"]["bearing"] == 90.0
    assert res["legend"]


async def test_map_rejects_other_entities(hass, hass_ws_client, loaded):
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "oto/map", "entity_id": "sensor.oto_test_yard_watering_zone"})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "not_found"
    await ws.send_json({"id": 2, "type": "oto/map", "entity_id": "image.nope"})
    assert not (await ws.receive_json())["success"]


async def test_set_and_clear_anchor(hass, hass_ws_client, loaded):
    ws = await hass_ws_client(hass)
    await ws.send_json(
        {
            "id": 1,
            "type": "oto/set_anchor",
            "entity_id": MAP,
            "lat": 51.5,
            "lon": -0.12,
            "bearing": 370.5,
            "scale": 1.05,
        }
    )
    msg = await ws.receive_json()
    assert msg["success"], msg
    assert msg["result"]["anchor"] == {"lat": 51.5, "lon": -0.12, "bearing": 10.5, "scale": 1.05}
    assert loaded.options["map_anchors"][DEVICE_ID]["bearing"] == 10.5
    assert loaded.options.get("water_now_depth_mm") is None  # other options untouched

    await ws.send_json({"id": 2, "type": "oto/set_anchor", "entity_id": MAP, "lat": 99, "lon": 0, "bearing": 0})
    assert not (await ws.receive_json())["success"]  # out of range

    await ws.send_json({"id": 3, "type": "oto/clear_anchor", "entity_id": MAP})
    msg = await ws.receive_json()
    assert msg["success"] and msg["result"] == {"anchor": None}
    assert DEVICE_ID not in loaded.options["map_anchors"]
    assert er.async_get(hass).async_get(MAP)  # still loaded, no reload needed


async def test_set_anchor_requires_admin(hass, hass_ws_client, loaded, hass_read_only_access_token):
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json({"id": 1, "type": "oto/set_anchor", "entity_id": MAP, "lat": 1, "lon": 1, "bearing": 0})
    msg = await ws.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "unauthorized"
