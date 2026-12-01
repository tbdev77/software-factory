"""Anthropic Claude LLM provider adapter (Messages API)."""

from __future__ import annotations

import httpx

from factory.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage


class ClaudeProvider(LLMProvider):
    provider_name = "claude"

    def __init__(
        self,
        api_key: str,
        default_model: str = "claude-sonnet-4-5",
        base_url: str = "https://api.anthropic.com/v1/messages",
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key
        self.default_model = default_model
        self.base_url = base_url
        self.timeout = timeout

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
        system_parts = [m.content for m in messages if m.role == "system"]
        chat_messages = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        if json_mode:
            system_parts.append("Respond ONLY with valid JSON matching the requested schema.")

        payload: dict[str, object] = {
            "model": chosen_model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": chat_messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(self.base_url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        text_blocks = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        usage_raw = data.get("usage", {})
        usage = TokenUsage(
            input_tokens=int(usage_raw.get("input_tokens", 0)),
            output_tokens=int(usage_raw.get("output_tokens", 0)),
        )
        cost = (usage.input_tokens * 3.0 + usage.output_tokens * 15.0) / 1_000_000
        return LLMResponse(
            content="\n".join(text_blocks).strip(),
            provider=self.provider_name,
            model=chosen_model,
            usage=usage,
            estimated_cost_usd=round(cost, 6),
            raw=data,
        )
