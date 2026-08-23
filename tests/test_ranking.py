"""Тесты ранжирования объявлений."""

from script import CianService, Listing, SearchFilters


def test_ranking_sorts_by_score() -> None:
    service = CianService()
    listings = [
        Listing(price=120000, rooms=2, metro=["Белорусская"], district="Беговой"),
        Listing(price=90000, rooms=1, metro=["Арбатская"], district="Арбат"),
        Listing(price=115000, rooms=2, metro=["Белорусская"], district="Беговой"),
    ]
    filters = SearchFilters(
        deal_type="rent",
        city="Москва",
        district="Беговой",
        metro_stations=["Белорусская"],
        rooms=[2],
        max_price=120000,
    )
    ranked = service.rank_listings(listings, filters)
    assert ranked[0].score >= ranked[1].score >= ranked[2].score
    assert all(r.reasons for r in ranked[:2])


def test_ranking_reasons_match() -> None:
    service = CianService()
    listing = Listing(price=100000, rooms=2, metro=["Белорусская"], district="Беговой")
    filters = SearchFilters(
        deal_type="rent",
        city="Москва",
        district="Беговой",
        metro_stations=["Белорусская"],
        rooms=[2],
        max_price=120000,
    )
    ranked = service.rank_listings([listing], filters)
    assert len(ranked) == 1
    assert ranked[0].score > 0
    assert any("комнаты" in reason for reason in ranked[0].reasons)
