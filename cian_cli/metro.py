"""Утилиты метро: маппинги город → система метро, регион Циан."""

from __future__ import annotations

# Метро-станции берём из cianparser (это просто dict данных, не парсер).
from cianparser.constants import METRO_STATIONS as _CIAN_METRO_STATIONS

# Обратный маппинг: название города → имя системы метро (для поиска station_id).
METRO_SYSTEM_BY_CITY = {
    "Москва": "Московский",
    "Московская область": "Московский",
    "Санкт-Петербург": "Петербургский",
    "Казань": "Казанский",
    "Самара": "Самарский",
    "Екатеринбург": "Екатеринбургский",
    "Новосибирск": "Новосибирский",
    "Нижний Новгород": "Нижегородский",
}

# Маппинг город → region_id для URL Циан (cat.php?region=...).
_CIAN_CITY_TO_REGION: dict[str, str] = {
    "Москва": "1",
    "Московская область": "1",
    "Санкт-Петербург": "2",
    "Екатеринбург": "4743",
    "Казань": "4777",
    "Новосибирск": "4897",
    "Нижний Новгород": "4885",
    "Самара": "4966",
}


def _city_to_region(city: str | None) -> str:
    """Найти region_id Циан по имени города."""
    if not city:
        return "1"  # Москва по умолчанию.
    return _CIAN_CITY_TO_REGION.get(city, "1")


def _resolve_metro(metro_station: str, city: str | None) -> tuple[str | None, str | None]:
    """Найти систему метро и нормализованное название станции."""
    station_norm = metro_station.strip().lower().replace("ё", "е")

    priority_system: str | None = None
    if city:
        for city_name, system in METRO_SYSTEM_BY_CITY.items():
            if city_name.lower() == city.strip().lower():
                priority_system = system
                break

    found: list[tuple[str, str]] = []
    for system, stations in _CIAN_METRO_STATIONS.items():
        for station, _id in stations:
            if station.strip().lower().replace("ё", "е") == station_norm:
                found.append((system, station))

    if not found:
        return None, None

    if priority_system:
        for system, station in found:
            if system == priority_system:
                return system, station
    return found[0]


def find_metro_id(system: str, station: str) -> str | None:
    """Найти ID станции метро по системе и названию."""
    stations = _CIAN_METRO_STATIONS.get(system, [])
    for name, sid in stations:
        if name.lower().replace("ё", "е") == station.lower().replace("ё", "е"):
            return str(sid)
    return None


__all__ = [
    "METRO_SYSTEM_BY_CITY",
    "_CIAN_CITY_TO_REGION",
    "_city_to_region",
    "_resolve_metro",
    "find_metro_id",
]
