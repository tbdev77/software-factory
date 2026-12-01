"""Factory helper to instantiate the configured LLMRouter from LLMConfig."""

from __future__ import annotations

from factory.config import LLMConfig, LLMProviderType
from factory.llm.base import LLMProvider, LLMRouter
from factory.llm.claude_provider import ClaudeProvider
from factory.llm.mock_provider import MockCodingLLMProvider
from factory.llm.providers import (
    AzureFoundryProvider,
    BedrockProvider,
    CodexProvider,
    LocalLLMProvider,
)


def _build_provider(provider_type: LLMProviderType, cfg: LLMConfig, role: str) -> tuple[LLMProvider, str]:
    is_triage = role == "triage"

    if provider_type == LLMProviderType.CLAUDE:
        model = cfg.claude_triage_model if is_triage else cfg.claude_engineer_model
        return ClaudeProvider(api_key=cfg.anthropic_api_key, default_model=model), model

    if provider_type == LLMProviderType.CODEX:
        model = cfg.codex_triage_model if is_triage else cfg.codex_engineer_model
        return CodexProvider(api_key=cfg.openai_api_key, default_model=model), model

    if provider_type == LLMProviderType.FOUNDRY:
        model = cfg.foundry_triage_deployment if is_triage else cfg.foundry_engineer_deployment
        return (
            AzureFoundryProvider(
                endpoint=cfg.foundry_endpoint,
                api_key=cfg.foundry_api_key,
                default_deployment=model,
                api_version=cfg.foundry_api_version,
            ),
            model,
        )

    if provider_type == LLMProviderType.BEDROCK:
        model = cfg.bedrock_triage_model if is_triage else cfg.bedrock_engineer_model
        return BedrockProvider(region=cfg.bedrock_region, default_model=model), model

    if provider_type == LLMProviderType.LOCAL:
        model = cfg.local_triage_model if is_triage else cfg.local_engineer_model
        return (
            LocalLLMProvider(
                base_url=cfg.local_base_url,
                api_key=cfg.local_api_key,
                default_model=model,
            ),
            model,
        )

    return MockCodingLLMProvider(), "factory-sim-v1"


def create_llm_router(cfg: LLMConfig) -> LLMRouter:
    triage_provider, triage_model = _build_provider(cfg.triage_provider, cfg, "triage")
    engineer_provider, engineer_model = _build_provider(cfg.engineer_provider, cfg, "engineer")
    return LLMRouter(
        triage_provider=triage_provider,
        engineer_provider=engineer_provider,
        triage_model=triage_model,
        engineer_model=engineer_model,
    )
