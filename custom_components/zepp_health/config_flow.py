"""Config flow: le credenziali si inseriscono nell'interfaccia di Home Assistant."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ZeppApi, ZeppApiError, ZeppAuthError
from .const import CONF_API_BASE, CONF_APP_TOKEN, CONF_USER_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)

SCHEMA = vol.Schema({vol.Required(CONF_EMAIL): str, vol.Required(CONF_PASSWORD): str})


class ZeppConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _detail = ""

    async def _try_login(self, email: str, password: str) -> tuple[ZeppApi | None, str | None]:
        api = ZeppApi(async_get_clientsession(self.hass))
        try:
            await api.login(email, password)
        except ZeppAuthError as e:
            self._detail = str(e)
            return None, "invalid_auth"
        except ZeppApiError as e:
            self._detail = str(e)
            return None, "cannot_connect"
        except Exception as e:  # noqa: BLE001
            _LOGGER.exception("Errore inatteso nel login Zepp")
            self._detail = f"{type(e).__name__}: {e}"
            return None, "unknown"
        return api, None

    def _data(self, email, password, api: ZeppApi) -> dict:
        return {CONF_EMAIL: email, CONF_PASSWORD: password, CONF_APP_TOKEN: api.app_token,
                CONF_USER_ID: api.user_id, CONF_API_BASE: api.api_base}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            api, err = await self._try_login(email, user_input[CONF_PASSWORD])
            if api:
                await self.async_set_unique_id(api.user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Zepp {email}", data=self._data(email, user_input[CONF_PASSWORD], api))
            errors["base"] = err
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors,
                                    description_placeholders={"detail": self._detail})

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api, err = await self._try_login(user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD])
            if api:
                return self.async_update_reload_and_abort(
                    entry, data=self._data(user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD], api))
            errors["base"] = err
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, {CONF_EMAIL: entry.data.get(CONF_EMAIL)}),
            errors=errors, description_placeholders={"detail": self._detail})
