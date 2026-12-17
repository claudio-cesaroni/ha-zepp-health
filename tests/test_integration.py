"""Test end-to-end con il cloud Zepp simulato."""
import base64
import json
from datetime import datetime

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.zepp_health.const import DOMAIN

LOC_OK = ("https://s3-us-west-2.amazonws.com/hm-registration/successsignin.html"
          "?access=ACCESS123&country_code=IT&region=eu")
LOC_BAD = ("https://s3-us-west-2.amazonws.com/hm-registration/successsignin.html"
           "?error=401&state=REDIRECTION")


def b64(o):
    return base64.b64encode(json.dumps(o).encode()).decode()


def band_payload():
    today = dt_util.now().date().isoformat()
    st = int(datetime(2026, 12, 16, 23, 30).timestamp())
    summary = {
        "stp": {"ttl": 8421, "dis": 6012, "cal": 312},
        "slp": {"st": st, "ed": st + 7 * 3600, "dp": 90, "lt": 240, "wk": 15, "rhr": 54,
                "stage": [{"mode": 4, "start": 0, "stop": 199}, {"mode": 5, "start": 200, "stop": 289},
                          {"mode": 8, "start": 290, "stop": 359}, {"mode": 7, "start": 360, "stop": 374}]},
        "goal": 8000, "sync": 1765950000,
    }
    hr = bytes([255] * 600 + [62, 64, 71] + [255] * 837)
    return {"code": 1, "data": [{"date_time": today, "summary": b64(summary),
                                 "data_hr": base64.b64encode(hr).decode()}]}


def mock_cloud(aioclient_mock, bad=False):
    aioclient_mock.post("https://api-user.huami.com/registrations/me%40example.com/tokens",
                        status=303, headers={"Location": LOC_BAD if bad else LOC_OK})
    aioclient_mock.post("https://account.huami.com/v2/client/login", json={
        "token_info": {"app_token": "TOKEN", "user_id": "1234", "login_token": "x"},
        "domains": [{"host": "api-mifit-de2.huami.com"}]})
    base = "https://api-mifit-de2.huami.com"
    aioclient_mock.get(f"{base}/v1/data/band_data.json", json=band_payload())

    async def events(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
        et = url.query["eventType"]
        items = {
            "all_day_stress": [{"timestamp": 1765900000000, "avgStress": 34, "minStress": 12,
                                "maxStress": 78, "relaxProportion": 40, "normalProportion": 35,
                                "mediumProportion": 20, "highProportion": 5,
                                "data": json.dumps([{"time": 1765900000000, "value": 30},
                                                    {"time": 1765903600000, "value": 41}])}],
            "blood_oxygen": [{"timestamp": 1765900000000, "subType": "click",
                              "extra": json.dumps({"spo2": 97})},
                             {"timestamp": 1765800000000, "subType": "odi", "odi": 1.2, "score": 88}],
            "PaiHealthInfo": [{"timestamp": 1765900000000, "totalPai": 87, "dailyPai": 12,
                               "restHr": 55, "maxHr": 171}],
        }[et]
        return AiohttpClientMockResponse(method, url, json={"items": items})

    aioclient_mock.get(f"{base}/users/1234/events", side_effect=events)


async def test_full_flow(hass: HomeAssistant, aioclient_mock):
    mock_cloud(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"email": "me@example.com", "password": "secret"})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r
    await hass.async_block_till_done()

    states = {s.entity_id: s for s in hass.states.async_all("sensor")}
    for eid, s in sorted(states.items()):
        print(eid, "=", s.state, s.attributes.get("unit_of_measurement", ""), dict(s.attributes))

    def st(suffix):
        return next(s.state for e, s in states.items() if e.endswith(suffix))

    assert st("_passi") == "8421"
    assert st("_frequenza_cardiaca") == "71"
    assert st("_frequenza_a_riposo") == "55"
    assert st("_sonno_profondo") == "90"
    assert st("_sonno_rem") == "70"
    assert st("_sonno_totale") == "360"
    assert st("_stress") == "41"
    assert st("_stress_medio") == "34"
    assert st("_spo2") == "97"
    assert st("_pai") == "87"


async def test_bad_password(hass: HomeAssistant, aioclient_mock):
    mock_cloud(aioclient_mock, bad=True)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"email": "me@example.com", "password": "wrong"})
    assert r["type"] is FlowResultType.FORM
    assert r["errors"] == {"base": "invalid_auth"}
