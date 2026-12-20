from __future__ import annotations

import os
from pathlib import Path

from platformdirs import user_cache_dir


def _number(name: str, default: float, cast):
    try:
        return cast(os.getenv(name, str(default)))
    except ValueError:
        return default


CAIXA = "https://servicebus2.caixa.gov.br/portaldeloterias/api"


class Config:
    APP_HOST = os.getenv("APP_HOST", "127.0.0.1")
    APP_PORT = _number("APP_PORT", 5000, int)
    DEBUG = os.getenv("FLASK_ENV", "production").lower() == "development"
    LOG_LEVEL = os.getenv("APP_LOG_LEVEL", "INFO").upper()
    API_BASE_URL = os.getenv("LOTTERY_API_BASE_URL", "").strip().rstrip("/")
    if not API_BASE_URL or API_BASE_URL == "https://api.guidi.dev.br/loteria":
        API_BASE_URL = CAIXA
    API_TIMEOUT = (_number("API_CONNECT_TIMEOUT", 2, float), _number("API_READ_TIMEOUT", 4, float))
    CACHE_TTL = max(0, _number("CACHE_TTL_SECONDS", 3600, int))
    DISCORD_WEBHOOK = os.getenv("LOTTERY_DISCORD_WEBHOOK")
    CACHE_DIR = Path(os.getenv("CACHE_DIR") or user_cache_dir("MegaSurpresinhas2", "DavidMaciel_SmartSolutions"))
    MAX_CONTENT_LENGTH = 16 * 1024
