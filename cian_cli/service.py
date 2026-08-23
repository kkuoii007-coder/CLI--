"""CianService — поиск, нормализация, пост-фильтры, ранжирование."""

from __future__ import annotations

import contextlib
import json
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import requests

from cian_cli.config import SEARCH_TIMEOUT_SECONDS, logger
from cian_cli.errors import CianSearchError, CianTimeoutError
from cian_cli.metro import _city_to_region, _resolve_metro, find_metro_id
from cian_cli.models import Listing, RankedListing, SearchFilters
from cian_cli.parser import CianHttpParser


class CianCache:
    """Простой in-memory кэш."""

    def __init__(self, ttl_seconds: int) -> None:
        self.ttl = timedelta(seconds=ttl_seconds)
        self._store: dict[str, tuple[list[dict], datetime]] = {}

    def _key(self, **kwargs: Any) -> str:
        return json.dumps(kwargs, sort_keys=True, ensure_ascii=False)

    def get(self, **kwargs: Any) -> list[dict] | None:
        key = self._key(**kwargs)
        entry = self._store.get(key)
        if entry is None:
            return None
        data, ts = entry
        if datetime.utcnow() - ts > self.ttl:
            del self._store[key]
            return None
        return data

    def set(self, data: list[dict], **kwargs: Any) -> None:
        self._store[self._key(**kwargs)] = (data, datetime.utcnow())


class CianService:
    """Сервис поиска через прямой HTTP-парсер Циан."""

    def __init__(self, cache_ttl: int = 300) -> None:
        self.cache = CianCache(cache_ttl)
        self.parser = CianHttpParser()

    def search(self, filters: SearchFilters, on_progress: Any = None) -> list[Listing]:
        """Выполнить поиск и вернуть нормализованные объявления."""
        deal_type = filters.deal_type or "rent"
        if deal_type not in ("rent", "sale"):
            raise ValueError(f"Неподдерживаемый тип сделки: {deal_type}")

        city = filters.city or "Москва"
        region_id = _city_to_region(filters.city)

        # Строим URL cat.php.
        params: dict[str, Any] = {
            "engine_version": "2",
            "p": "1",
            "with_neighbors": "0",
            "region": region_id,
            "deal_type": "rent" if deal_type == "rent" else "sale",
        }
        if deal_type == "rent":
            params["type"] = "4"  # длительная аренда.

        # Комнаты.
        if filters.rooms:
            for r in filters.rooms:
                if 0 < r < 6:
                    params[f"room{r}"] = "1"

        # Цена.
        if filters.min_price is not None:
            params["minprice"] = str(filters.min_price)
        if filters.max_price is not None:
            params["maxprice"] = str(filters.max_price)

        # Сортировка.
        sort_map = {
            "price_asc": "price_object_order",
            "price_desc": "total_price_desc",
            "newest": "creation_date_desc",
        }
        if filters.sort_by and filters.sort_by in sort_map:
            params["sort"] = sort_map[filters.sort_by]

        # Метро.
        if filters.metro_stations:
            station = filters.metro_stations[0]
            metro_system, station_name = _resolve_metro(station, filters.city)
            if metro_system and station_name:
                metro_id = find_metro_id(metro_system, station_name)
                if metro_id:
                    params["metro[0]"] = metro_id
                    if filters.max_walk_minutes_to_metro:
                        params["only_foot"] = "2"
                        params["foot_min"] = str(filters.max_walk_minutes_to_metro)
                    logger.info(
                        "Metro filter: station=%s system=%s id=%s",
                        station_name, metro_system, metro_id,
                    )
                else:
                    logger.warning("Metro station %r ID not found; post-filter.", station)
            else:
                logger.warning("Metro station %r not found; post-filter.", station)

        url = f"https://www.cian.ru/cat.php?{urlencode(params)}"

        cached = self.cache.get(url=url)
        if cached is not None:
            logger.info("Using cached CianHttpParser results")
            return [self.normalize_listing(item) for item in cached]

        if on_progress:
            with contextlib.suppress(Exception):
                on_progress("Запрос к Циан...")

        logger.info("Fetching Cian: %s", url)

        try:
            html = self.parser.fetch_page(url, timeout=SEARCH_TIMEOUT_SECONDS)
        except requests.exceptions.Timeout as exc:
            logger.warning("Cian fetch timeout: %s", exc)
            raise CianTimeoutError("Превышен таймаут сетевого запроса к Циан") from exc
        except requests.exceptions.ConnectionError as exc:
            logger.warning("Cian connection error: %s", exc)
            raise CianSearchError(f"Сетевая ошибка: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            logger.warning("Cian request error: %s", exc)
            raise CianSearchError(f"Ошибка запроса: {exc}") from exc

        if on_progress:
            with contextlib.suppress(Exception):
                on_progress("Парсинг HTML...")

        raw = self.parser.parse_html(html, city, deal_type)
        logger.info("CianHttpParser returned %d raw listings", len(raw))
        self.cache.set(raw, url=url)
        return [self.normalize_listing(item) for item in raw]

    def normalize_listing(self, raw: dict[str, Any]) -> Listing:
        """Привести сырой результат парсера к Listing.

        Поддерживает оба формата:
        - Новый CianHttpParser: price (число), deal_type.
        - Старый cianparser: price_per_month (rent) / price (sale), deal_type.
        """
        deal_type = raw.get("deal_type")
        if deal_type == "rent_long":
            price = raw.get("price") or raw.get("price_per_month")
        else:
            price = raw.get("price")

        if price is not None and (price == -1 or price == "-1"):
            price = None

        metro_raw = raw.get("underground")
        metro: list[str] = []
        if metro_raw and str(metro_raw).strip() and str(metro_raw) != "-1":
            # "м. Москва-Сити" → "Москва-Сити".
            m_name = str(metro_raw).strip()
            if m_name.lower().startswith("м. "):
                m_name = m_name[3:]
            metro = [m_name]

        address_parts = [
            p for p in [raw.get("district"), raw.get("street"), raw.get("house_number")]
            if p and str(p).strip() and str(p) != "-1"
        ]
        address = ", ".join(address_parts) if address_parts else None

        url = str(raw.get("url", ""))
        listing_id = raw.get("listing_id")
        if not listing_id and url:
            parts = [p for p in url.replace(".html", "").split("/") if p]
            listing_id = parts[-1] if parts else None

        rooms_count = raw.get("rooms_count")
        if rooms_count in (-1, "-1"):
            rooms_count = None

        total_meters = raw.get("total_meters")
        if total_meters in (-1, "-1"):
            total_meters = None

        floor = raw.get("floor")
        if floor in (-1, "-1"):
            floor = None

        floors_count = raw.get("floors_count")
        if floors_count in (-1, "-1"):
            floors_count = None

        title_parts = [
            f"{rooms_count}-комнатная" if rooms_count else None,
            f"{total_meters} м²" if total_meters else None,
        ]
        title = ", ".join(p for p in title_parts if p) or None

        return Listing(
            listing_id=listing_id,
            url=raw.get("url") or None,
            title=title,
            price=price,
            price_period="месяц" if raw.get("deal_type") == "rent_long" else None,
            address=address,
            city=raw.get("location"),
            district=(raw.get("district") if raw.get("district") not in (None, "-1") else None),
            metro=metro,
            walk_minutes_to_metro=raw.get("walk_minutes"),
            rooms=rooms_count,
            area_m2=total_meters,
            floor=floor,
            total_floors=floors_count,
            description=raw.get("description"),
            pets_allowed=None,
            children_allowed=None,
            commission=(str(raw.get("commission")) if raw.get("commission") not in (None, 0, -1) else None),
            deposit=str(raw.get("deposit")) if raw.get("deposit") else None,
            raw_data=raw,
        )

    def apply_post_filters(self, listings: list[Listing], filters: SearchFilters) -> list[Listing]:
        """Применить фильтры, недоступные в URL Циан."""
        result = listings[:]
        if filters.district:
            result = [li for li in result if li.district and filters.district.lower() in li.district.lower()]
        if filters.metro_stations:
            normalized_filter = {s.lower().replace("ё", "е") for s in filters.metro_stations}
            result = [
                li for li in result
                if normalized_filter.intersection({m.lower().replace("ё", "е") for m in li.metro})
            ]
        if filters.pets_allowed is True:
            result = [li for li in result if li.pets_allowed is not False]
        if filters.children_allowed is True:
            result = [li for li in result if li.children_allowed is not False]
        if filters.floor_min is not None:
            result = [li for li in result if li.floor is not None and li.floor >= filters.floor_min]
        if filters.floor_max is not None:
            result = [li for li in result if li.floor is not None and li.floor <= filters.floor_max]
        if filters.max_price is not None:
            result = [li for li in result if li.price is not None and li.price <= filters.max_price]
        if filters.min_price is not None:
            result = [li for li in result if li.price is not None and li.price >= filters.min_price]
        if filters.max_area_m2 is not None:
            result = [li for li in result if li.area_m2 is not None and li.area_m2 <= filters.max_area_m2]
        if filters.min_area_m2 is not None:
            result = [li for li in result if li.area_m2 is not None and li.area_m2 >= filters.min_area_m2]
        return result

    def rank_listings(self, listings: list[Listing], filters: SearchFilters) -> list[RankedListing]:
        """Детерминированное ранжирование."""
        ranked: list[RankedListing] = []
        for li in listings:
            score = 0.0
            reasons: list[str] = []
            if filters.deal_type and li.raw_data.get("deal_type") == (
                "rent_long" if filters.deal_type == "rent" else "sale"
            ):
                score += 1.0
                reasons.append(f"тип сделки {filters.deal_type}")
            if filters.city and li.city and filters.city.lower() in str(li.city).lower():
                score += 1.0
                reasons.append(f"город {filters.city}")
            if filters.district and li.district and filters.district.lower() in str(li.district).lower():
                score += 1.5
                reasons.append(f"район {filters.district}")
            if filters.metro_stations and li.metro and any(
                ms.lower().replace("ё", "е") == m.lower().replace("ё", "е")
                for ms in filters.metro_stations for m in li.metro
            ):
                score += 3.0
                reasons.append(f"метро {', '.join(li.metro)}")
            if filters.rooms and li.rooms is not None and li.rooms in filters.rooms:
                score += 2.0
                reasons.append(f"{li.rooms} комнаты соответствуют запросу")
            if filters.max_price and li.price is not None and li.price <= filters.max_price:
                score += 2.0
                reasons.append(f"цена {self._fmt_price(li.price)} в бюджете {self._fmt_price(filters.max_price)}")
            if filters.min_price and li.price is not None and li.price >= filters.min_price:
                score += 1.0
                reasons.append(f"цена {self._fmt_price(li.price)} выше мин {self._fmt_price(filters.min_price)}")
            if filters.min_area_m2 and li.area_m2 is not None and li.area_m2 >= filters.min_area_m2:
                score += 0.5
                reasons.append(f"площадь {li.area_m2} м² >= {filters.min_area_m2} м²")
            if filters.max_area_m2 and li.area_m2 is not None and li.area_m2 <= filters.max_area_m2:
                score += 0.5
                reasons.append(f"площадь {li.area_m2} м² <= {filters.max_area_m2} м²")
            if filters.floor_min is not None and li.floor is not None and li.floor >= filters.floor_min:
                score += 0.5
                reasons.append(f"этаж {li.floor} >= {filters.floor_min}")
            if filters.floor_max is not None and li.floor is not None and li.floor <= filters.floor_max:
                score += 0.5
                reasons.append(f"этаж {li.floor} <= {filters.floor_max}")
            if (
                filters.max_walk_minutes_to_metro
                and li.walk_minutes_to_metro is not None
                and li.walk_minutes_to_metro <= filters.max_walk_minutes_to_metro
            ):
                score += 1.0
                reasons.append(f"{li.walk_minutes_to_metro} мин до метро")
            if filters.max_price and li.price is None:
                score -= 0.5
                reasons.append("цена не указана")
            ranked.append(RankedListing(listing=li, score=score, reasons=reasons))
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked

    @staticmethod
    def _fmt_price(value: int | float) -> str:
        return f"{int(value):,.0f}".replace(",", " ") + " ₽"
