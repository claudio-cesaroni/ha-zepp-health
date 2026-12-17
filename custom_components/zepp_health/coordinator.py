"""Coordinator: interroga il cloud Zepp ogni 30 minuti."""
from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import parser
from .api import ZeppApi, ZeppApiError, ZeppAuthError
from .const import CONF_API_BASE, CONF_APP_TOKEN, CONF_USER_ID, DOMAIN, UPDATE_INTERVAL_MIN

_LOGGER = logging.getLogger(__name__)


class ZeppCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry,
                         update_interval=timedelta(minutes=UPDATE_INTERVAL_MIN))
        self.entry = entry
        self.api = ZeppApi(async_get_clientsession(hass),
                           entry.data.get(CONF_APP_TOKEN), entry.data.get(CONF_USER_ID),
                           entry.data.get(CONF_API_BASE))
        self.raw: dict = {}  # ultima risposta grezza, per la diagnostica

    async def _relogin(self) -> None:
        email, pwd = self.entry.data.get(CONF_EMAIL), self.entry.data.get(CONF_PASSWORD)
        if not (email and pwd):
            raise ConfigEntryAuthFailed("token scaduto e nessuna password salvata")
        try:
            await self.api.login(email, pwd)
        except ZeppAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        self.hass.config_entries.async_update_entry(self.entry, data={
            **self.entry.data,
            CONF_APP_TOKEN: self.api.app_token,
            CONF_USER_ID: self.api.user_id,
            CONF_API_BASE: self.api.api_base,
        })

    async def _fetch(self) -> dict:
        tz = dt_util.get_default_time_zone()
        now = dt_util.now()
        today = now.date()
        raw = {"band": await self.api.band_data(today - timedelta(days=1), today)}
        data = parser.parse_band_data(raw["band"], tz)

        # eventi: se uno fallisce gli altri sensori restano disponibili
        for key, etype, fn, days in (
            ("stress", "all_day_stress", parser.parse_stress, 2),
            ("spo2", "blood_oxygen", parser.parse_spo2, 3),
            ("pai", "PaiHealthInfo", parser.parse_pai, 3),
        ):
            try:
                raw[key] = await self.api.events(etype, now - timedelta(days=days), now,
                                                 str(self.hass.config.time_zone))
                data.update({k: v for k, v in fn(raw[key], tz).items() if v is not None})
            except ZeppAuthError:
                raise
            except (ZeppApiError, ValueError, KeyError, TypeError) as e:
                _LOGGER.warning("Zepp: impossibile leggere %s: %s", etype, e)
        self.raw = raw
        return data

    async def _async_update_data(self) -> dict:
        try:
            if not self.api.app_token:
                await self._relogin()
            try:
                return await self._fetch()
            except ZeppAuthError:
                _LOGGER.info("Token Zepp scaduto, nuovo login")
                await self._relogin()
                return await self._fetch()
        except ZeppAuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except ZeppApiError as e:
            raise UpdateFailed(str(e)) from e
