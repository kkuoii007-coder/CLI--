"""UI — Rich-интерфейс CLI."""

from __future__ import annotations

import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from cian_cli.models import LLMRecommendation, RankedListing, SearchFilters


class UI:
    """Rich-интерфейс CLI.

    Console создаётся с file=sys.__stdout__ — настоящим stdout терминала.
    Раньше при redirect_stdout Rich писал в подменённый sys.stdout и
    возникала петля рекурсии ANSI-кодов. Теперь Rich всегда пишет напрямую.
    """

    def __init__(self) -> None:
        # legacy_windows=False — Rich использует ANSI-escape вместо
        # Win32 console API, который не поддерживает Unicode (м², ₽).
        self.console = Console(file=sys.__stdout__, legacy_windows=False)

    def print_banner(self) -> None:
        self.console.print(Panel(
            "CLI-поиск недвижимости\nВведите запрос или /help",
            title="Циан", border_style="blue",
        ))

    def print_filters(self, filters: SearchFilters) -> None:
        table = Table(title="Активные фильтры")
        table.add_column("Параметр", style="cyan")
        table.add_column("Значение", style="magenta")
        for key, value in filters.model_dump_safe().items():
            display = value if value not in (None, [], "") else "не задано"
            table.add_row(key, str(display))
        self.console.print(table)

    def print_results(
        self,
        filters: SearchFilters,
        ranked: list[RankedListing],
        recommendation: LLMRecommendation,
    ) -> None:
        self.print_filters(filters)
        self.console.print(f"[bold green]Найдено объявлений: {len(ranked)}.[/bold green]")
        if not ranked:
            self.console.print(
                "[yellow]По заданным фильтрам объявления не найдены. "
                "Попробуйте увеличить бюджет, изменить район или убрать часть ограничений.[/yellow]"
            )
            return

        self.console.print()
        self.console.print(Panel(recommendation.intro, title="Рекомендация", border_style="green"))

        for rec in recommendation.recommendations:
            if rec.index < 1 or rec.index > len(ranked):
                continue
            rl = ranked[rec.index - 1]
            li = rl.listing
            price_str = self._fmt_price(li.price) if li.price else "не указана"
            if li.price_period:
                price_str += f"/{li.price_period}"

            # Цвет verdict.
            verdict_colors = {"выгодно": "green", "адекватно": "yellow", "дорого": "red"}
            verdict_color = verdict_colors.get(rec.verdict.lower(), "white")
            verdict_label = f"[{verdict_color}]Вердикт: {rec.verdict}[/{verdict_color}]"

            # Цена за м².
            ppm2_str = ""
            if li.price and li.area_m2 and li.area_m2 > 0:
                ppm2 = round(li.price / li.area_m2)
                ppm2_str = f"\nЦена за м²: {ppm2:,}".replace(",", " ") + " ₽/м²"

            self.console.print()
            self.console.print(Panel(
                f"[bold]#{rec.index}[/bold] {li.title or 'Объект'}\n"
                f"Цена: {price_str}{ppm2_str}\n"
                f"Адрес: {li.address or 'не указан'}\n"
                f"Метро: {', '.join(li.metro) or 'не указано'}"
                + (f" ({li.walk_minutes_to_metro} мин)" if li.walk_minutes_to_metro else "") + "\n"
                f"Комнат: {li.rooms or 'не указано'}\n"
                f"Площадь: {li.area_m2 or 'не указана'} м²\n"
                f"Этаж: {li.floor or 'не указан'}" + (f"/{li.total_floors}" if li.total_floors else "") + "\n"
                f"Ссылка: {li.url or 'не указана'}\n\n"
                f"{verdict_label}\n\n"
                f"[cyan]Комментарий:[/cyan] {rec.comment}",
                border_style="blue",
            ))

        if recommendation.closing:
            self.console.print()
            self.console.print(Panel(recommendation.closing, title="Совет", border_style="green"))

    @staticmethod
    def _fmt_price(value: int | float | None) -> str:
        if value is None:
            return "не указана"
        return f"{int(value):,.0f}".replace(",", " ") + " ₽"

    def print_help(self) -> None:
        self.console.print(Panel(
            "Примеры запросов:\n"
            "- Снять однушку в Москве до 70 тысяч\n"
            "- Двушка у метро Речной вокзал, до 18 млн\n\n"
            "Команды:\n"
            "/help — показать справку\n"
            "/filters — активные фильтры\n"
            "/reset — сбросить фильтры\n"
            "/repeat — повторить поиск\n"
            "/exit или /quit — выход",
            title="Справка", border_style="green",
        ))

    def print_error(self, message: str) -> None:
        self.console.print(f"[bold red]{message}[/bold red]")
