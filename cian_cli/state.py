"""StateStore + merge_filters — сохранение состояния между запусками."""

from __future__ import annotations

import json

from pydantic import ValidationError

from cian_cli.config import STATE_FILE, logger
from cian_cli.models import FilterUpdate, SearchFilters


class StateStore:
    """Сохранение/загрузка фильтров в JSON-файл."""

    @staticmethod
    def load() -> SearchFilters | None:
        if not STATE_FILE.exists():
            return None
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            return SearchFilters.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Failed to load state: %s", exc)
            return None

    @staticmethod
    def save(filters: SearchFilters) -> None:
        STATE_FILE.write_text(
            json.dumps(filters.model_dump_safe(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def clear() -> None:
        if STATE_FILE.exists():
            STATE_FILE.unlink()


def merge_filters(previous: SearchFilters | None, update: FilterUpdate) -> SearchFilters:
    """Объединить предыдущие фильтры с обновлением."""
    if update.reset_requested:
        return SearchFilters()

    base = previous.model_dump_safe() if previous else {}
    update_data = update.model_dump(exclude={"reset_requested", "add_metro_stations", "ask_clarification"})

    for key, value in update_data.items():
        if value is not None:
            base[key] = value

    current_metro = set(base.get("metro_stations", []))
    current_metro.update(update.add_metro_stations)
    base["metro_stations"] = list(current_metro)

    if base.get("limit", 5) > 10:
        base["limit"] = 10
    if base.get("limit", 5) < 1:
        base["limit"] = 1

    return SearchFilters.model_validate(base)
