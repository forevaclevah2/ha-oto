"""Config, reauth and options flows."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.data_entry_flow import FlowResultType

from custom_components.oto.api import OtoApiError, OtoAuthError
from custom_components.oto.const import DOMAIN

from .conftest import EMAIL, PASSWORD, UID


async def test_user_flow_creates_entry(hass, cloud):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: f"  {EMAIL} ", CONF_PASSWORD: PASSWORD}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "OtO Test Yard"
    assert EMAIL not in result["title"]
    assert result["data"] == {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
    assert result["result"].unique_id == UID


async def test_user_flow_errors_then_recovers(hass, cloud):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    cloud.login_error = OtoAuthError("INVALID_LOGIN_CREDENTIALS")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "x"})
    assert result["errors"] == {"base": "invalid_auth"}

    cloud.login_error = OtoApiError("sign-in: HTTP 503")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "x"})
    assert result["errors"] == {"base": "cannot_connect"}

    cloud.login_error = TimeoutError()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: "x"})
    assert result["errors"] == {"base": "cannot_connect"}

    cloud.login_error = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_title_without_single_device_name(hass, cloud):
    cloud.devices = [{"unitName": "a"}, {"unitName": "b", "userName": "B"}, {"unitName": "c", "userName": "C"}]
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
    )
    assert result["title"] == "OtO"


async def test_same_account_twice_aborts(hass, cloud, entry):
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_updates_password(hass, cloud, loaded):
    result = await loaded.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    cloud.login_error = OtoAuthError("INVALID_PASSWORD")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    cloud.login_error = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "new-password"})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert loaded.data[CONF_PASSWORD] == "new-password"
    assert loaded.data[CONF_EMAIL] == EMAIL


async def test_reauth_rejects_other_account(hass, cloud, loaded, monkeypatch):
    import custom_components.oto.config_flow as cf

    async def other(hass, email, password):
        return "someone-else", [], None

    monkeypatch.setattr(cf, "_validate", other)
    result = await loaded.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PASSWORD: "p"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert loaded.data[CONF_PASSWORD] == PASSWORD


async def test_options_flow_keeps_anchors(hass, cloud, loaded):
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"water_now_depth_mm": 6, "map_rotation_deg": 90, "map_label_home": "house", "map_label_opposite": "fence"},
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded.options["water_now_depth_mm"] == 6
    assert loaded.options["map_rotation_deg"] == 90
    assert "map_anchors" in loaded.options
