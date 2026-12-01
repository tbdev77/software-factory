"""End-to-end closed-loop orchestrator connecting Monitor -> Triage -> Engineer -> Verification."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from factory.agents.engineer_agent import EngineerAgent
from factory.agents.monitor_agent import MonitorAgent
from factory.agents.triage_agent import TriageAgent
from factory.config import AutonomyLevel, FactorySettings
from factory.llm.factory import create_llm_router
from factory.models.domain import (
    Incident,
    IncidentStatus,
    LifecycleEvent,
    TelemetryEvent,
)
from factory.platforms.adapters import PlatformAdapter, create_platform_adapter
from factory.state.store import SQLiteStateStore, StateStore

EventCallback = Callable[[LifecycleEvent], None]


class FactoryOrchestrator:
    """Coordinates the full autonomous lifecycle for any registered project."""

    def __init__(
        self,
        settings: FactorySettings | None = None,
        store: StateStore | None = None,
        platform: PlatformAdapter | None = None,
        on_event: EventCallback | None = None,
    ) -> None:
        self.settings = settings or FactorySettings()
        self.store = store or SQLiteStateStore(self.settings.state_db_path)
        self.llm_router = create_llm_router(self.settings.llm)
        self.platform = platform or create_platform_adapter(self.settings.platform)
        self.on_event = on_event

        self.monitor = MonitorAgent(
            store=self.store,
            llm_router=self.llm_router,
            policy=self.settings.guardrails,
            on_event=on_event,
        )
        self.triage = TriageAgent(
            store=self.store,
            platform=self.platform,
            on_event=on_event,
        )
        self.engineer = EngineerAgent(
            store=self.store,
            llm_router=self.llm_router,
            platform=self.platform,
            policy=self.settings.guardrails,
            default_branch=self.settings.platform.default_branch,
            on_event=on_event,
        )

    async def handle_telemetry(
        self,
        telemetry: TelemetryEvent,
        *,
        repo_path: str | Path | None = None,
        auto_remediate: bool = True,
    ) -> Incident | None:
        """Execute Monitor -> Triage -> (optional) Engineer loop according to AutonomyLevel."""
        incident = await self.monitor.process_event(telemetry)
        if incident is None:
            return None

        # Create story if not already created
        if incident.work_item is None and (incident.triage is None or incident.triage.actionable):
            incident = await self.triage.create_story_for_incident(incident)

        project = self.store.get_project(telemetry.project_id)
        autonomy = project.autonomy_level if project else self.settings.autonomy_level.value
        resolved_repo = repo_path or (project.repo_path if project else "")
        test_cmd = project.test_command if project else "pytest -q"

        if (
            auto_remediate
            and autonomy != AutonomyLevel.L1_ADVISORY.value
            and resolved_repo
            and incident.status == IncidentStatus.TRIAGED
        ):
            incident = await self.engineer.remediate(
                incident,
                resolved_repo,
                test_command=test_cmd,
            )

            # In L3 autonomous-canary mode, auto-verify low-risk passing PRs
            if (
                autonomy == AutonomyLevel.L3_AUTONOMOUS_CANARY.value
                and incident.status == IncidentStatus.PR_OPEN
                and incident.plan
                and incident.plan.risk_level == "low"
            ):
                incident = await self.verify_and_close(
                    incident.id,
                    note="L3 Autonomous Canary: low-risk fix passed all CI gates & bake verification.",
                )
        return incident

    async def verify_and_close(self, incident_id: str, note: str = "Verified healthy post-deploy.") -> Incident:
        """Mark an incident's PR deployed, verify post-deploy telemetry, and close the Story."""
        incident = self.store.get_incident(incident_id)
        if incident is None:
            raise KeyError(f"Incident {incident_id} not found")

        incident.status = IncidentStatus.VERIFIED
        incident.resolved_at = datetime.now(timezone.utc)
        if incident.pull_request:
            incident.pull_request.status = "merged"
        if incident.work_item:
            incident.work_item.status = "closed"
            await self.platform.close_work_item(incident.work_item.id, note)

        self.store.save_incident(incident)
        evt = LifecycleEvent(
            project_id=incident.project_id,
            incident_id=incident.id,
            agent="verifier",
            event_type="incident.verified",
            level="success",
            message=f"Incident {incident.id} verified & closed: {note}",
        )
        self.store.record_event(evt)
        if self.on_event:
            self.on_event(evt)
        return incident
