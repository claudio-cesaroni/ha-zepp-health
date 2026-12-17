#!/usr/bin/env python3
"""
Client (non ufficiale) per il cloud Zepp/Huami: login con email+password
e download dei dati health (passi, sonno, eventi come stress/SpO2/PAI).

Funziona su PC e su Android (Termux / Pydroid 3). Dipendenza: requests.

ATTENZIONE: API non documentata, può cambiare senza preavviso.
Uso personale, solo sul proprio account.
"""
import base64
import json
import os
import time
import urllib.parse
from datetime import date, datetime, timedelta

import requests

TOKEN_URL = "https://api-user.huami.com/registrations/{email}/tokens"
LOGIN_URL = "https://account.huami.com/v2/client/login"
DEFAULT_API = "https://api-mifit.huami.com"
REDIRECT_URI = "https://s3-us-west-2.amazonws.com/hm-registration/successsignin.html"

CACHE_FILE = os.path.expanduser("~/.zepp_token.json")


class ZeppError(Exception):
    pass


class ZeppClient:
    def __init__(self, app_token=None, user_id=None, api_base=DEFAULT_API):
        self.app_token = app_token
        self.user_id = user_id
        self.api_base = api_base.rstrip("/")
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "Zepp/9.0.0 (Android)"

    # ------------------------------------------------------------------ auth
    def login(self, email, password):
        # 1) email+password -> access code (nel redirect "Location")
        r = self.s.post(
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
            timeout=30,
        )
        loc = r.headers.get("Location", "")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        if "access" not in q:
            raise ZeppError(f"Login fallito (step 1): {q.get('error', [r.status_code])[0]}"
                            " - controlla email/password")
        access = q["access"][0]
        country = q.get("country_code", ["IT"])[0]

        # 2) access code -> app_token + user_id
        r = self.s.post(
            LOGIN_URL,
            data={
                "app_name": "com.huami.midong",
                "app_version": "6.12.0",
                "code": access,
                "country_code": country,
                "device_id": "02:00:00:00:00:00",
                "device_id_type": "mac",
                "device_model": "android_phone",
                "grant_type": "access_token",
                "third_name": "huami",
                "allow_registration": "false",
                "source": "com.huami.watch.hmwatchmanager",
                "lang": "it",
                "dn": "account.huami.com,api-user.huami.com,api-mifit.huami.com",
            },
            timeout=30,
        )
        j = r.json()
        info = j.get("token_info")
        if not info:
            raise ZeppError(f"Login fallito (step 2): {j}")
        self.app_token = info["app_token"]
        self.user_id = info["user_id"]
        # alcuni account (es. EU) hanno un host API regionale
        for d in j.get("domains", []) or []:
            if d.get("host", "").startswith("api-mifit"):
                self.api_base = "https://" + d["host"]
                break
        return self

    def save(self, path=CACHE_FILE):
        with open(path, "w") as f:
            json.dump({"app_token": self.app_token, "user_id": self.user_id,
                       "api_base": self.api_base, "saved": time.time()}, f)
        os.chmod(path, 0o600)

    @classmethod
    def load(cls, path=CACHE_FILE):
        with open(path) as f:
            d = json.load(f)
        return cls(d["app_token"], d["user_id"], d.get("api_base", DEFAULT_API))

    # ------------------------------------------------------------------ data
    def _get(self, path, params):
        r = self.s.get(self.api_base + path, params=params,
                       headers={"apptoken": self.app_token}, timeout=60)
        if r.status_code == 401:
            raise ZeppError("Token scaduto: rifai il login")
        r.raise_for_status()
        return r.json()

    def daily_summary(self, start: date, end: date):
        """Riepilogo giornaliero: passi, distanza, calorie, sonno (deep/light/REM)."""
        j = self._get("/v1/data/band_data.json", {
            "query_type": "summary",
            "device_type": "android_phone",
            "userid": self.user_id,
            "from_date": start.isoformat(),
            "to_date": end.isoformat(),
        })
        out = []
        for day in j.get("data", []):
            summ = json.loads(base64.b64decode(day["summary"])) if day.get("summary") else {}
            out.append({"date": day.get("date_time"), "raw": summ})
        return out

    def events(self, event_type, start: datetime, end: datetime, limit=1000):
        """Eventi generici: es. 'all_day_stress', 'blood_oxygen', 'PaiHealthInfo'."""
        return self._get(f"/users/{self.user_id}/events", {
            "eventType": event_type,
            "from": int(start.timestamp() * 1000),
            "to": int(end.timestamp() * 1000),
            "limit": limit,
            "timeZone": "Europe/Rome",
        })

    def workouts(self):
        return self._get("/v1/sport/run/history.json", {"source": "run.mifit.huami.com"})


def flatten_summary(day):
    """Estrae i campi principali dal riepilogo giornaliero."""
    s = day["raw"]
    stp, slp = s.get("stp", {}), s.get("slp", {})
    rem = sum((st.get("stop", 0) - st.get("start", 0) + 1)
              for st in slp.get("stage", []) if st.get("mode") == 8)
    return {
        "date": day["date"],
        "steps": stp.get("ttl"),
        "distance_m": stp.get("dis"),
        "calories": stp.get("cal"),
        "sleep_start": datetime.fromtimestamp(slp["st"]).isoformat() if slp.get("st") else None,
        "sleep_end": datetime.fromtimestamp(slp["ed"]).isoformat() if slp.get("ed") else None,
        "deep_min": slp.get("dp"),
        "light_min": slp.get("lt"),
        "rem_min": rem or None,
        "awake_min": slp.get("wk"),
        "resting_hr": slp.get("rhr"),
    }
