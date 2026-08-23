"""CLI-поиск недвижимости на Циан с LLM-фильтрами и рекомендацией.

Тонкая обёртка над пакетом cian_cli: реэкспортирует публичные имена
(чтобы тесты `from script import ...` продолжали работать) и запускает CLI.

Вся логика разнесена по модулям пакета cian_cli:
  - config.py    — env, логгер, константы (STATE_FILE, HARD_TOP_N, таймаут);
  - errors.py    — CianSearchError, CianTimeoutError, CianCaptchaError, LLMError;
  - models.py     — SearchFilters, FilterUpdate, Listing, RankedListing, LLMRecommendation(Item);
  - metro.py      — маппинги город→система метро / регион Циан, _resolve_metro;
  - parser.py     — CianHttpParser (cloudscraper + BeautifulSoup);
  - service.py     — CianCache + CianService (search, normalize, apply_post_filters, rank);
  - prompts.py     — тексты промптов (EXTRACT_FILTERS_SYSTEM, RECOMMEND_SYSTEM);
  - llm.py         — LLMService (цепочки langchain);
  - state.py       — StateStore + merge_filters;
  - ui.py          — UI (Rich);
  - app.py         — App + main() (оркестрация, таймаут, interactive/run_once).
"""

from __future__ import annotations

# Реэкспорт публичных имён для обратной совместимости с тестами и импортами.
from cian_cli.app import App, main
from cian_cli.errors import CianCaptchaError, CianSearchError, CianTimeoutError, LLMError
from cian_cli.models import (
    FilterUpdate,
    Listing,
    LLMRecommendation,
    LLMRecommendationItem,
    RankedListing,
    SearchFilters,
)
from cian_cli.parser import CianHttpParser
from cian_cli.service import CianCache, CianService
from cian_cli.state import StateStore, merge_filters
from cian_cli.ui import UI

__all__ = [
    "App",
    "CianCache",
    "CianCaptchaError",
    "CianHttpParser",
    "CianSearchError",
    "CianService",
    "CianTimeoutError",
    "FilterUpdate",
    "LLMError",
    "LLMRecommendation",
    "LLMRecommendationItem",
    "Listing",
    "RankedListing",
    "SearchFilters",
    "StateStore",
    "UI",
    "main",
    "merge_filters",
]


if __name__ == "__main__":
    main()
