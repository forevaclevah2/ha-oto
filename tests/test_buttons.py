"""Buttons call the (fake) cloud only; nothing here can reach a real sprinkler."""

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.oto.api import OtoApiError

from .conftest import DEVICE_ID

PREFIX = "oto_test_yard"


async def _press(hass, entity_id):
    await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)


async def test_water_now(hass, cloud, loaded):
    await _press(hass, f"button.{PREFIX}_water_now_front_lawn")
    assert "water_now" in cloud.calls
    st = hass.states.get(f"button.{PREFIX}_water_now_front_lawn")
    assert st.attributes["last_runtime_min"] == 4.2
    assert st.attributes["depth_mm"] == 12.7


async def test_water_now_error_is_translated(hass, cloud, loaded):
    cloud.error = OtoApiError("manual-start: HTTP 500")
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass, f"button.{PREFIX}_water_now_front_lawn")
    assert err.value.translation_key == "water_now_failed"
    assert DEVICE_ID not in str(err.value)


async def test_resync(hass, cloud, loaded):
    await _press(hass, f"button.{PREFIX}_push_schedule_best_effort_stop")
    assert "resync" in cloud.calls
