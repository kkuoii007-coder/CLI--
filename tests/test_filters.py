"""Тесты фильтрации объявлений."""

import pytest

from script import CianService, Listing, SearchFilters


@pytest.fixture
def service() -> CianService:
    return CianService(cache_ttl=0)


def sample_listings() -> list[Listing]:
    return [
        Listing(price=50000, rooms=1, district="Беговой", metro=["Белорусская"], floor=3),
        Listing(price=120000, rooms=2, district="Беговой", metro=["Белорусская"], floor=5),
        Listing(price=130000, rooms=2, district="Арбат", metro=["Арбатская"], floor=1),
        Listing(price=90000, rooms=1, district="Беговой", metro=["Белорусская"], floor=2),
    ]


def test_filter_by_district(service: CianService) -> None:
    listings = sample_listings()
    filters = SearchFilters(district="Беговой")
    result = service.apply_post_filters(listings, filters)
    assert len(result) == 3
    assert all(li.district == "Беговой" for li in result)


def test_filter_by_metro(service: CianService) -> None:
    listings = sample_listings()
    filters = SearchFilters(metro_stations=["Арбатская"])
    result = service.apply_post_filters(listings, filters)
    assert len(result) == 1
    assert all("Арбатская" in li.metro for li in result)


def test_filter_floor_min(service: CianService) -> None:
    listings = sample_listings()
    filters = SearchFilters(floor_min=3)
    result = service.apply_post_filters(listings, filters)
    assert all(li.floor is None or li.floor >= 3 for li in result)
    assert all(li.floor is not None for li in result)
