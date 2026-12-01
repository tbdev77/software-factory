"""Cloud & local observability parsers (CloudWatch Logs, Azure Monitor, Local JSONL/logs)."""

from __future__ import annotations

import base64
import gzip
import json
import re
from pathlib import Path
from typing import Any

from factory.models.domain import TelemetryEvent

ERROR_LINE_RE = re.compile(r"\b(ERROR|CRITICAL|FATAL|Traceback|Exception|ZeroDivisionError|KeyError|ValueError)\b")


def parse_cloudwatch_subscription_event(
    aws_event: dict[str, Any],
    project_id: str,
    service_name: str,
    environment: str = "production",
) -> list[TelemetryEvent]:
    """Decode gzip+base64 AWS CloudWatch Logs Subscription Filter payload into TelemetryEvents."""
    raw_b64 = aws_event.get("awslogs", {}).get("data", "")
    if not raw_b64:
        return []
    decompressed = gzip.decompress(base64.b64decode(raw_b64)).decode("utf-8", errors="replace")
    payload = json.loads(decompressed)

    events: list[TelemetryEvent] = []
    for log_event in payload.get("logEvents", []):
        msg = str(log_event.get("message", ""))
        if not ERROR_LINE_RE.search(msg):
            continue
        error_type = _extract_error_type(msg)
        events.append(
            TelemetryEvent(
                project_id=project_id,
                service_name=service_name,
                environment=environment,
                error_type=error_type,
                message=msg.splitlines()[-1][:300],
                stack_trace=msg,
                metadata={"logGroup": payload.get("logGroup", ""), "logStream": payload.get("logStream", "")},
            )
        )
    return events


def parse_azure_monitor_alert(
    alert_payload: dict[str, Any],
    project_id: str,
    service_name: str,
    environment: str = "production",
) -> list[TelemetryEvent]:
    """Parse Azure Monitor Common Alert Schema payload into TelemetryEvents."""
    data = alert_payload.get("data", {})
    essentials = data.get("essentials", {})
    context = data.get("alertContext", {})

    description = essentials.get("description") or context.get("condition", {}).get("allOf", [{}])[0].get(
        "metricName", "Azure Monitor alert triggered"
    )
    raw_trace = json.dumps(context, indent=2)
    return [
        TelemetryEvent(
            project_id=project_id,
            service_name=service_name,
            environment=environment,
            level="ERROR",
            error_type=_extract_error_type(str(description) + "\n" + raw_trace),
            message=str(description)[:300],
            stack_trace=raw_trace,
            metadata={"alertRule": essentials.get("alertRule", ""), "severity": essentials.get("severity", "")},
        )
    ]


def parse_local_log_file(
    log_path: str | Path,
    project_id: str,
    service_name: str,
    environment: str = "local",
) -> list[TelemetryEvent]:
    """Read structured JSONL or plain-text error blocks from a local log file."""
    path = Path(log_path)
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []

    events: list[TelemetryEvent] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                obj = json.loads(line)
                if str(obj.get("level", "ERROR")).upper() in ("ERROR", "CRITICAL", "FATAL"):
                    events.append(
                        TelemetryEvent(
                            project_id=project_id,
                            service_name=obj.get("service_name", service_name),
                            environment=obj.get("environment", environment),
                            error_type=obj.get("error_type") or _extract_error_type(obj.get("stack_trace", "")),
                            message=str(obj.get("message", "Application error")),
                            stack_trace=str(obj.get("stack_trace", "")),
                            commit_sha=str(obj.get("commit_sha", "")),
                            correlation_id=str(obj.get("correlation_id", "")),
                        )
                    )
                continue
            except json.JSONDecodeError:
                pass

    if not events and ERROR_LINE_RE.search(text):
        events.append(
            TelemetryEvent(
                project_id=project_id,
                service_name=service_name,
                environment=environment,
                error_type=_extract_error_type(text),
                message=text.splitlines()[-1][:300],
                stack_trace=text,
            )
        )
    return events


def _extract_error_type(text: str) -> str:
    match = re.search(r"\b([A-Z][A-Za-z0-9]+(?:Error|Exception))\b", text)
    return match.group(1) if match else "RuntimeError"
