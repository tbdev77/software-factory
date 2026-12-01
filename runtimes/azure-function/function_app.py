"""Azure Functions Python v2 handler for the companion Monitor & Triage Agent."""

from __future__ import annotations

import json
import os
from typing import Any

import azure.functions as func  # type: ignore[import-untyped]

from factory.agents.orchestrator import FactoryOrchestrator
from factory.config import FactorySettings
from factory.observability.parsers import parse_azure_monitor_alert

app = func.FunctionApp()


@app.route(route="monitor-alert", auth_level=func.AuthLevel.FUNCTION, methods=["POST"])
async def monitor_alert(req: func.HttpRequest) -> func.HttpResponse:
    """Webhook receiver for Azure Monitor Action Groups (Common Alert Schema)."""
    try:
        payload: dict[str, Any] = req.get_json()
    except ValueError:
        return func.HttpResponse("Invalid JSON payload", status_code=400)

    project_id = os.getenv("FACTORY_PROJECT_ID", "default-app")
    service_name = os.getenv("FACTORY_SERVICE_NAME", project_id)
    environment = os.getenv("FACTORY_ENVIRONMENT", "production")

    orch = FactoryOrchestrator(settings=FactorySettings())
    events = parse_azure_monitor_alert(
        payload, project_id=project_id, service_name=service_name, environment=environment
    )
    incident_ids: list[str] = []
    for tel in events:
        # Function App monitors & opens ADO/GitLab story; CI runner executes Engineer Agent
        inc = await orch.handle_telemetry(tel, auto_remediate=False)
        if inc:
            incident_ids.append(inc.id)

    return func.HttpResponse(
        json.dumps({"processed": len(incident_ids), "incident_ids": incident_ids}),
        mimetype="application/json",
        status_code=200,
    )
