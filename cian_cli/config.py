"""Конфигурация: env, логгер, константы."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
_file_handler = logging.FileHandler("realestate_cli.log", encoding="utf-8")
_file_handler.setFormatter(
    logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s")
)
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    handlers=[_file_handler],
)

logger = logging.getLogger("realestate_cli")

STATE_FILE = Path(".realestate_state.json")

# Жёсткий лимит: сколько объявлений загружать, ранжировать и отдавать в LLM.
HARD_TOP_N = int(os.getenv("MAX_LISTINGS_TO_ANALYZE", "5"))

# Жёсткий таймаут на весь HTTP-запрос к Циан (секунды). Cloudflare/429 могут
# держать соединение минутами — без таймаута скрипт зависает.
SEARCH_TIMEOUT_SECONDS = float(os.getenv("SEARCH_TIMEOUT_SECONDS", "60"))
