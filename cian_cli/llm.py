"""LLMService — цепочки langchain (extract_filters, recommend)."""

from __future__ import annotations

import json
import os

from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from cian_cli.config import logger
from cian_cli.errors import LLMError
from cian_cli.models import (
    FilterUpdate,
    LLMRecommendation,
    RankedListing,
    SearchFilters,
)
from cian_cli.prompts import EXTRACT_FILTERS_SYSTEM, RECOMMEND_SYSTEM


class LLMService:
    """Сервис работы с LLM."""

    def __init__(self, api_key: str, base_url: str, model: str, temperature: float = 0.1) -> None:
        # Python 3.14 на Windows не всегда находит корневые сертификаты.
        # Явно используем certifi, чтобы избежать SSL: CERTIFICATE_VERIFY_FAILED.
        import certifi
        import httpx
        http_client = httpx.Client(verify=certifi.where())
        self.llm = ChatOpenAI(
            api_key=api_key,
            base_url=base_url,
            model=model,
            temperature=temperature,
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "30")),
            max_retries=int(os.getenv("LLM_MAX_RETRIES", "2")),
            http_client=http_client,
        )

    def extract_filters_chain(self, user_message: str, current_filters: SearchFilters | None = None) -> FilterUpdate:
        """Извлечь обновление фильтров из текста пользователя."""
        parser = PydanticOutputParser(pydantic_object=FilterUpdate)
        prompt = ChatPromptTemplate.from_messages([
            ("system", EXTRACT_FILTERS_SYSTEM),
            ("human", "{user_message}"),
        ])
        chain = prompt | self.llm | parser
        try:
            return chain.invoke({
                "user_message": user_message,
                "current_filters": current_filters.model_dump_safe() if current_filters else {},
                "format_instructions": parser.get_format_instructions(),
            })
        except Exception as exc:  # noqa: BLE001
            logger.exception("LLM filter extraction failed: %s", exc)
            raise LLMError("Не удалось обработать запрос моделью") from exc

    def recommend_listings_chain(self, filters: SearchFilters, ranked: list[RankedListing]) -> LLMRecommendation:
        """LLM анализирует топ-N объявлений и выдаёт человекочитаемую рекомендацию."""
        if not ranked:
            return LLMRecommendation(
                intro="По вашему запросу не найдено подходящих объявлений.",
                recommendations=[],
                closing="Попробуйте изменить фильтры: увеличить бюджет, район или убрать часть ограничений.",
            )

        listings_text = "\n\n".join(
            self._format_listing_for_llm(rl, i)
            for i, rl in enumerate(ranked)
        )
        parser = PydanticOutputParser(pydantic_object=LLMRecommendation)
        prompt = ChatPromptTemplate.from_messages([
            ("system", RECOMMEND_SYSTEM),
            ("human", "Дай рекомендацию по этим объявлениям."),
        ])
        chain = prompt | self.llm | parser
        try:
            return chain.invoke({
                "filters": json.dumps(filters.model_dump_safe(), ensure_ascii=False),
                "listings_text": listings_text,
                "format_instructions": parser.get_format_instructions(),
            })
        except Exception as exc:  # noqa: BLE001
            logger.exception("LLM recommendation failed: %s", exc)
            raise LLMError("Не удалось сформировать рекомендацию моделью") from exc

    @staticmethod
    def _format_listing_for_llm(rl: RankedListing, i: int) -> str:
        """Форматировать объявление для промта LLM с ценой за м²."""
        li = rl.listing
        price = li.price
        area = li.area_m2
        price_per_m2 = None
        if price and area and area > 0:
            price_per_m2 = round(price / area)
        parts = [
            f"#{i + 1}: {li.title or 'объект'}",
            f"  Цена: {price or 'не указана'}{' ' + li.price_period if li.price_period and price else ''}",
        ]
        if price_per_m2:
            parts.append(f"  Цена за м²: {price_per_m2:,}".replace(",", " ") + " ₽/м²")
        parts.extend([
            f"  Адрес: {li.address or 'не указан'}",
            f"  Метро: {', '.join(li.metro) or 'не указано'}"
            + (f" ({li.walk_minutes_to_metro} мин пешком)" if li.walk_minutes_to_metro else ""),
            f"  Комнат: {li.rooms or 'не указано'}, площадь: {area or 'не указана'} м²",
            f"  Этаж: {li.floor or 'не указан'}" + (f"/{li.total_floors}" if li.total_floors else ""),
        ])
        if li.commission:
            parts.append(f"  Комиссия: {li.commission}%")
        if li.deposit:
            parts.append(f"  Залог: {li.deposit}")
        if li.description:
            desc = li.description[:200].replace("\n", " ")
            parts.append(f"  Описание: {desc}...")
        if rl.reasons:
            parts.append(f"  Ранжирование: {'; '.join(rl.reasons)}")
        parts.append(f"  Ссылка: {li.url or 'не указана'}")
        return "\n".join(parts)
