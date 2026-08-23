"""Тесты нормализации результатов cianparser."""

from script import CianService


def test_normalize_sale_listing() -> None:
    raw = {
        "url": "https://www.cian.ru/sale/flat/123456/",
        "location": "Москва",
        "deal_type": "sale",
        "rooms_count": 2,
        "total_meters": 54.0,
        "price": 18000000,
        "district": "Беговой",
        "street": "Ленинградский проспект",
        "house_number": "вл8",
        "underground": "Белорусская",
        "floor": 10,
        "floors_count": 20,
        "commissions": 0,
    }
    service = CianService()
    listing = service.normalize_listing(raw)
    assert listing.listing_id == "123456"
    assert listing.city == "Москва"
    assert listing.price == 18000000
    assert listing.price_period is None
    assert listing.rooms == 2
    assert listing.area_m2 == 54.0
    assert listing.metro == ["Белорусская"]
    assert listing.district == "Беговой"
    assert listing.floor == 10
    assert listing.total_floors == 20


def test_normalize_rent_listing() -> None:
    raw = {
        "url": "https://www.cian.ru/rent/flat/654321/",
        "location": "Москва",
        "deal_type": "rent_long",
        "rooms_count": 1,
        "total_meters": 35.0,
        "price_per_month": 70000,
        "district": "Арбат",
        "street": None,
        "house_number": None,
        "underground": "Арбатская",
        "floor": 2,
        "floors_count": 5,
    }
    service = CianService()
    listing = service.normalize_listing(raw)
    assert listing.price == 70000
    assert listing.price_period == "месяц"
    assert listing.rooms == 1
    assert listing.metro == ["Арбатская"]
    assert listing.address == "Арбат"


def test_normalize_missing_fields() -> None:
    raw = {"url": "https://www.cian.ru/sale/flat/1/", "location": "Москва"}
    service = CianService()
    listing = service.normalize_listing(raw)
    assert listing.price is None
    assert listing.rooms is None
    assert listing.metro == []
    assert listing.area_m2 is None
    assert listing.district is None
