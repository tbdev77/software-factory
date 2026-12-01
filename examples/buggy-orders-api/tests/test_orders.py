"""Baseline unit tests for the sample Orders Microservice."""

from orders_service import apply_discount, calculate_average_item_price, convert_currency


def test_average_price_non_empty() -> None:
    items = [{"price": 10.0}, {"price": 20.0}, {"price": 30.0}]
    assert calculate_average_item_price(items) == 20.0


def test_convert_currency_usd_to_eur() -> None:
    assert convert_currency(100.0, "EUR") == 92.0


def test_apply_discount() -> None:
    assert apply_discount(200.0, 15.0) == 170.0
