"""Monitor Agent: scrubs telemetry, deduplicates via fingerprinting, and triages incidents."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from factory.config import GuardrailPolicy
from factory.llm.base import LLMMessage, LLMRouter, extract_json_block
from factory.models.domain import (
    Incident,
    IncidentStatus,
    LifecycleEvent,
    TelemetryEvent,
    TriageAnalysis,
)
from factory.security.fingerprint import compute_fingerprint
from factory.security.guardrails import CircuitBreaker
from factory.security.scrubber import scrub_secrets_and_pii, wrap_untrusted_telemetry
from factory.state.store import StateStore

EventCallback = Callable[[LifecycleEvent], None]


class MonitorAgent:
    """Scans runtime events, deduplicates, scrubs secrets/PII, and produces structured TriageAnalysis."""

    def __init__(
        self,
        store: StateStore,
        llm_router: LLMRouter,
        policy: GuardrailPolicy,
        on_event: EventCallback | None = None,
    ) -> None:
        self.store = store
        self.llm_router = llm_router
        self.policy = policy
        self.circuit_breaker = CircuitBreaker(policy)
        self.on_event = on_event

    def _emit(
        self,
        project_id: str,
        event_type: str,
        message: str,
        *,
        incident_id: str = "",
        level: str = "info",
        payload: dict[str, object] | None = None,
    ) -> LifecycleEvent:
        evt = LifecycleEvent(
            project_id=project_id,
            incident_id=incident_id,
            agent="monitor",
            event_type=event_type,
            level=level,
            message=message,
            payload=payload or {},
        )
        self.store.record_event(evt)
        if self.on_event:
            self.on_event(evt)
        return evt

    async def process_event(self, telemetry: TelemetryEvent) -> Incident | None:
        """Process a single TelemetryEvent through scrub -> fingerprint -> dedup -> LLM triage."""
        project = self.store.get_project(telemetry.project_id)
        project_paused = bool(project and project.paused)
        budget = self.store.get_budget_snapshot(self.policy)
        check = self.circuit_breaker.check_budget(budget, project_paused=project_paused)
        if not check.allowed:
            self._emit(
                telemetry.project_id,
                "circuit_breaker.tripped",
                "; ".join(check.violations),
                level="warn",
            )
            return None

        raw_evidence = f"{telemetry.error_type}: {telemetry.message}\n\n{telemetry.stack_trace}".strip()
        scrubbed = scrub_secrets_and_pii(raw_evidence)
        fp = compute_fingerprint(telemetry)

        existing = self.store.find_active_by_fingerprint(telemetry.project_id, fp)
        if existing is not None:
            existing.occurrence_count += 1
            existing.last_seen = datetime.now(timezone.utc)
            self.store.save_incident(existing)
            self._emit(
                telemetry.project_id,
                "incident.deduplicated",
                f"Deduplicated recurring incident {existing.id} (occurrences={existing.occurrence_count}).",
                incident_id=existing.id,
                payload={"fingerprint": fp, "occurrence_count": existing.occurrence_count},
            )
            return existing

        incident = Incident(
            fingerprint=fp,
            project_id=telemetry.project_id,
            service_name=telemetry.service_name,
            environment=telemetry.environment,
            status=IncidentStatus.DETECTED,
            title=f"{telemetry.error_type}: {telemetry.message[:100]}",
            summary=telemetry.message,
            scrubbed_evidence=scrubbed.text,
        )
        self.store.save_incident(incident)
        self._emit(
            telemetry.project_id,
            "incident.detected",
            f"Detected new incident {incident.id} ({telemetry.error_type}) — redacted {scrubbed.redactions} secrets/PII.",
            incident_id=incident.id,
            level="warn",
            payload={
                "fingerprint": fp,
                "redactions": scrubbed.redactions,
                "injection_signals": scrubbed.injection_signals,
            },
        )

        # Invoke Triage LLM with strict untrusted-data framing
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "You are an expert SRE & Staff Software Engineer performing automated incident triage. "
                    "Return ONLY JSON with keys: title, severity (P0|P1|P2|P3), summary, "
                    "root_cause_hypothesis, suspected_files (list[str]), acceptance_criteria (list[str]), "
                    "confidence (0..1), actionable (bool)."
                ),
            ),
            LLMMessage(
                role="user",
                content=(
                    f"TRIAGE_AGENT_TASK\n"
                    f"Project: {telemetry.project_id}\n"
                    f"Service: {telemetry.service_name} ({telemetry.environment})\n"
                    f"Commit: {telemetry.commit_sha or 'unknown'}\n\n"
                    f"{wrap_untrusted_telemetry(scrubbed.text)}"
                ),
            ),
        ]

        llm_resp = await self.llm_router.complete_for_role("triage", messages, json_mode=True)
        parsed = extract_json_block(llm_resp.content)
        triage = TriageAnalysis.model_validate(parsed)

        incident.triage = triage
        incident.title = triage.title
        incident.severity = triage.severity
        incident.summary = triage.summary
        incident.tokens_used += llm_resp.usage.total_tokens
        incident.cost_usd = round(incident.cost_usd + llm_resp.estimated_cost_usd, 6)
        incident.llm_provider = llm_resp.provider
        incident.llm_model = llm_resp.model
        self.store.save_incident(incident)
        self.store.add_usage(llm_resp.usage.total_tokens, llm_resp.estimated_cost_usd)

        self._emit(
            telemetry.project_id,
            "incident.analyzed",
            f"Triage complete [{triage.severity.value}] via {llm_resp.provider}/{llm_resp.model} (confidence={triage.confidence:.0%}).",
            incident_id=incident.id,
            payload={"severity": triage.severity.value, "suspected_files": triage.suspected_files},
        )
        return incident
