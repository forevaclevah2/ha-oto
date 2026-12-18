"""Config flow: the user types their OtO app login into Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import OtoApiError, OtoAuthError, OtoClient
from .const import (
    CONF_DEPTH_MM,
    CONF_LABEL_0,
    CONF_LABEL_180,
    CONF_ROTATION,
    DEFAULT_DEPTH_MM,
    DEFAULT_LABEL_0,
    DEFAULT_LABEL_180,
    DEFAULT_ROTATION,
    DOMAIN,
)

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
        vol.Required(CONF_PASSWORD): PASSWORD,
    }
)


async def _validate(hass, email: str, password: str) -> tuple[str | None, list[dict], str | None]:
    """Sign in and list devices. Returns (account uid, devices, error key)."""
    client = OtoClient(async_get_clientsession(hass), email, password)
    try:
        await client.async_login()
        devices = await client.async_devices()
    except OtoAuthError:
        return None, [], "invalid_auth"
    except (OtoApiError, aiohttp.ClientError, TimeoutError):
        return None, [], "cannot_connect"
    return client.uid, devices, None


def _title(devices: list[dict]) -> str:
    # The account email is deliberately not used: titles show up in screenshots and diagnostics.
    names = [d.get("userName") for d in devices if d.get("userName")]
    return f"OtO {names[0]}" if len(names) == 1 else "OtO"


class OtoConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            uid, devices, err = await _validate(self.hass, email, user_input[CONF_PASSWORD])
            if err:
                errors["base"] = err
            else:
                await self.async_set_unique_id(uid)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=_title(devices),
                    data={CONF_EMAIL: email, CONF_PASSWORD: user_input[CONF_PASSWORD]},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, {CONF_EMAIL: user_input[CONF_EMAIL]} if user_input else {}
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            uid, _devices, err = await _validate(self.hass, entry.data[CONF_EMAIL], user_input[CONF_PASSWORD])
            if err:
                errors["base"] = err
            else:
                await self.async_set_unique_id(uid)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OtoOptionsFlow()


class OtoOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data={**self.config_entry.options, **user_input})
        o = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_DEPTH_MM, default=o.get(CONF_DEPTH_MM, DEFAULT_DEPTH_MM)): vol.All(
                    vol.Coerce(float), vol.Range(min=1, max=40)
                ),
                vol.Required(CONF_ROTATION, default=o.get(CONF_ROTATION, DEFAULT_ROTATION)): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=359)
                ),
                vol.Optional(CONF_LABEL_0, default=o.get(CONF_LABEL_0, DEFAULT_LABEL_0)): str,
                vol.Optional(CONF_LABEL_180, default=o.get(CONF_LABEL_180, DEFAULT_LABEL_180)): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
