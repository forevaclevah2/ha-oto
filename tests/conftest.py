"""Shared fixtures: a fake OtO cloud client loaded from tests/fixtures."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from pytest_homeassistant.common import MockConfigEntry

from custom_components.oto.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"
EMAIL = "someone@example.com"
PASSWORD = "not-a-real-password"


def load(name: str):
    return json.loads((FIXTURES / name).read_text())


UID = load("login.json")["localId"]
DEVICE_ID = load("devices.json")[0]["unitName"]


class FakeCloud:
    """Stands in for OtoClient. Tests change its attributes to simulate the cloud."""

    def __init__(self) -> None:
        self.devices = load("devices.json")
        self.zones = load("zones.json")
        self.status = load("status_idle.json")
        self.events = load("events.json")["events"]
        self.error: Exception | None = None
        self.login_error: Exception | None = None
        self.calls: list[str] = []

    def client(self, session, email, password):
        cloud = self

        class Client:
            uid = None

            async def async_login(self):
                cloud.calls.append("login")
                if cloud.login_error:
                    raise cloud.login_error
                self.uid = UID

            async def _call(self, name, value):
                cloud.calls.append(name)
                if cloud.error:
                    raise cloud.error
                self.uid = UID
                return copy.deepcopy(value)

            async def async_devices(self):
                if cloud.login_error:
                    raise cloud.login_error
                return await self._call("devices", cloud.devices)

            async def async_zones(self, device_id):
                return await self._call("zones", cloud.zones)

            async def async_status(self, device_id):
                return await self._call("status", cloud.status)

            async def async_events(self, start, end):
                return await self._call("events", cloud.events)

            async def async_water_now(self, device_id, zone_id, depth_mm):
                return await self._call(
                    "water_now",
                    {"schedule_item": {"runtime_min": 4.2, "irrigationQuantity": {"path": {"waterVolume_L": 9.5}}}},
                )

            async def async_resync(self, device_id):
                await self._call("resync", None)

        return Client()


@pytest.fixture(autouse=True)
def no_frontend(hass):
    """The real frontend needs the hass_frontend package; the card files are tested on their own."""
    hass.config.components.add("frontend")
    with patch("custom_components.oto.async_register_frontend") as reg:
        yield reg


@pytest.fixture
def cloud():
    fake = FakeCloud()
    with (
        patch("custom_components.oto.OtoClient", side_effect=fake.client),
        patch("custom_components.oto.config_flow.OtoClient", side_effect=fake.client),
    ):
        yield fake


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="OtO Test Yard",
        unique_id=UID,
        data={CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD},
        options={"map_anchors": {DEVICE_ID: {"lat": 40.1234567, "lon": -74.7654321, "bearing": 90.0, "scale": 1.0}}},
    )


@pytest.fixture
async def loaded(hass, cloud, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
