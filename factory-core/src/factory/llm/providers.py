"""OpenAI / Codex, Azure AI Foundry, AWS Bedrock, and Local (Ollama/vLLM) LLM providers."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from factory.llm.base import LLMMessage, LLMProvider, LLMResponse, TokenUsage


class OpenAICompatibleProvider(LLMProvider):
    """Shared base for OpenAI/Codex, Azure AI Foundry, and Local Ollama/vLLM endpoints."""

    provider_name = "openai"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        default_model: str,
        provider_name: str = "codex",
        timeout: float = 120.0,
        extra_headers: dict[str, str] | None = None,
        cost_per_million_in: float = 2.0,
        cost_per_million_out: float = 8.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        self.provider_name = provider_name
        self.timeout = timeout
        self.extra_headers = extra_headers or {}
        self.cost_per_million_in = cost_per_million_in
        self.cost_per_million_out = cost_per_million_out

    def _endpoint_url(self, chosen_model: str) -> str:
        return f"{self.base_url}/chat/completions"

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
        payload: dict[str, Any] = {
            "model": chosen_model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            headers.setdefault("Authorization", f"Bearer {self.api_key}")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(self._endpoint_url(chosen_model), json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        usage_raw = data.get("usage", {})
        usage = TokenUsage(
            input_tokens=int(usage_raw.get("prompt_tokens", 0)),
            output_tokens=int(usage_raw.get("completion_tokens", 0)),
        )
        cost = (
            usage.input_tokens * self.cost_per_million_in
            + usage.output_tokens * self.cost_per_million_out
        ) / 1_000_000
        return LLMResponse(
            content=content.strip(),
            provider=self.provider_name,
            model=chosen_model,
            usage=usage,
            estimated_cost_usd=round(cost, 6),
            raw=data,
        )


class CodexProvider(OpenAICompatibleProvider):
    """OpenAI / Codex provider."""

    def __init__(self, api_key: str, default_model: str = "codex-mini-latest") -> None:
        super().__init__(
            api_key=api_key,
            base_url="https://api.openai.com/v1",
            default_model=default_model,
            provider_name="codex",
        )


class AzureFoundryProvider(OpenAICompatibleProvider):
    """Azure AI Foundry / Azure OpenAI provider."""

    def __init__(
        self,
        endpoint: str,
        api_key: str,
        default_deployment: str = "gpt-4o",
        api_version: str = "2024-10-21",
    ) -> None:
        self.api_version = api_version
        super().__init__(
            api_key=api_key,
            base_url=endpoint,
            default_model=default_deployment,
            provider_name="foundry",
            extra_headers={"api-key": api_key},
        )

    def _endpoint_url(self, chosen_model: str) -> str:
        return (
            f"{self.base_url}/openai/deployments/{chosen_model}"
            f"/chat/completions?api-version={self.api_version}"
        )


class LocalLLMProvider(OpenAICompatibleProvider):
    """Local / self-hosted LLM provider (Ollama, vLLM, LM Studio, llama.cpp)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434/v1",
        api_key: str = "ollama",
        default_model: str = "qwen2.5-coder:14b",
    ) -> None:
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            default_model=default_model,
            provider_name="local",
            cost_per_million_in=0.0,
            cost_per_million_out=0.0,
        )


class BedrockProvider(LLMProvider):
    """AWS Bedrock Runtime provider using the Converse API via boto3."""

    provider_name = "bedrock"

    def __init__(
        self,
        region: str = "us-east-1",
        default_model: str = "anthropic.claude-3-7-sonnet-20250219-v1:0",
    ) -> None:
        self.region = region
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

        def _invoke() -> dict[str, Any]:
            import boto3  # type: ignore[import-untyped]

            client = boto3.client("bedrock-runtime", region_name=self.region)
            system_msgs = [{"text": m.content} for m in messages if m.role == "system"]
            if json_mode:
                system_msgs.append({"text": "Respond ONLY with valid JSON."})
            converse_msgs = [
                {"role": m.role, "content": [{"text": m.content}]}
                for m in messages
                if m.role != "system"
            ]
            kwargs: dict[str, Any] = {
                "modelId": chosen_model,
                "messages": converse_msgs,
                "inferenceConfig": {"maxTokens": max_tokens, "temperature": temperature},
            }
            if system_msgs:
                kwargs["system"] = system_msgs
            return client.converse(**kwargs)

        data = await asyncio.to_thread(_invoke)
        blocks = data.get("output", {}).get("message", {}).get("content", [])
        text = "\n".join(b.get("text", "") for b in blocks if "text" in b).strip()
        usage_raw = data.get("usage", {})
        usage = TokenUsage(
            input_tokens=int(usage_raw.get("inputTokens", 0)),
            output_tokens=int(usage_raw.get("outputTokens", 0)),
        )
        cost = (usage.input_tokens * 3.0 + usage.output_tokens * 15.0) / 1_000_000
        return LLMResponse(
            content=text,
            provider=self.provider_name,
            model=chosen_model,
            usage=usage,
            estimated_cost_usd=round(cost, 6),
            raw=data,
        )
