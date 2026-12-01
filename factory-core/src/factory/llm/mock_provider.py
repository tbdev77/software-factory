"""Deterministic local simulation LLM provider for offline testing & live demos."""

from __future__ import annotations

import json

from factory.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage


class MockCodingLLMProvider(LLMProvider):
    """
    Produces realistic structured TriageAnalysis & RemediationPlan responses offline.
    Knows how to fix the sample `buggy-orders-api` defects with real working code & tests,
    so the entire autonomous Git -> Branch -> Patch -> Pytest -> PR loop runs 100% locally.
    """

    provider_name = "mock"

    def __init__(self, default_model: str = "factory-sim-v1") -> None:
        self.default_model = default_model

    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        json_mode: bool = False,
    ) -> LLMResponse:
        chosen_model = model or self.default_model
        combined = "\n".join(m.content for m in messages)

        if "TRIAGE_AGENT_TASK" in combined:
            content = self._handle_triage(combined)
            usage = TokenUsage(input_tokens=420, output_tokens=210)
        else:
            content = self._handle_engineer(combined)
            usage = TokenUsage(input_tokens=1180, output_tokens=640)

        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=chosen_model,
            usage=usage,
            estimated_cost_usd=round(usage.total_tokens * 0.000003, 6),
        )

    def _handle_triage(self, prompt: str) -> str:
        if "ZeroDivisionError" in prompt or "calculate_average_item_price" in prompt:
            data = {
                "title": "ZeroDivisionError in calculate_average_item_price when cart is empty",
                "severity": "P1",
                "summary": (
                    "Order pricing endpoint crashes with ZeroDivisionError when computing average "
                    "item price for an empty order item list."
                ),
                "root_cause_hypothesis": (
                    "orders_service.py divides total price by len(items) without guarding for len(items) == 0."
                ),
                "suspected_files": ["orders_service.py", "tests/test_orders.py"],
                "acceptance_criteria": [
                    "calculate_average_item_price([]) returns 0.0 instead of raising ZeroDivisionError",
                    "Existing non-empty cart calculations remain unchanged",
                    "Unit regression test covers empty cart input",
                ],
                "confidence": 0.96,
                "actionable": True,
            }
        elif "KeyError" in prompt or "convert_currency" in prompt:
            data = {
                "title": "KeyError in convert_currency for unsupported or lowercase currency codes",
                "severity": "P1",
                "summary": (
                    "Currency conversion throws unhandled KeyError when given lowercase codes "
                    "(e.g. 'eur') or unsupported currencies."
                ),
                "root_cause_hypothesis": (
                    "convert_currency performs direct dictionary lookup EXCHANGE_RATES[currency] "
                    "without normalizing case or raising a clean ValueError."
                ),
                "suspected_files": ["orders_service.py", "tests/test_orders.py"],
                "acceptance_criteria": [
                    "Currency codes are normalized with .strip().upper()",
                    "Unsupported currency raises descriptive ValueError instead of raw KeyError",
                    "Regression tests verify lowercase and unsupported currencies",
                ],
                "confidence": 0.94,
                "actionable": True,
            }
        else:
            data = {
                "title": "Runtime exception detected in application logs",
                "severity": "P2",
                "summary": "Monitor agent detected a recurring application exception requiring investigation.",
                "root_cause_hypothesis": "Unhandled edge case in request handler or domain service.",
                "suspected_files": ["orders_service.py"],
                "acceptance_criteria": [
                    "Handle invalid or edge-case inputs gracefully",
                    "Add automated regression test reproducing the stack trace",
                ],
                "confidence": 0.78,
                "actionable": True,
            }
        return json.dumps(data, indent=2)

    def _handle_engineer(self, prompt: str) -> str:
        if "ZeroDivisionError" in prompt or "calculate_average_item_price" in prompt:
            patched_service = '''"""Sample Orders Microservice used to demonstrate the Autonomous Software Factory."""

from __future__ import annotations

EXCHANGE_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.38,
}


def calculate_average_item_price(items: list[dict[str, float]]) -> float:
    """Compute the average unit price for order items, safely returning 0.0 for empty carts."""
    if not items:
        return 0.0
    total = sum(float(item.get("price", 0.0)) for item in items)
    return round(total / len(items), 2)


def convert_currency(amount: float, currency: str) -> float:
    """Convert a USD amount into the requested currency."""
    code = currency.strip().upper()
    if code not in EXCHANGE_RATES:
        raise ValueError(f"Unsupported currency code: {currency}")
    return round(amount * EXCHANGE_RATES[code], 2)


def apply_discount(subtotal: float, percent: float) -> float:
    """Apply a percentage discount (0-100) to an order subtotal."""
    if percent < 0 or percent > 100:
        raise ValueError("Discount percent must be between 0 and 100")
    return round(subtotal * (1 - percent / 100.0), 2)
'''
            patched_tests = '''"""Unit & regression tests for the sample Orders Microservice."""

import pytest

from orders_service import apply_discount, calculate_average_item_price, convert_currency


def test_average_price_non_empty() -> None:
    items = [{"price": 10.0}, {"price": 20.0}, {"price": 30.0}]
    assert calculate_average_item_price(items) == 20.0


def test_average_price_empty_cart_regression() -> None:
    """Regression test: empty cart must return 0.0 instead of raising ZeroDivisionError."""
    assert calculate_average_item_price([]) == 0.0


def test_convert_currency_usd_to_eur() -> None:
    assert convert_currency(100.0, "EUR") == 92.0


def test_convert_currency_lowercase_and_invalid() -> None:
    assert convert_currency(100.0, "eur") == 92.0
    with pytest.raises(ValueError, match="Unsupported currency"):
        convert_currency(100.0, "XYZ")


def test_apply_discount() -> None:
    assert apply_discount(200.0, 15.0) == 170.0
'''
            plan = {
                "summary": "Guard calculate_average_item_price against empty carts and harden currency lookup",
                "root_cause": "Division by len(items) when items == [] caused ZeroDivisionError in production.",
                "plan_steps": [
                    "Add early return 0.0 in calculate_average_item_price when items is empty.",
                    "Normalize currency codes and raise ValueError on unsupported currencies.",
                    "Add regression tests in tests/test_orders.py and verify full pytest suite passes.",
                ],
                "patches": [
                    {
                        "path": "orders_service.py",
                        "action": "modify",
                        "content": patched_service,
                        "rationale": "Handle empty item list safely and normalize currency lookup.",
                    },
                    {
                        "path": "tests/test_orders.py",
                        "action": "modify",
                        "content": patched_tests,
                        "rationale": "Add regression test for empty cart and currency validation.",
                    },
                ],
                "test_command": "pytest -q",
                "rollback_notes": "Revert this PR commit to restore prior orders_service.py behavior.",
                "risk_level": "low",
            }
            return json.dumps(plan, indent=2)

        # Fallback patch for KeyError / currency defect
        patched_service = '''"""Sample Orders Microservice used to demonstrate the Autonomous Software Factory."""

from __future__ import annotations

EXCHANGE_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "CAD": 1.38,
}


def calculate_average_item_price(items: list[dict[str, float]]) -> float:
    """Compute the average unit price for order items, safely returning 0.0 for empty carts."""
    if not items:
        return 0.0
    total = sum(float(item.get("price", 0.0)) for item in items)
    return round(total / len(items), 2)


def convert_currency(amount: float, currency: str) -> float:
    """Convert a USD amount into the requested currency."""
    code = currency.strip().upper()
    if code not in EXCHANGE_RATES:
        raise ValueError(f"Unsupported currency code: {currency}")
    return round(amount * EXCHANGE_RATES[code], 2)


def apply_discount(subtotal: float, percent: float) -> float:
    """Apply a percentage discount (0-100) to an order subtotal."""
    if percent < 0 or percent > 100:
        raise ValueError("Discount percent must be between 0 and 100")
    return round(subtotal * (1 - percent / 100.0), 2)
'''
        patched_tests = '''"""Unit & regression tests for the sample Orders Microservice."""

import pytest

from orders_service import apply_discount, calculate_average_item_price, convert_currency


def test_average_price_non_empty() -> None:
    items = [{"price": 10.0}, {"price": 20.0}, {"price": 30.0}]
    assert calculate_average_item_price(items) == 20.0


def test_convert_currency_usd_to_eur() -> None:
    assert convert_currency(100.0, "EUR") == 92.0


def test_convert_currency_lowercase_regression() -> None:
    assert convert_currency(100.0, "eur") == 92.0
    with pytest.raises(ValueError, match="Unsupported currency"):
        convert_currency(100.0, "XYZ")


def test_apply_discount() -> None:
    assert apply_discount(200.0, 15.0) == 170.0
'''
        plan = {
            "summary": "Normalize currency codes and raise descriptive ValueError instead of KeyError",
            "root_cause": "Unvalidated dictionary lookup EXCHANGE_RATES[currency] threw KeyError on lowercase or unknown codes.",
            "plan_steps": [
                "Normalize currency code with .strip().upper() in convert_currency.",
                "Raise descriptive ValueError when currency code is unsupported.",
                "Add regression tests for lowercase and unsupported currency codes.",
            ],
            "patches": [
                {
                    "path": "orders_service.py",
                    "action": "modify",
                    "content": patched_service,
                    "rationale": "Prevent KeyError by normalizing and validating currency codes.",
                },
                {
                    "path": "tests/test_orders.py",
                    "action": "modify",
                    "content": patched_tests,
                    "rationale": "Add currency normalization & invalid code regression tests.",
                },
            ],
            "test_command": "pytest -q",
            "rollback_notes": "Revert this PR commit to restore prior orders_service.py behavior.",
            "risk_level": "low",
        }
        return json.dumps(plan, indent=2)
