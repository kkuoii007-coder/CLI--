"""Pydantic-модели данных: фильтры, объявления, рекомендации."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchFilters(BaseModel):
    """Модель поисковых фильтров."""

    deal_type: str | None = Field(default=None)
    property_type: str | None = Field(default="flat")
    city: str | None = Field(default=None)
    district: str | None = Field(default=None)
    administrative_district: str | None = Field(default=None)
    metro_stations: list[str] = Field(default_factory=list)
    max_walk_minutes_to_metro: int | None = Field(default=None)
    rooms: list[int] | None = Field(default=None)
    min_price: int | None = Field(default=None)
    max_price: int | None = Field(default=None)
    currency: str = Field(default="RUB")
    min_area_m2: float | None = Field(default=None)
    max_area_m2: float | None = Field(default=None)
    floor_min: int | None = Field(default=None)
    floor_max: int | None = Field(default=None)
    pets_allowed: bool | None = Field(default=None)
    children_allowed: bool | None = Field(default=None)
    furnished: bool | None = Field(default=None)
    sort_by: str | None = Field(default=None)
    limit: int = Field(default=5, ge=1, le=10)
    user_comment: str | None = Field(default=None)

    def model_dump_safe(self) -> dict[str, Any]:
        return self.model_dump()


class FilterUpdate(BaseModel):
    """Обновление фильтров, извлеченное LLM."""

    deal_type: str | None = Field(default=None)
    property_type: str | None = Field(default=None)
    city: str | None = Field(default=None)
    district: str | None = Field(default=None)
    administrative_district: str | None = Field(default=None)
    metro_stations: list[str] | None = Field(default=None)
    max_walk_minutes_to_metro: int | None = Field(default=None)
    rooms: list[int] | None = Field(default=None)
    min_price: int | None = Field(default=None)
    max_price: int | None = Field(default=None)
    currency: str | None = Field(default=None)
    min_area_m2: float | None = Field(default=None)
    max_area_m2: float | None = Field(default=None)
    floor_min: int | None = Field(default=None)
    floor_max: int | None = Field(default=None)
    pets_allowed: bool | None = Field(default=None)
    children_allowed: bool | None = Field(default=None)
    furnished: bool | None = Field(default=None)
    sort_by: str | None = Field(default=None)
    limit: int | None = Field(default=None)
    user_comment: str | None = Field(default=None)
    reset_requested: bool = Field(default=False)
    add_metro_stations: list[str] = Field(default_factory=list)
    ask_clarification: str | None = Field(default=None)


class Listing(BaseModel):
    """Нормализованное объявление."""

    listing_id: str | None = Field(default=None)
    url: str | None = Field(default=None)
    title: str | None = Field(default=None)
    price: int | None = Field(default=None)
    price_period: str | None = Field(default=None)
    address: str | None = Field(default=None)
    city: str | None = Field(default=None)
    district: str | None = Field(default=None)
    metro: list[str] = Field(default_factory=list)
    walk_minutes_to_metro: int | None = Field(default=None)
    rooms: int | None = Field(default=None)
    area_m2: float | None = Field(default=None)
    floor: int | None = Field(default=None)
    total_floors: int | None = Field(default=None)
    description: str | None = Field(default=None)
    pets_allowed: bool | None = Field(default=None)
    children_allowed: bool | None = Field(default=None)
    commission: str | None = Field(default=None)
    deposit: str | None = Field(default=None)
    raw_data: dict = Field(default_factory=dict)


class RankedListing(BaseModel):
    listing: Listing
    score: float = Field(default=0.0)
    reasons: list[str] = Field(default_factory=list)


class LLMRecommendationItem(BaseModel):
    index: int = Field(description="Номер объявления в исходном списке (1-индексация)")
    comment: str = Field(description="Короткое объяснение: чем привлекательно, выгодно ли по цене за м²")
    verdict: str = Field(description="Одно из: 'выгодно' | 'адекватно' | 'дорого'")


class LLMRecommendation(BaseModel):
    intro: str = Field(description="Короткое вводное предложение")
    recommendations: list[LLMRecommendationItem] = Field(
        description="Ровно 3 лучших рекомендации в порядке убывания привлекательности"
    )
    closing: str = Field(description="Короткое заключительное предложение с советом")
