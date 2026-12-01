"""End-to-end closed-loop tests against the real sample buggy-orders-api repository."""

from pathlib import Path

import pytest

from factory.agents.orchestrator import FactoryOrchestrator
from factory.config import AutonomyLevel, FactorySettings
from factory.models.domain import IncidentStatus, ProjectRegistration, TelemetryEvent

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_REPO = REPO_ROOT / "examples" / "buggy-orders-api"


@pytest.mark.asyncio
async def test_full_closed_loop_detect_triage_branch_fix_pytest_pr_verify(tmp_path: Path) -> None:
    settings = FactorySettings(
        state_db_path=tmp_path / "factory.db",
        autonomy_level=AutonomyLevel.L2_PR_GATED,
    )
    events_seen: list[str] = []
    orch = FactoryOrchestrator(settings=settings, on_event=lambda e: events_seen.append(e.event_type))

    orch.store.upsert_project(
        ProjectRegistration(
            id="orders-api",
            name="Orders API",
            repo_path=str(SAMPLE_REPO),
            autonomy_level=AutonomyLevel.L2_PR_GATED.value,
            test_command="pytest -q",
        )
    )

    telemetry = TelemetryEvent(
        project_id="orders-api",
        service_name="orders-api",
        error_type="ZeroDivisionError",
        message="division by zero in calculate_average_item_price for alice@example.com",
        stack_trace=(
            'Traceback (most recent call last):\n'
            '  File "orders_service.py", line 18, in calculate_average_item_price\n'
            '    return round(total / len(items), 2)\n'
            "ZeroDivisionError: division by zero"
        ),
    )

    inc = await orch.handle_telemetry(telemetry, repo_path=SAMPLE_REPO)
    assert inc is not None
    assert inc.status == IncidentStatus.PR_OPEN
    assert inc.work_item is not None
    assert inc.pull_request is not None
    assert inc.pull_request.source_branch.startswith("fix/")
    assert "if not items:" in inc.pull_request.diff
    assert "alice@example.com" not in inc.scrubbed_evidence
    assert len(inc.attempts) == 1
    assert inc.attempts[0].success is True
    assert "passed" in inc.attempts[0].test_output.lower()

    # Duplicate event should deduplicate cleanly instead of opening a second story/PR
    dup = await orch.handle_telemetry(telemetry, repo_path=SAMPLE_REPO)
    assert dup is not None
    assert dup.id == inc.id
    assert dup.occurrence_count == 2

    # Post-deploy verification closes story and incident
    verified = await orch.verify_and_close(inc.id)
    assert verified.status == IncidentStatus.VERIFIED
    assert verified.resolved_at is not None
    assert "pr.opened" in events_seen
    assert "incident.verified" in events_seen


@pytest.mark.asyncio
async def test_l1_advisory_stops_after_story_creation(tmp_path: Path) -> None:
    settings = FactorySettings(
        state_db_path=tmp_path / "l1.db",
        autonomy_level=AutonomyLevel.L1_ADVISORY,
    )
    orch = FactoryOrchestrator(settings=settings)
    telemetry = TelemetryEvent(
        project_id="orders-l1",
        service_name="orders-l1",
        error_type="KeyError",
        message="KeyError: 'eur' in convert_currency",
        stack_trace="KeyError: 'eur'",
    )
    inc = await orch.handle_telemetry(telemetry, repo_path=SAMPLE_REPO)
    assert inc is not None
    assert inc.status == IncidentStatus.TRIAGED
    assert inc.work_item is not None
    assert inc.pull_request is None
