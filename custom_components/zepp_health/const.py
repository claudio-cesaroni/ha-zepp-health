"""Costanti per Zepp Health."""
DOMAIN = "zepp_health"

CONF_APP_TOKEN = "app_token"
CONF_USER_ID = "user_id"
CONF_API_BASE = "api_base"

DEFAULT_API_BASE = "https://api-mifit.huami.com"
# Il login Zepp ha un rate limit severo: polling ogni 30 minuti
UPDATE_INTERVAL_MIN = 30
