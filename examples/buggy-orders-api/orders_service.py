"""Sample Orders Microservice with intentional production defects for Software Factory demos."""

from __future__ import annotations

EXCHANGE_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.38,
}


def calculate_average_item_price(items: list[dict[str, float]]) -> float:
    """Compute the average unit price for order items.

    BUG #1: Does not guard against empty `items`, raising ZeroDivisionError.
    """
    total = sum(float(item.get("price", 0.0)) for item in items)
    return round(total / len(items), 2)


def convert_currency(amount: float, currency: str) -> float:
    """Convert a USD amount into the requested currency.

    BUG #2: Direct lookup fails with raw KeyError on lowercase or unsupported currency codes.
    """
    return round(amount * EXCHANGE_RATES[currency], 2)


def apply_discount(subtotal: float, percent: float) -> float:
    """Apply a percentage discount (0-100) to an order subtotal."""
    if percent < 0 or percent > 100:
        raise ValueError("Discount percent must be between 0 and 100")
    return round(subtotal * (1 - percent / 100.0), 2)
