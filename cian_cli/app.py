"""App — оркестрация: поиск → ранжирование → LLM-рекомендация → UI.

Содержит класс App (композиция CianService + LLMService + UI), таймаут
через daemon-поток, интерактивный режим и single-run.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import queue
import sys
import threading
import time
from typing import Any

from cian_cli.config import HARD_TOP_N, SEARCH_TIMEOUT_SECONDS, logger
from cian_cli.errors import CianCaptchaError, CianSearchError, CianTimeoutError, LLMError
from cian_cli.llm import LLMService
from cian_cli.models import (
    Listing,
    LLMRecommendation,
    LLMRecommendationItem,
    RankedListing,
    SearchFilters,
)
from cian_cli.service import CianService
from cian_cli.state import StateStore, merge_filters
from cian_cli.ui import UI


class App:
    """Основное приложение."""

    def __init__(self) -> None:
        api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("OPENROUTER_BASE_URL") or os.getenv("OPENAI_BASE_URL")
        model = os.getenv("OPENROUTER_MODEL") or os.getenv("OPENAI_MODEL")
        if not api_key:
            print("Не задан OPENROUTER_API_KEY. Создайте .env на основе .env.example.", file=sys.stderr)
            sys.exit(1)
        temperature = float(os.getenv("TEMPERATURE", "0.1"))
        cache_ttl = int(os.getenv("SEARCH_CACHE_TTL_SECONDS", "300"))
        self.llm = LLMService(
            api_key, base_url or "https://openrouter.ai/api/v1",
            model or "openai/gpt-4o-mini", temperature,
        )
        self.cian = CianService(cache_ttl=cache_ttl)
        self.ui = UI()
        self.filters: SearchFilters | None = None
        self.max_listings = HARD_TOP_N

    def ensure_filters(self) -> SearchFilters:
        if self.filters is None:
            self.filters = StateStore.load() or SearchFilters()
        return self.filters

    def reset_filters(self) -> None:
        self.filters = SearchFilters()
        StateStore.clear()

    async def process_message(self, message: str) -> bool:
        """Обработать сообщение. Возвращает True, если продолжить."""
        message = message.strip()
        if not message:
            return True

        command = message.lower()
        if command in ("/exit", "/quit"):
            return False
        if command == "/help":
            self.ui.print_help()
            return True
        if command == "/filters":
            self.ui.print_filters(self.ensure_filters())
            return True
        if command == "/reset":
            self.reset_filters()
            self.ui.console.print("[green]Фильтры сброшены.[/green]")
            return True
        if command == "/repeat":
            await self.run_search()
            return True

        filters = self.ensure_filters()
        try:
            update = self.llm.extract_filters_chain(message, filters)
        except LLMError:
            self.ui.print_error("Не удалось обработать запрос моделью. Попробуйте переформулировать его.")
            return True

        if update.ask_clarification:
            self.ui.console.print(f"[yellow]{update.ask_clarification}[/yellow]")
            return True

        self.filters = merge_filters(filters, update)
        StateStore.save(self.filters)
        await self.run_search()
        return True

    async def run_search(self) -> None:
        """Поиск с жёстким таймаутом и видимым прогрессом."""
        filters = self.ensure_filters()
        if not filters.deal_type:
            self.ui.console.print("[yellow]Уточните: вы хотите купить или арендовать недвижимость?[/yellow]")
            return
        if not filters.city:
            self.ui.console.print("[yellow]Уточните город поиска.[/yellow]")
            return

        start = time.time()
        self.ui.console.print(
            f"[dim]Идёт поиск на Циан (таймаут {SEARCH_TIMEOUT_SECONDS:.0f}с)...[/dim]"
        )

        # Коллбэк прогресса: пишет короткие сообщения в лог/консоль.
        def on_progress(line: str) -> None:
            # Показываем только осмысленные строки, не спам.
            if "offers" in line.lower() or "page" in line.lower():
                self.ui.console.print(f"[dim]  cian: {line}[/dim]")

        # Поиск в синхронном потоке; _search_with_timeout сама прерывается
        # через SEARCH_TIMEOUT_SECONDS (daemon-поток + thread.join).
        loop = asyncio.get_running_loop()
        try:
            listings = await loop.run_in_executor(
                None,
                self._search_with_timeout,
                filters,
                on_progress,
            )
        except CianTimeoutError:
            self.ui.print_error(
                f"Превышен таймаут {SEARCH_TIMEOUT_SECONDS:.0f}с. "
                "Циан не ответил вовремя — возможно, Cloudflare или перегрузка. "
                "Попробуйте уменьшить фильтры или повторить позже."
            )
            return
        except CianCaptchaError:
            self.ui.print_error(
                "Циан показал CAPTCHA. Это защита от парсинга. "
                "Подождите несколько минут и попробуйте снова, либо откройте Циан в браузере."
            )
            return
        except CianSearchError as exc:
            self.ui.print_error(f"Не удалось получить данные с Циан: {exc}")
            return

        filtered = self.cian.apply_post_filters(listings, filters)
        ranked = self.cian.rank_listings(filtered, filters)[: self.max_listings]
        elapsed = time.time() - start
        logger.info(
            "Search completed in %.2fs: total=%d filtered=%d ranked=%d",
            elapsed, len(listings), len(filtered), len(ranked),
        )
        self.ui.console.print(
            f"[dim]Поиск завершён за {elapsed:.1f}с: "
            f"найдено {len(listings)}, после фильтров {len(filtered)}, в топ {len(ranked)}.[/dim]"
        )

        self.ui.console.print("[dim]Анализирую объявления через LLM...[/dim]")
        try:
            recommendation = self.llm.recommend_listings_chain(filters, ranked)
        except LLMError:
            recommendation = self._fallback_recommendation(ranked)

        self.ui.print_results(filters, ranked, recommendation)

    def _search_with_timeout(self, filters: SearchFilters, on_progress: Any = None) -> list[Listing]:
        """Синхронный поиск с жёстким таймаутом через daemon-поток.

        Поиск идёт через CianHttpParser (cloudscraper + BeautifulSoup).
        Если HTTP-запрос зависает, daemon-поток остаётся жить, но мы
        возвращаем результат/ошибку через thread.join(timeout).
        Сохраняем и восстанавливаем sys.stdout для надёжности.
        """
        original_stdout = sys.stdout

        result_queue: queue.Queue = queue.Queue()
        errors: list[BaseException] = []

        def worker() -> None:
            try:
                result_queue.put(("ok", self.cian.search(filters, on_progress)))
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
                result_queue.put(("error", exc))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        thread.join(timeout=SEARCH_TIMEOUT_SECONDS)

        # Гарантированно восстанавливаем stdout (на случай если daemon-поток жив).
        sys.stdout = original_stdout

        if thread.is_alive():
            # Поток всё ещё работает — таймаут. Возвращаемся не дожидаясь.
            logger.warning("Search timed out after %.0fs (thread still alive)", SEARCH_TIMEOUT_SECONDS)
            raise CianTimeoutError(f"Превышен таймаут {SEARCH_TIMEOUT_SECONDS:.0f}с")

        # Поток завершился — забираем результат.
        if errors:
            raise errors[0]
        status, payload = result_queue.get_nowait()
        if status == "error":
            raise payload
        return payload

    @staticmethod
    def _fallback_recommendation(ranked: list[RankedListing]) -> LLMRecommendation:
        """Детерминированный fallback, если LLM недоступна."""
        if not ranked:
            return LLMRecommendation(
                intro="Объявления не найдены.",
                recommendations=[],
                closing="Попробуйте изменить фильтры.",
            )
        recs = [
            LLMRecommendationItem(
                index=i + 1,
                comment=f"Score: {rl.score:.1f}. " + ("; ".join(rl.reasons) if rl.reasons else "нет данных"),
                verdict="адекватно",
            )
            for i, rl in enumerate(ranked[:3])
        ]
        return LLMRecommendation(
            intro=f"Найдено {len(ranked)} объявлений. Вот топ-{min(3, len(ranked))}:",
            recommendations=recs,
            closing="Уточните детали у собственника.",
        )

    async def interactive(self) -> None:
        self.ui.print_banner()
        while True:
            try:
                message = self.ui.console.input("Поиск недвижимости > ")
            except (EOFError, KeyboardInterrupt):
                self.ui.console.print("\n[green]До свидания![/green]")
                break
            keep_going = await self.process_message(message)
            if not keep_going:
                self.ui.console.print("[green]До свидания![/green]")
                break

    async def run_once(self, query: str) -> None:
        await self.process_message(query)


def main() -> None:
    # Windows: консоль по умолчанию cp1251, Rich не может вывести ₽/м².
    # Перенастраиваем stdout/stderr на UTF-8.
    for stream in (sys.stdout, sys.stderr, sys.__stdout__):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    parser = argparse.ArgumentParser(description="CLI поиск недвижимости на Циан")
    parser.add_argument("query", nargs="?", help="Поисковый запрос")
    parser.add_argument("--new", action="store_true", help="Сбросить сохраненное состояние")
    args = parser.parse_args()

    app = App()
    if args.new:
        app.reset_filters()

    if args.query:
        asyncio.run(app.run_once(args.query))
    else:
        asyncio.run(app.interactive())


if __name__ == "__main__":
    main()
