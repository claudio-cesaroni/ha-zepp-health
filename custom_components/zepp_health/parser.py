"""Trasforma le risposte grezze del cloud Zepp in valori per i sensori.

Modulo puro (nessuna dipendenza da Home Assistant) per poterlo testare.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, tzinfo
from typing import Any

# Modi delle fasi di sonno in slp["stage"]
SLEEP_LIGHT, SLEEP_DEEP, SLEEP_AWAKE, SLEEP_REM = 4, 5, 7, 8


def _b64json(s: str | None) -> dict:
    if not s:
        return {}
    try:
        return json.loads(base64.b64decode(s))
    except (ValueError, TypeError):
        return {}


def _items(resp: Any) -> list[dict]:
    if isinstance(resp, dict) and isinstance(resp.get("items"), list):
        return resp["items"]
    return []


def _ts(v, tz) -> datetime | None:
    """Timestamp in secondi o millisecondi -> datetime aware."""
    try:
        v = int(v)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return None
    if v > 10**11:
        v //= 1000
    return datetime.fromtimestamp(v, tz)


def _maybe_json(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return None
    return v


def parse_band_data(resp: dict, tz: tzinfo) -> dict:
    """Riepilogo del giorno più recente + ultimo battito misurato."""
    out: dict[str, Any] = {}
    days = sorted((resp or {}).get("data") or [], key=lambda d: d.get("date_time", ""))
    if not days:
        return out

    # --- passi: giorno più recente
    today = days[-1]
    summ = _b64json(today.get("summary"))
    stp = summ.get("stp") or {}
    out["date"] = today.get("date_time")
    out["steps"] = stp.get("ttl")
    out["distance"] = stp.get("dis")
    out["calories"] = stp.get("cal")
    goal = summ.get("goal")
    out["steps_goal"] = goal if isinstance(goal, (int, float)) else None
    out["last_sync"] = _ts(summ.get("sync"), tz)

    # --- sonno: giorno più recente che ne contiene uno
    for day in reversed(days):
        slp = _b64json(day.get("summary")).get("slp") or {}
        if slp.get("st") and slp.get("ed") and (slp.get("dp") or slp.get("lt")):
            stages = slp.get("stage") or []
            def mins(mode):
                return sum(max(0, s.get("stop", 0) - s.get("start", 0) + 1)
                           for s in stages if s.get("mode") == mode) or None
            out["sleep_start"] = _ts(slp["st"], tz)
            out["sleep_end"] = _ts(slp["ed"], tz)
            out["sleep_deep"] = slp.get("dp")
            out["sleep_light"] = slp.get("lt")
            out["sleep_rem"] = mins(SLEEP_REM)
            out["sleep_awake"] = slp.get("wk") if slp.get("wk") is not None else mins(SLEEP_AWAKE)
            if stages:
                light, deep, rem = mins(SLEEP_LIGHT), mins(SLEEP_DEEP), out["sleep_rem"]
                out["sleep_light"] = light or slp.get("lt")
                out["sleep_deep"] = deep or slp.get("dp")
                out["sleep_total"] = (light or 0) + (deep or 0) + (rem or 0) or None
            else:
                out["sleep_total"] = (slp.get("dp") or 0) + (slp.get("lt") or 0)
            out["sleep_score"] = slp.get("ss")
            if slp.get("rhr"):
                out["resting_hr"] = slp.get("rhr")
            break

    # --- battito: ultimo valore valido del blob minuto-per-minuto
    for day in reversed(days):
        blob = day.get("data_hr")
        if not blob:
            continue
        try:
            raw = base64.b64decode(blob)
        except ValueError:
            continue
        # 1440 byte = 1 byte/minuto; 2880 byte = 2 byte big-endian/minuto
        if len(raw) >= 2880:
            values = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw) - 1, 2)]
        else:
            values = list(raw)
        midnight = datetime.strptime(day["date_time"], "%Y-%m-%d").replace(tzinfo=tz)
        for i in range(len(values) - 1, -1, -1):
            if 30 <= values[i] < 220:
                out["heart_rate"] = values[i]
                out["heart_rate_time"] = midnight + timedelta(minutes=i)
                break
        if "heart_rate" in out:
            break
    return out


def parse_stress(resp: dict, tz: tzinfo) -> dict:
    items = sorted(_items(resp), key=lambda x: x.get("timestamp", 0))
    if not items:
        return {}
    it = items[-1]
    out = {
        "stress_avg": it.get("avgStress"),
        "stress_min": it.get("minStress"),
        "stress_max": it.get("maxStress"),
        "stress_relax_pct": it.get("relaxProportion"),
        "stress_normal_pct": it.get("normalProportion"),
        "stress_medium_pct": it.get("mediumProportion"),
        "stress_high_pct": it.get("highProportion"),
    }
    pts = _maybe_json(it.get("data")) or []
    pts = [p for p in pts if isinstance(p, dict) and p.get("value") is not None]
    if pts:
        last = max(pts, key=lambda p: p.get("time", 0))
        out["stress"] = last["value"]
        out["stress_time"] = _ts(last.get("time"), tz)
    return out


def parse_spo2(resp: dict, tz: tzinfo) -> dict:
    out: dict[str, Any] = {}
    items = sorted(_items(resp), key=lambda x: x.get("timestamp", 0))
    for it in reversed(items):
        sub = it.get("subType")
        extra = _maybe_json(it.get("extra")) or {}
        if "spo2" not in out and sub == "click" and isinstance(extra, dict) and extra.get("spo2"):
            out["spo2"] = extra["spo2"]
            out["spo2_time"] = _ts(it.get("timestamp"), tz)
        if "spo2_odi" not in out and sub == "odi":
            out["spo2_odi"] = it.get("odi")
            out["spo2_sleep_score"] = it.get("score")
    # fallback: ultima misura automatica, se il formato la espone
    if "spo2" not in out:
        for it in reversed(items):
            extra = _maybe_json(it.get("extra")) or {}
            v = it.get("spo2") or (extra.get("spo2") if isinstance(extra, dict) else None)
            if isinstance(v, (int, float)) and 70 <= v <= 100:
                out["spo2"] = v
                out["spo2_time"] = _ts(it.get("timestamp"), tz)
                break
    return out


def parse_pai(resp: dict, tz: tzinfo) -> dict:
    items = sorted(_items(resp), key=lambda x: x.get("timestamp", 0))
    if not items:
        return {}
    it = items[-1]
    out = {
        "pai_total": it.get("totalPai"),
        "pai_daily": it.get("dailyPai"),
        "max_hr": it.get("maxHr"),
    }
    if it.get("restHr"):
        out["resting_hr"] = it["restHr"]
    return out
