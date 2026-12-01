"""Pluggable LLM Provider abstraction & per-role router."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class LLMMessage(BaseModel):
    role: str  # system | user | assistant
    content: str


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class LLMResponse(BaseModel):
    content: str
    provider: str
    model: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    estimated_cost_usd: float = 0.0
    raw: dict[str, Any] = Field(default_factory=dict)


def extract_json_block(text: str) -> dict[str, Any]:
    """Robustly extract a JSON object from raw LLM output or fenced markdown blocks."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(cleaned[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError(f"LLM response did not contain a valid JSON object: {text[:300]}")


class LLMProvider(ABC):
    """Unified interface for Claude, Codex, Azure AI Foundry, AWS Bedrock, and Local LLMs."""

    provider_name: str = "base"

    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        *,
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        json_mode: bool = False,
    ) -> LLMResponse: ...


class LLMRouter:
    """Routes agent roles (triage vs engineer) to independently configured LLM providers."""

    def __init__(
        self,
        triage_provider: LLMProvider,
        engineer_provider: LLMProvider,
        triage_model: str | None = None,
        engineer_model: str | None = None,
    ) -> None:
        self.triage_provider = triage_provider
        self.engineer_provider = engineer_provider
        self.triage_model = triage_model
        self.engineer_model = engineer_model

    async def complete_for_role(
        self,
        role: str,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        json_mode: bool = False,
    ) -> LLMResponse:
        if role == "triage":
            return await self.triage_provider.complete(
                messages,
                model=self.triage_model,
                temperature=temperature,
                max_tokens=max_tokens,
                json_mode=json_mode,
            )
        return await self.engineer_provider.complete(
            messages,
            model=self.engineer_model,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
