"""Ephemeral CI Runner entrypoint invoked by Azure Pipelines or GitLab CI on Story/Issue creation."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from factory.agents.orchestrator import FactoryOrchestrator
from factory.config import FactorySettings
from factory.models.domain import Incident, IncidentStatus, Severity, TriageAnalysis, WorkItem


async def run_engineer_for_story(
    *,
    repo_path: Path,
    project_id: str,
    work_item_id: str,
    title: str,
    description: str,
    test_command: str,
) -> None:
    settings = FactorySettings()
    orch = FactoryOrchestrator(settings=settings)

    incident = Incident(
        fingerprint=f"story-{work_item_id}",
        project_id=project_id,
        service_name=project_id,
        status=IncidentStatus.TRIAGED,
        severity=Severity.P1,
        title=title,
        summary=description[:500],
        scrubbed_evidence=description,
        triage=TriageAnalysis(
            title=title,
            severity=Severity.P1,
            summary=description[:300],
            root_cause_hypothesis="Derived from work item specification.",
        ),
        work_item=WorkItem(
            id=work_item_id,
            platform=settings.platform.platform.value,
            title=title,
            description=description,
        ),
    )
    orch.store.save_incident(incident)

    result = await orch.engineer.remediate(incident, repo_path=repo_path, test_command=test_command)
    print(json.dumps(result.model_dump(mode="json"), indent=2))
    if result.status == IncidentStatus.NEEDS_HUMAN:
        raise SystemExit(2)


def main() -> None:
    p = argparse.ArgumentParser(description="Software Factory Ephemeral Engineer Runner")
    p.add_argument("--repo-path", required=True)
    p.add_argument("--project-id", required=True)
    p.add_argument("--work-item-id", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--description", default="")
    p.add_argument("--test-command", default="pytest -q")
    args = p.parse_args()

    asyncio.run(
        run_engineer_for_story(
            repo_path=Path(args.repo_path).resolve(),
            project_id=args.project_id,
            work_item_id=args.work_item_id,
            title=args.title,
            description=args.description,
            test_command=args.test_command,
        )
    )


if __name__ == "__main__":
    main()
