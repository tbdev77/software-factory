"""AWS Lambda handler for the companion Monitor & Triage Agent.

Supports both CloudWatch Logs Subscription Filter events and EventBridge scheduled sweeps.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

from factory.agents.orchestrator import FactoryOrchestrator
from factory.config import FactorySettings
from factory.observability.parsers import parse_cloudwatch_subscription_event
from factory.state.store import DynamoDBStateStore


def _build_orchestrator() -> FactoryOrchestrator:
    settings = FactorySettings()
    table_name = os.getenv("FACTORY_DYNAMODB_TABLE", "")
    store = (
        DynamoDBStateStore(table_name=table_name, region=os.getenv("AWS_REGION", "us-east-1"))
        if table_name
        else None
    )
    return FactoryOrchestrator(settings=settings, store=store)


async def _handle_async(event: dict[str, Any]) -> dict[str, Any]:
    orch = _build_orchestrator()
    project_id = os.getenv("FACTORY_PROJECT_ID", "default-app")
    service_name = os.getenv("FACTORY_SERVICE_NAME", project_id)
    environment = os.getenv("FACTORY_ENVIRONMENT", "production")

    telemetry_events = parse_cloudwatch_subscription_event(
        event, project_id=project_id, service_name=service_name, environment=environment
    )
    processed: list[str] = []
    for tel in telemetry_events:
        # Monitor Lambda creates stories only; Engineer Agent runs in ephemeral CI pipeline runner
        inc = await orch.handle_telemetry(tel, auto_remediate=False)
        if inc:
            processed.append(inc.id)
    return {"processed_count": len(processed), "incident_ids": processed}


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return asyncio.run(_handle_async(event))
