"""Triage Agent: creates and enriches ADO Work Items or GitLab Issues from analyzed incidents."""

from __future__ import annotations

from collections.abc import Callable

from factory.models.domain import Incident, IncidentStatus, LifecycleEvent
from factory.platforms.adapters import PlatformAdapter
from factory.state.store import StateStore

EventCallback = Callable[[LifecycleEvent], None]


class TriageAgent:
    """Translates a triaged Incident into a structured ADO User Story / Bug or GitLab Issue."""

    def __init__(
        self,
        store: StateStore,
        platform: PlatformAdapter,
        on_event: EventCallback | None = None,
    ) -> None:
        self.store = store
        self.platform = platform
        self.on_event = on_event

    def _emit(
        self,
        incident: Incident,
        event_type: str,
        message: str,
        *,
        level: str = "info",
        payload: dict[str, object] | None = None,
    ) -> LifecycleEvent:
        evt = LifecycleEvent(
            project_id=incident.project_id,
            incident_id=incident.id,
            agent="triage",
            event_type=event_type,
            level=level,
            message=message,
            payload=payload or {},
        )
        self.store.record_event(evt)
        if self.on_event:
            self.on_event(evt)
        return evt

    async def create_story_for_incident(self, incident: Incident) -> Incident:
        """Create a work item on ADO/GitLab/Local and transition the incident to TRIAGED."""
        if incident.work_item is not None:
            return incident

        triage = incident.triage
        criteria_md = "\n".join(
            f"- [ ] {c}" for c in (triage.acceptance_criteria if triage else ["Resolve root cause and add regression test"])
        )
        suspected_md = ", ".join(f"`{f}`" for f in (triage.suspected_files if triage else [])) or "TBD"

        description = (
            f"## Autonomous Incident Report ({incident.id})\n\n"
            f"- **Service:** `{incident.service_name}` (`{incident.environment}`)\n"
            f"- **Severity:** `{incident.severity.value}`\n"
            f"- **Fingerprint:** `{incident.fingerprint}`\n"
            f"- **Occurrences:** {incident.occurrence_count}\n"
            f"- **Suspected Files:** {suspected_md}\n\n"
            f"### Summary\n{incident.summary}\n\n"
            f"### Root-Cause Hypothesis\n"
            f"{triage.root_cause_hypothesis if triage else 'Pending investigation'}\n\n"
            f"### Acceptance Criteria\n{criteria_md}\n\n"
            f"### Scrubbed Telemetry Evidence\n```\n{incident.scrubbed_evidence[:3000]}\n```\n"
        )

        labels = [
            "software-factory",
            "auto-triage",
            f"severity:{incident.severity.value.lower()}",
            "agent:ready",
        ]
        story_title = f"[{incident.severity.value}] {incident.title}"
        work_item = await self.platform.create_work_item(
            title=story_title,
            description=description,
            labels=labels,
        )

        incident.work_item = work_item
        incident.status = IncidentStatus.TRIAGED
        self.store.save_incident(incident)

        self._emit(
            incident,
            "story.created",
            f"Created {work_item.platform.upper()} story {work_item.id}: {work_item.title}",
            level="success",
            payload={"work_item_id": work_item.id, "url": work_item.url, "platform": work_item.platform},
        )
        return incident
