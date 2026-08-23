"""CianHttpParser — прямой парсер HTML Циан (cloudscraper + BeautifulSoup).

cianparser зависал — не парсил новую вёрстку. Здесь делаем запрос
cat.php с cloudscraper (обход Cloudflare) и парсим
article[data-name="CardComponent"] напрямую.
"""

from __future__ import annotations

import re
import time
from typing import Any

import cloudscraper
import requests
from bs4 import BeautifulSoup

from cian_cli.errors import CianCaptchaError, CianSearchError


class CianHttpParser:
    """Прямой парсер HTML Циан через cloudscraper + BeautifulSoup."""

    def __init__(self) -> None:
        # browser: имитируем реальный браузер, чтобы обойти Cloudflare.
        self.session = cloudscraper.create_scraper(
            browser={"browser": "chrome", "platform": "windows", "desktop": True},
        )

    def fetch_page(self, url: str, timeout: float) -> str:
        """Получить HTML страницы с таймаутом. Детектит CAPTCHA с ретраем."""
        last_exc: Exception | None = None
        for attempt in range(3):
            if attempt > 0:
                # Перед ретраем пауза — Cloudflare иногда отпускает через секунды.
                time.sleep(5 * attempt)
            try:
                r = self.session.get(url, timeout=timeout)
            except requests.exceptions.RequestException as exc:
                last_exc = exc
                continue
            if r.status_code != 200:
                last_exc = CianSearchError(f"Циан вернул HTTP {r.status_code}")
                continue
            html = r.text
            # Циан может вернуть 200, но с страницей CAPTCHA вместо объявлений.
            low = html.lower()
            if "captcha" in low and "CardComponent" not in html:
                last_exc = CianCaptchaError("Циан показал CAPTCHA вместо объявлений")
                continue
            return html
        # Все попытки провалились — поднимаем последнюю ошибку.
        raise last_exc or CianSearchError("Не удалось получить страницу Циан")

    def parse_html(self, html: str, city: str, deal_type: str = "rent") -> list[dict[str, Any]]:
        """Распарсить HTML в список сырых dict-объявлений."""
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.find_all("article", attrs={"data-name": "CardComponent"})
        results: list[dict[str, Any]] = []

        for card in cards:
            raw = self._parse_card(card, city, deal_type)
            if raw:
                results.append(raw)

        return results

    def _parse_card(self, card: Any, city: str, deal_type: str = "rent") -> dict[str, Any] | None:
        """Извлечь данные из одной карточки."""
        # URL и listing_id.
        link = card.find("a", href=True)
        if not link:
            return None
        href = link["href"]
        # Нормализуем URL — убираем query-параметры Циан.
        clean_url = href.split("?")[0]
        listing_id = clean_url.rstrip("/").split("/")[-1] if clean_url else None

        # Заголовок: "1-комн. квартира, 30 м², 4/53 этаж".
        title_el = card.find(attrs={"data-name": "TitleComponent"})
        title_text = title_el.get_text(strip=True) if title_el else ""

        rooms_count, total_meters, floor, floors_count = self._parse_title(title_text)

        # Цена: первый ContentRow с ₽.
        price_str = ""
        for cr in card.find_all(attrs={"data-name": "ContentRow"}):
            text = cr.get_text(strip=True)
            if "\u20bd" in text or "руб" in text.lower():
                price_str = text
                break

        price = self._parse_price(price_str)

        # Адрес: GeoLabel элементы.
        geo_labels = card.find_all(attrs={"data-name": "GeoLabel"})
        address_parts = [gl.get_text(strip=True) for gl in geo_labels]
        underground = None
        district = None
        street = None
        house_number = None

        for part in address_parts:
            low = part.lower()
            if low.startswith("м. "):
                underground = part
            elif low.startswith("р-н ") or "р-н" in low:
                district = part
            elif low.startswith("ул. ") or "улица" in low:
                street = part
            elif part and part[0].isdigit() and len(part) < 10:
                house_number = part

        # Metro: SpecialGeo → "6 минут пешком".
        walk_minutes = None
        special_geo = card.find(attrs={"data-name": "SpecialGeo"})
        if special_geo:
            sg_text = special_geo.get_text(strip=True)
            m = re.search(r"(\d+)\s*мин", sg_text)
            if m:
                walk_minutes = int(m.group(1))

        # Описание.
        desc_el = card.find(attrs={"data-name": "Description"})
        description = desc_el.get_text(strip=True) if desc_el else None

        # Комиссия / залог: ищем в дополнительных ContentRow.
        commission = None
        deposit = None
        for cr in card.find_all(attrs={"data-name": "ContentRow"}):
            text = cr.get_text(strip=True).lower()
            if "комисс" in text and "без" not in text:
                m = re.search(r"(\d+)\s*%", text)
                if m:
                    commission = int(m.group(1))
            if "залог" in text:
                m = re.search(r"залог\s*([\d\s]+)", text.lower())
                if m:
                    deposit = m.group(1).strip()

        normalized_deal = "rent_long" if deal_type == "rent" else "sale"
        return {
            "url": clean_url,
            "listing_id": listing_id,
            "title": title_text,
            "rooms_count": rooms_count,
            "total_meters": total_meters,
            "floor": floor,
            "floors_count": floors_count,
            "price": price,
            "underground": underground,
            "district": district,
            "street": street,
            "house_number": house_number,
            "walk_minutes": walk_minutes,
            "description": description,
            "commission": commission,
            "deposit": deposit,
            "location": city,
            "deal_type": normalized_deal,
        }

    @staticmethod
    def _parse_title(text: str) -> tuple[int | None, float | None, int | None, int | None]:
        """Парсит '1-комн. квартира, 30 м², 4/53 этаж' → (rooms, area, floor, total)."""
        rooms = None
        m = re.search(r"(\d+)[- ]?\s*комн", text)
        if m:
            rooms = int(m.group(1))

        area = None
        m = re.search(r"([\d.,]+)\s*м²", text)
        if m:
            area = float(m.group(1).replace(",", "."))

        floor = None
        total_floors = None
        m = re.search(r"(\d+)\s*/\s*(\d+)\s*этаж", text)
        if m:
            floor = int(m.group(1))
            total_floors = int(m.group(2))

        return rooms, area, floor, total_floors

    @staticmethod
    def _parse_price(text: str) -> int | None:
        """Парсит цену: '89 000 ₽/мес.' → 89000, '19 801 504 ₽-13%22 760 349 ₽' → 19801504."""
        if not text:
            return None
        # Убираем суффиксы /мес., /дн. и т.п., и всё что после них.
        # При скидке формат: "19 801 504 ₽-13%22 760 349 ₽" — берём первое число.
        m = re.search(r"([\d\s\u00a0]+)\s*₽", text)
        if m:
            digits = m.group(1).replace(" ", "").replace("\xa0", "")
            return int(digits) if digits.isdigit() else None
        return None
