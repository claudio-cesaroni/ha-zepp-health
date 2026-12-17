"""Client asincrono (non ufficiale) per il cloud Zepp/Huami."""
from __future__ import annotations

import logging
import urllib.parse
from datetime import date, datetime

import aiohttp

from .const import DEFAULT_API_BASE

_LOGGER = logging.getLogger(__name__)

TOKEN_URL = "https://api-user.huami.com/registrations/{email}/tokens"
LOGIN_URL = "https://account.huami.com/v2/client/login"
REDIRECT_URI = "https://s3-us-west-2.amazonws.com/hm-registration/successsignin.html"
TIMEOUT = aiohttp.ClientTimeout(total=60)


class ZeppAuthError(Exception):
    """Credenziali o token non validi."""


class ZeppApiError(Exception):
    """Errore di comunicazione con il cloud Zepp."""


class ZeppApi:
    def __init__(self, session: aiohttp.ClientSession, app_token=None,
                 user_id=None, api_base=DEFAULT_API_BASE):
        self._s = session
        self.app_token = app_token
        self.user_id = user_id
        self.api_base = (api_base or DEFAULT_API_BASE).rstrip("/")

    async def login(self, email: str, password: str) -> None:
        """Login email+password -> app_token, user_id, host API regionale."""
        try:
            async with self._s.post(
                TOKEN_URL.format(email=urllib.parse.quote(email)),
                data={
                    "state": "REDIRECTION",
                    "client_id": "HuaMi",
                    "password": password,
                    "redirect_uri": REDIRECT_URI,
                    "region": "us-west-2",
                    "token": "access",
                    "country_code": "IT",
                },
                allow_redirects=False,
                timeout=TIMEOUT,
            ) as r:
                loc = r.headers.get("Location", "")
                status = r.status
            q = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
            if "access" not in q:
                err = q.get("error", [str(status)])[0]
                if err in ("401", "0102"):
                    raise ZeppAuthError(f"credenziali errate ({err})")
                raise ZeppApiError(f"login step 1: errore {err}")
            access = q["access"][0]
            country = q.get("country_code", ["IT"])[0]

            async with self._s.post(
                LOGIN_URL,
                data={
                    "app_name": "com.xiaomi.hm.health",
                    "app_version": "4.0.9",
                    "code": access,
                    "country_code": country,
                    "device_id": "02:00:00:00:00:00",
                    "device_model": "android_phone",
                    "grant_type": "access_token",
                    "third_name": "huami",
                    "allow_registration": "false",
                    "dn": "account.huami.com,api-user.huami.com,api-watch.huami.com,"
                          "api-analytics.huami.com,app-analytics.huami.com,api-mifit.huami.com",
                },
                timeout=TIMEOUT,
            ) as r:
                j = await r.json(content_type=None)
        except aiohttp.ClientError as e:
            raise ZeppApiError(f"rete: {e}") from e

        info = (j or {}).get("token_info")
        if not info:
            raise ZeppApiError(f"login step 2: risposta inattesa {j}")
        self.app_token = info["app_token"]
        self.user_id = str(info["user_id"])
        for d in j.get("domains") or []:
            host = d.get("host", "")
            if host.startswith("api-mifit"):
                self.api_base = "https://" + host
                break
        _LOGGER.debug("Login Zepp OK, user_id=%s api=%s", self.user_id, self.api_base)

    async def _get(self, path: str, params: dict):
        url = self.api_base + path
        try:
            async with self._s.get(url, params=params, timeout=TIMEOUT,
                                   headers={"apptoken": self.app_token}) as r:
                if r.status in (401, 403):
                    raise ZeppAuthError(f"token non valido ({r.status})")
                if r.status >= 400:
                    raise ZeppApiError(f"{path}: HTTP {r.status}")
                return await r.json(content_type=None)
        except aiohttp.ClientError as e:
            raise ZeppApiError(f"rete: {e}") from e

    async def band_data(self, start: date, end: date) -> dict:
        """Dati giornalieri dettagliati: summary (passi/sonno) + data_hr (HR al minuto)."""
        return await self._get("/v1/data/band_data.json", {
            "query_type": "detail",
            "device_type": "android_phone",
            "userid": self.user_id,
            "from_date": start.isoformat(),
            "to_date": end.isoformat(),
        })

    async def events(self, event_type: str, start: datetime, end: datetime,
                     tz: str = "Europe/Rome") -> dict:
        return await self._get(f"/users/{self.user_id}/events", {
            "eventType": event_type,
            "from": int(start.timestamp() * 1000),
            "to": int(end.timestamp() * 1000),
            "limit": 1000,
            "timeZone": tz,
        })
