"""Configuration & governance policies for the Autonomous Software Factory."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AutonomyLevel(str, Enum):
    """Defines how far autonomous remediation may proceed without human approval."""

    L1_ADVISORY = "L1_ADVISORY"  # Monitor + Story/Issue + Root-cause analysis only
    L2_PR_GATED = "L2_PR_GATED"  # Full fix + tests + PR/MR; human approval required to merge
    L3_AUTONOMOUS_CANARY = "L3_AUTONOMOUS_CANARY"  # Auto-merge low-risk passing canary + rollback


class LLMProviderType(str, Enum):
    CLAUDE = "claude"
    CODEX = "codex"
    FOUNDRY = "foundry"
    BEDROCK = "bedrock"
    LOCAL = "local"
    MOCK = "mock"


class PlatformType(str, Enum):
    ADO = "ado"
    GITLAB = "gitlab"
    LOCAL = "local"


class CloudProviderType(str, Enum):
    AWS = "aws"
    AZURE = "azure"
    LOCAL = "local"


class GuardrailPolicy(BaseModel):
    """Safety, blast-radius, and anti-runaway controls."""

    max_retries: int = Field(default=3, ge=1, le=10)
    cooldown_minutes: int = Field(default=60, ge=0)
    max_files_changed: int = Field(default=10, ge=1)
    max_lines_changed: int = Field(default=400, ge=10)
    daily_token_budget: int = Field(default=500_000, ge=1_000)
    per_incident_token_budget: int = Field(default=100_000, ge=1_000)
    daily_cost_cap_usd: float = Field(default=25.0, ge=0.0)
    forbidden_paths: list[str] = Field(
        default_factory=lambda: [
            ".github/workflows/",
            ".gitlab-ci.yml",
            "terraform/iam/",
            "secrets/",
            ".env",
        ]
    )
    allowed_branch_prefixes: list[str] = Field(default_factory=lambda: ["fix/", "feat/", "chore/"])


class LLMConfig(BaseModel):
    """Multi-provider LLM configuration with per-role routing."""

    triage_provider: LLMProviderType = LLMProviderType.MOCK
    engineer_provider: LLMProviderType = LLMProviderType.MOCK

    # Anthropic Claude
    anthropic_api_key: str = ""
    claude_triage_model: str = "claude-haiku-4-5"
    claude_engineer_model: str = "claude-sonnet-4-5"

    # OpenAI / Codex
    openai_api_key: str = ""
    codex_triage_model: str = "gpt-4.1-mini"
    codex_engineer_model: str = "codex-mini-latest"

    # Azure AI Foundry
    foundry_endpoint: str = ""
    foundry_api_key: str = ""
    foundry_api_version: str = "2024-10-21"
    foundry_triage_deployment: str = "gpt-4o-mini"
    foundry_engineer_deployment: str = "gpt-4o"

    # AWS Bedrock
    bedrock_region: str = "us-east-1"
    bedrock_triage_model: str = "anthropic.claude-3-5-haiku-20241022-v1:0"
    bedrock_engineer_model: str = "anthropic.claude-3-7-sonnet-20250219-v1:0"

    # Local LLM (Ollama / vLLM / OpenAI-compatible)
    local_base_url: str = "http://localhost:11434/v1"
    local_api_key: str = "ollama"
    local_triage_model: str = "qwen2.5-coder:7b"
    local_engineer_model: str = "qwen2.5-coder:14b"


class PlatformConfig(BaseModel):
    """SCM & Work-Item platform settings (ADO, GitLab, or Local)."""

    platform: PlatformType = PlatformType.LOCAL

    # Azure DevOps
    ado_org_url: str = ""
    ado_project: str = ""
    ado_repo_id: str = ""
    ado_pat: str = ""
    ado_work_item_type: str = "User Story"

    # GitLab
    gitlab_url: str = "https://gitlab.com"
    gitlab_project_id: str = ""
    gitlab_token: str = ""

    # Common repo defaults
    default_branch: str = "main"


class FactorySettings(BaseSettings):
    """Top-level environment-driven settings for Software Factory."""

    model_config = SettingsConfigDict(
        env_prefix="FACTORY_",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    environment: Literal["local", "staging", "production"] = "local"
    cloud_provider: CloudProviderType = CloudProviderType.LOCAL
    autonomy_level: AutonomyLevel = AutonomyLevel.L2_PR_GATED
    state_db_path: Path = Path(".factory_data/factory.db")
    dashboard_api_url: str = "http://127.0.0.1:8088"
    dashboard_api_token: str = ""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    platform: PlatformConfig = Field(default_factory=PlatformConfig)
    guardrails: GuardrailPolicy = Field(default_factory=GuardrailPolicy)
