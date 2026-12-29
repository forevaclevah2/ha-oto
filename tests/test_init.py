"""Setup, the coordinator, entities, outages, reauth trigger, stale zones and diagnostics."""

import json
from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.oto import async_remove_config_entry_device
from custom_components.oto.api import OtoApiError, OtoAuthError
from custom_components.oto.const import DOMAIN, EMS, IDENTITY_TOOLKIT
from custom_components.oto.diagnostics import async_get_config_entry_diagnostics

from .conftest import DEVICE_ID, EMAIL, PASSWORD, UID, load

PREFIX = "oto_test_yard"


async def _tick(hass, minutes=1):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minutes, seconds=1))
    await hass.async_block_till_done()


async def test_setup_creates_entities(hass, loaded):
    assert loaded.state is ConfigEntryState.LOADED
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_OFF
    assert hass.states.get(f"sensor.{PREFIX}_watering_zone").state == "idle"
    assert hass.states.get(f"sensor.{PREFIX}_water_last_7_days_oto_estimate") is not None
    assert hass.states.get(f"image.{PREFIX}_zone_map") is not None
    for zone in ("front_lawn", "rose_bed", "lemon_tree", "side_bed"):
        assert hass.states.get(f"sensor.{PREFIX}_{zone}_last_run") is not None
        assert hass.states.get(f"button.{PREFIX}_water_now_{zone}") is not None
    lawn = hass.states.get(f"sensor.{PREFIX}_front_lawn_last_run")
    assert lawn.attributes["zone_type"] == "area"
    assert lawn.attributes["area_m2"] == 22.5
    assert lawn.attributes["watering_days"] == ["Mon", "Thu"]
    # the other device's event is not counted
    last = hass.states.get(f"sensor.{PREFIX}_last_run")
    assert all(r["zone"] != "Other device" for r in last.attributes["recent_runs"])
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)
    assert (DOMAIN, DEVICE_ID) in device.identifiers
    assert device.name == "OtO Test Yard"
    assert device.sw_version == "1.2.3-test"


async def test_setup_retries_when_cloud_down(hass, cloud, entry):
    cloud.error = aiohttp.ClientConnectionError("down")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_auth_failure_starts_reauth(hass, cloud, entry):
    cloud.error = OtoAuthError("INVALID_PASSWORD")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert flows and flows[0]["context"]["source"] == "reauth"


async def test_watering_transition_and_outage(hass, cloud, loaded):
    cloud.status = load("status_watering.json")
    await _tick(hass)
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_ON
    assert hass.states.get(f"sensor.{PREFIX}_watering_zone").state == "Front lawn"
    assert hass.states.get(f"sensor.{PREFIX}_last_watering_start").state not in ("unknown", None)

    cloud.calls.clear()
    await _tick(hass)  # the poll after a change refetches history
    assert "events" in cloud.calls

    cloud.status = load("status_idle.json")
    await _tick(hass)
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_OFF
    assert hass.states.get(f"sensor.{PREFIX}_last_watering_end").state not in ("unknown", None)

    cloud.error = aiohttp.ClientConnectionError("down")
    await _tick(hass)
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_UNAVAILABLE
    cloud.error = OtoApiError("status: HTTP 500")
    await _tick(hass)
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_UNAVAILABLE

    cloud.error = None
    await _tick(hass)
    assert hass.states.get(f"binary_sensor.{PREFIX}_watering").state == STATE_OFF


async def test_idle_polls_skip_history(hass, cloud, loaded):
    cloud.calls.clear()
    await _tick(hass)
    assert cloud.calls == ["status"]


async def test_zone_removed_in_app_reloads_and_cleans_up(hass, cloud, loaded):
    ent_reg = er.async_get(hass)
    assert ent_reg.async_get(f"sensor.{PREFIX}_side_bed_last_run")
    cloud.zones = [z for z in cloud.zones if z["zoneId"] != "zone-side"]
    # the zone list refreshes every 15 polls
    for _ in range(15):
        await _tick(hass)
    await hass.async_block_till_done()
    assert ent_reg.async_get(f"sensor.{PREFIX}_side_bed_last_run") is None
    assert ent_reg.async_get(f"button.{PREFIX}_water_now_side_bed") is None
    assert ent_reg.async_get(f"sensor.{PREFIX}_front_lawn_last_run")


async def test_unexpected_zone_body_keeps_entities(hass, aioclient_mock, entry):
    """Runs the real client: a malformed zone list is a failed update, not deleted zones."""

    def mock_cloud(zones):
        aioclient_mock.clear_requests()
        aioclient_mock.post(f"{IDENTITY_TOOLKIT}/accounts:signInWithPassword", json=load("login.json"))
        aioclient_mock.get(f"{EMS}/account/{UID}/devices", json=load("devices.json"))
        aioclient_mock.get(f"{EMS}/account/{UID}/device/{DEVICE_ID}/zones", json=zones)
        aioclient_mock.get(f"{EMS}/device/{DEVICE_ID}/status", json=load("status_idle.json"))
        aioclient_mock.get(f"{EMS}/account/{UID}/events", json=load("events.json"))

    mock_cloud(load("zones.json"))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    ent_reg = er.async_get(hass)
    before = {e.entity_id for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)}
    zone_entity = f"sensor.{PREFIX}_front_lawn_last_run"
    assert zone_entity in before

    mock_cloud({"message": "try later"})
    for _ in range(15):  # the zone list refreshes every 15 polls
        await _tick(hass)
    assert hass.states.get(zone_entity).state == STATE_UNAVAILABLE
    assert {e.entity_id for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)} == before

    mock_cloud(load("zones.json"))
    await _tick(hass)
    assert hass.states.get(zone_entity).state != STATE_UNAVAILABLE


async def test_remove_device(hass, loaded):
    dev_reg = dr.async_get(hass)
    (live,) = dr.async_entries_for_config_entry(dev_reg, loaded.entry_id)
    assert not await async_remove_config_entry_device(hass, loaded, live)
    gone = dev_reg.async_get_or_create(config_entry_id=loaded.entry_id, identifiers={(DOMAIN, "oto-gone")})
    assert await async_remove_config_entry_device(hass, loaded, gone)


async def test_anchor_save_does_not_reload(hass, cloud, loaded):
    cloud.calls.clear()
    hass.config_entries.async_update_entry(
        loaded, options={**loaded.options, "map_anchors": {DEVICE_ID: {"lat": 1, "lon": 2, "bearing": 3, "scale": 1}}}
    )
    await hass.async_block_till_done()
    assert "login" not in cloud.calls and "devices" not in cloud.calls


async def test_unload(hass, loaded):
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


async def test_diagnostics_redacted(hass, loaded):
    diag = await async_get_config_entry_diagnostics(hass, loaded)
    text = json.dumps(diag, default=str)
    for secret in (
        EMAIL,
        PASSWORD,
        UID,
        DEVICE_ID,
        "fake-device-secret-0001",
        "40.123",
        "-74.765",
        "OtO Test Yard",
        "private-note",
    ):
        assert secret not in text, secret
    anchor = diag["entry"]["options"]["map_anchors"]["**device_1**"]
    assert anchor["bearing"] == 90.0
    assert diag["devices"]["**device_1**"]["zones"]
