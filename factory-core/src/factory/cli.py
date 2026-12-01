"""CLI entrypoint for the Autonomous Software Factory."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from factory.agents.orchestrator import FactoryOrchestrator
from factory.config import FactorySettings
from factory.models.domain import ProjectRegistration, TelemetryEvent
from factory.observability.parsers import parse_local_log_file


async def _run_demo(repo_root: Path) -> None:
    settings = FactorySettings()
    orch = FactoryOrchestrator(settings=settings)
    sample_repo = repo_root / "examples" / "buggy-orders-api"

    orch.store.upsert_project(
        ProjectRegistration(
            id="orders-api",
            name="Orders Microservice (Demo)",
            repo_path=str(sample_repo),
            cloud_provider="local",
            platform="local",
            triage_llm=settings.llm.triage_provider.value,
            engineer_llm=settings.llm.engineer_provider.value,
            autonomy_level=settings.autonomy_level.value,
            test_command="pytest -q",
        )
    )

    event = TelemetryEvent(
        project_id="orders-api",
        service_name="orders-api",
        environment="production",
        error_type="ZeroDivisionError",
        message="division by zero in calculate_average_item_price for empty cart (user=alice@example.com)",
        stack_trace=(
            'Traceback (most recent call last):\n'
            '  File "orders_service.py", line 18, in calculate_average_item_price\n'
            '    return round(total / len(items), 2)\n'
            'ZeroDivisionError: division by zero\n'
            'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.secret_sig_12345'
        ),
        commit_sha="a1b2c3d",
    )

    incident = await orch.handle_telemetry(event, repo_path=sample_repo)
    if incident:
        print(json.dumps(incident.model_dump(mode="json"), indent=2))


async def _run_monitor(log_file: Path, project_id: str, service_name: str, repo_path: str) -> None:
    orch = FactoryOrchestrator()
    events = parse_local_log_file(log_file, project_id=project_id, service_name=service_name)
    for ev in events:
        inc = await orch.handle_telemetry(ev, repo_path=repo_path or None)
        if inc:
            print(f"[{inc.status.value}] {inc.id}: {inc.title}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="factory", description="Autonomous Software Factory CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    demo_p = sub.add_parser("demo", help="Run a local end-to-end closed-loop demo against buggy-orders-api")
    demo_p.add_argument("--root", default=".", help="Repository root containing examples/buggy-orders-api")

    mon_p = sub.add_parser("monitor", help="Scan a local log file and run autonomous triage/remediation")
    mon_p.add_argument("--log-file", required=True)
    mon_p.add_argument("--project-id", required=True)
    mon_p.add_argument("--service", default="app")
    mon_p.add_argument("--repo-path", default="")

    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(_run_demo(Path(args.root).resolve()))
    elif args.command == "monitor":
        asyncio.run(_run_monitor(Path(args.log_file), args.project_id, args.service, args.repo_path))


if __name__ == "__main__":
    main()
