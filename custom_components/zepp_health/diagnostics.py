"""Diagnostica: scarica le risposte grezze del cloud (dati sensibili oscurati)."""
from __future__ import annotations

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD

from .const import CONF_APP_TOKEN, CONF_USER_ID

REDACT = {CONF_EMAIL, CONF_PASSWORD, CONF_APP_TOKEN, CONF_USER_ID, "userid", "sn", "deviceId", "device_id"}


async def async_get_config_entry_diagnostics(hass, entry):
    c = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "parsed": {k: str(v) for k, v in (c.data or {}).items()},
        "raw": async_redact_data(c.raw, REDACT),
    }
