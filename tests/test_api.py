"""The HTTP client against mocked OtO endpoints."""

import json

import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.oto.api import OtoApiError, OtoAuthError, OtoClient
from custom_components.oto.const import EMS, IDENTITY_TOOLKIT, SCHEDULER, SECURE_TOKEN

from .conftest import DEVICE_ID, UID, load

SIGN_IN = f"{IDENTITY_TOOLKIT}/accounts:signInWithPassword"


@pytest.fixture
def client(hass):
    return OtoClient(async_get_clientsession(hass), "someone@example.com", "pw")


async def test_login_and_reads(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.get(f"{EMS}/account/{UID}/devices", json=load("devices.json"))
    aioclient_mock.get(f"{EMS}/account/{UID}/device/{DEVICE_ID}/zones", json=load("zones.json"))
    aioclient_mock.get(f"{EMS}/device/{DEVICE_ID}/status", json=load("status_idle.json"))
    aioclient_mock.get(f"{EMS}/account/{UID}/events", json=load("events.json"))
    devices = await client.async_devices()
    assert client.uid == UID
    assert devices[0]["unitName"] == DEVICE_ID
    assert len(await client.async_zones(DEVICE_ID)) == 4
    assert (await client.async_status(DEVICE_ID))["pathIndex"] is None
    assert len(await client.async_events("2026-07-01", "2026-07-15")) == 6
    # GETs carry the bearer token and no Content-Type (EMS rejects one)
    _method, _url, _data, headers = aioclient_mock.mock_calls[1]
    assert headers["Authorization"] == "Bearer fake-id-token"


@pytest.mark.parametrize("message", ["INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND"])
async def test_bad_login_is_auth_error(hass, aioclient_mock, client, message):
    aioclient_mock.post(SIGN_IN, status=400, json={"error": {"message": message}})
    with pytest.raises(OtoAuthError):
        await client.async_login()


async def test_rate_limit_is_not_auth_error(hass, aioclient_mock, client):
    aioclient_mock.post(
        SIGN_IN, status=400, json={"error": {"message": "TOO_MANY_ATTEMPTS_TRY_LATER : Try again later."}}
    )
    with pytest.raises(OtoApiError):
        await client.async_login()


async def test_non_json_is_api_error(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, status=502, text="<html>Bad gateway</html>")
    with pytest.raises(OtoApiError):
        await client.async_login()


@pytest.mark.parametrize("body", [{"message": "try later"}, None, "oops"])
async def test_unexpected_list_body_is_api_error(hass, aioclient_mock, client, body):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.get(f"{EMS}/account/{UID}/devices", text=json.dumps(body))
    aioclient_mock.get(f"{EMS}/account/{UID}/device/{DEVICE_ID}/zones", text=json.dumps(body))
    with pytest.raises(OtoApiError, match="^devices: unexpected response$"):
        await client.async_devices()
    with pytest.raises(OtoApiError, match="^zones: unexpected response$"):
        await client.async_zones(DEVICE_ID)


async def test_empty_list_is_valid(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.get(f"{EMS}/account/{UID}/devices", json=[])
    aioclient_mock.get(f"{EMS}/account/{UID}/device/{DEVICE_ID}/zones", json=[])
    assert await client.async_devices() == []
    assert await client.async_zones(DEVICE_ID) == []


async def test_errors_do_not_leak_ids(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.get(f"{EMS}/device/{DEVICE_ID}/status", status=500, text="boom")
    with pytest.raises(OtoApiError) as err:
        await client.async_status(DEVICE_ID)
    assert DEVICE_ID not in str(err.value) and UID not in str(err.value)
    assert str(err.value) == "status: HTTP 500"


async def test_401_refreshes_token_once(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.post(
        f"{SECURE_TOKEN}/token",
        json={"id_token": "t2", "refresh_token": "r2", "user_id": UID, "expires_in": "3600"},
    )
    aioclient_mock.get(f"{EMS}/device/{DEVICE_ID}/status", status=401)
    with pytest.raises(OtoApiError, match="status: HTTP 401"):
        await client.async_status(DEVICE_ID)
    assert any(str(url).startswith(SECURE_TOKEN) for _m, url, _d, _h in aioclient_mock.mock_calls)


async def test_water_now_body(hass, aioclient_mock, client):
    aioclient_mock.post(SIGN_IN, json=load("login.json"))
    aioclient_mock.post(f"{SCHEDULER}/manual-start", json={"schedule_item": {"runtime_min": 3}})
    res = await client.async_water_now(DEVICE_ID, "zone-lawn", 6.35)
    assert res["schedule_item"]["runtime_min"] == 3
    _m, _u, body, _h = aioclient_mock.mock_calls[-1]
    assert body == {"uid": UID, "deviceId": DEVICE_ID, "zoneId": "zone-lawn", "wateringQuantity": 6.35}
