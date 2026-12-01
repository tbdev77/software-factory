"""Core domain models shared across agents, adapters, state store, and dashboard API."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Severity(str, Enum):
    P0 = "P0"  # Critical outage / data loss
    P1 = "P1"  # High-impact broken flow / elevated 5xx
    P2 = "P2"  # Degraded functionality / intermittent error
    P3 = "P3"  # Minor bug / warning regression


class IncidentStatus(str, Enum):
    DETECTED = "detected"
    TRIAGED = "triaged"
    ENGINEERING = "engineering"
    VERIFYING = "verifying"
    PR_OPEN = "pr_open"
    DEPLOYED = "deployed"
    VERIFIED = "verified"
    NEEDS_HUMAN = "needs_human"
    DISMISSED = "dismissed"


class TelemetryEvent(BaseModel):
    """Normalized runtime log/exception/metric anomaly from any cloud provider."""

    event_id: str = Field(default_factory=lambda: uuid4().hex[:12])
    project_id: str
    service_name: str
    environment: str = "production"
    timestamp: datetime = Field(default_factory=utc_now)
    level: str = "ERROR"
    error_type: str = "UnhandledException"
    message: str
    stack_trace: str = ""
    commit_sha: str = ""
    correlation_id: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class TriageAnalysis(BaseModel):
    """Structured root-cause assessment produced by the Triage LLM."""

    title: str
    severity: Severity = Severity.P2
    summary: str
    root_cause_hypothesis: str
    suspected_files: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    actionable: bool = True


class WorkItem(BaseModel):
    """Normalized Azure DevOps Work Item / GitLab Issue / Local Story."""

    id: str
    platform: str
    title: str
    description: str
    url: str = ""
    status: str = "open"
    labels: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class FilePatch(BaseModel):
    """A single file modification proposed by the Engineer Agent."""

    path: str
    action: str = "modify"  # modify | create | delete
    content: str = ""
    rationale: str = ""


class RemediationPlan(BaseModel):
    """Structured engineering plan & patches returned by the Engineer LLM."""

    summary: str
    root_cause: str
    plan_steps: list[str] = Field(default_factory=list)
    patches: list[FilePatch] = Field(default_factory=list)
    test_command: str = "pytest -q"
    rollback_notes: str = "Revert the PR commit to restore previous behavior."
    risk_level: str = "low"  # low | medium | high


class PullRequest(BaseModel):
    """Normalized Azure DevOps Pull Request / GitLab Merge Request / Local PR."""

    id: str
    platform: str
    title: str
    description: str
    source_branch: str
    target_branch: str = "main"
    url: str = ""
    status: str = "open"
    diff: str = ""
    commit_sha: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class PatchRunAttempt(BaseModel):
    """Telemetry from a single Engineer Agent attempt inside the self-healing loop."""

    attempt: int
    success: bool
    test_command: str
    test_output: str = ""
    files_changed: list[str] = Field(default_factory=list)
    lines_changed: int = 0
    tokens_used: int = 0
    cost_usd: float = 0.0
    error: str = ""
    timestamp: datetime = Field(default_factory=utc_now)


class Incident(BaseModel):
    """Full stateful record of an autonomous incident lifecycle."""

    id: str = Field(default_factory=lambda: f"INC-{uuid4().hex[:8].upper()}")
    fingerprint: str
    project_id: str
    service_name: str
    environment: str = "production"
    status: IncidentStatus = IncidentStatus.DETECTED
    severity: Severity = Severity.P2
    title: str
    summary: str = ""
    scrubbed_evidence: str = ""
    occurrence_count: int = 1
    first_seen: datetime = Field(default_factory=utc_now)
    last_seen: datetime = Field(default_factory=utc_now)
    resolved_at: datetime | None = None

    triage: TriageAnalysis | None = None
    work_item: WorkItem | None = None
    plan: RemediationPlan | None = None
    pull_request: PullRequest | None = None
    attempts: list[PatchRunAttempt] = Field(default_factory=list)

    tokens_used: int = 0
    cost_usd: float = 0.0
    llm_provider: str = ""
    llm_model: str = ""
    escalation_reason: str = ""
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class LifecycleEvent(BaseModel):
    """Real-time event streamed to Mission Control Dashboard (SSE/WebSocket) & audit log."""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    timestamp: datetime = Field(default_factory=utc_now)
    project_id: str
    incident_id: str = ""
    agent: str  # monitor | triage | engineer | verifier | operator
    event_type: str  # incident.detected | story.created | engineer.plan | test.passed | pr.opened | ...
    level: str = "info"  # info | warn | error | success
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ProjectRegistration(BaseModel):
    """A Terraform-deployed application registered with the Software Factory."""

    id: str
    name: str
    repo_path: str = ""
    repo_url: str = ""
    cloud_provider: str = "local"  # aws | azure | local
    platform: str = "local"  # ado | gitlab | local
    triage_llm: str = "mock"
    engineer_llm: str = "mock"
    autonomy_level: str = "L2_PR_GATED"
    paused: bool = False
    test_command: str = "pytest -q"
    last_heartbeat: datetime = Field(default_factory=utc_now)
    created_at: datetime = Field(default_factory=utc_now)


class BudgetSnapshot(BaseModel):
    """Daily budget & circuit-breaker telemetry."""

    date: str
    tokens_used: int = 0
    daily_token_budget: int = 500_000
    cost_usd: float = 0.0
    daily_cost_cap_usd: float = 25.0
    global_paused: bool = False
