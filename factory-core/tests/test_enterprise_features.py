"""Tests for Visual Setup Wizard config API, secret masking, exports, cloud parsers, and factories."""

import base64
import gzip
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.api.app import create_app  # noqa: E402
from factory.config import (  # noqa: E402
    FactorySettings,
    LLMConfig,
    LLMProviderType,
    PlatformConfig,
    PlatformType,
)
from factory.config_store import SECRET_MASK  # noqa: E402
from factory.llm.factory import create_llm_router  # noqa: E402
from factory.observability.parsers import (  # noqa: E402
    parse_azure_monitor_alert,
    parse_cloudwatch_subscription_event,
)
from factory.platforms.adapters import (  # noqa: E402
    AzureDevOpsAdapter,
    GitLabAdapter,
    LocalPlatformAdapter,
    create_platform_adapter,
)


def test_visual_wizard_config_save_masks_and_preserves_secrets_and_exports(tmp_path: Path) -> None:
    app = create_app(FactorySettings(state_db_path=tmp_path / "wiz.db"))
    client = TestClient(app)

    cfg = client.get("/api/config").json()
    assert cfg["wizard_completed"] is False

    # Save via Visual Setup Wizard with a secret API key
    cfg["wizard_completed"] = True
    cfg["cloud_provider"] = "aws"
    cfg["autonomy_level"] = "L2_PR_GATED"
    cfg["llm"]["triage_provider"] = "bedrock"
    cfg["llm"]["engineer_provider"] = "claude"
    cfg["llm"]["anthropic_api_key"] = "sk-ant-super-secret-test-key"
    cfg["platform"]["platform"] = "gitlab"
    cfg["platform"]["gitlab_project_id"] = "enterprise/orders-api"

    saved = client.put("/api/config", json=cfg)
    assert saved.status_code == 200
    body = saved.json()
    assert body["wizard_completed"] is True
    assert body["llm"]["anthropic_api_key"] == SECRET_MASK

    # Subsequent update submitting the masked placeholder must preserve the real secret
    body["guardrails"]["daily_cost_cap_usd"] = 40.0
    saved2 = client.put("/api/config", json=body)
    assert saved2.status_code == 200
    reloaded_raw = app.state.config_store.load()
    assert reloaded_raw.llm.anthropic_api_key == "sk-ant-super-secret-test-key"
    assert reloaded_raw.guardrails.daily_cost_cap_usd == 40.0

    # Export .env and terraform.tfvars must never leak raw secrets
    env_text = client.get("/api/config/export?format=env").text
    assert "FACTORY_LLM__TRIAGE_PROVIDER=bedrock" in env_text
    assert "FACTORY_LLM__ENGINEER_PROVIDER=claude" in env_text
    assert "sk-ant-super-secret-test-key" not in env_text

    tfvars_text = client.get("/api/config/export?format=tfvars").text
    assert 'llm_provider      = "bedrock"' in tfvars_text
    assert 'scm_platform      = "gitlab"' in tfvars_text

    # Compliance audit export returns policy, budget, projects, incidents, events
    audit = client.get("/api/audit/export").json()
    assert "policy" in audit and "budget" in audit and "events" in audit


def test_cloudwatch_and_azure_monitor_parsers() -> None:
    cw_payload = {
        "logGroup": "/aws/ecs/orders-api",
        "logStream": "ecs/orders/123",
        "logEvents": [
            {"message": "INFO healthcheck ok"},
            {"message": "ERROR Traceback...\nZeroDivisionError: division by zero"},
        ],
    }
    compressed = gzip.compress(json.dumps(cw_payload).encode("utf-8"))
    aws_event = {"awslogs": {"data": base64.b64encode(compressed).decode("ascii")}}
    cw_events = parse_cloudwatch_subscription_event(aws_event, project_id="orders-api", service_name="orders-api")
    assert len(cw_events) == 1
    assert cw_events[0].error_type == "ZeroDivisionError"

    azure_alert = {
        "schemaId": "azureMonitorCommonAlertSchema",
        "data": {
            "essentials": {
                "alertRule": "sf-payments-errors",
                "severity": "Sev2",
                "description": "Unhandled KeyError in PaymentProcessor",
            },
            "alertContext": {"condition": {"allOf": [{"metricName": "AppExceptions"}]}},
        },
    }
    az_events = parse_azure_monitor_alert(azure_alert, project_id="payments-gateway", service_name="payments-gateway")
    assert len(az_events) == 1
    assert az_events[0].error_type == "KeyError"


def test_llm_router_and_platform_factories_cover_all_providers() -> None:
    for provider in LLMProviderType:
        router = create_llm_router(LLMConfig(triage_provider=provider, engineer_provider=provider))
        assert router.triage_provider.provider_name == provider.value
        assert router.engineer_provider.provider_name == provider.value

    assert isinstance(create_platform_adapter(PlatformConfig(platform=PlatformType.LOCAL)), LocalPlatformAdapter)
    assert isinstance(
        create_platform_adapter(
            PlatformConfig(platform=PlatformType.ADO, ado_org_url="https://dev.azure.com/org", ado_project="p", ado_repo_id="r", ado_pat="x")
        ),
        AzureDevOpsAdapter,
    )
    assert isinstance(
        create_platform_adapter(
            PlatformConfig(platform=PlatformType.GITLAB, gitlab_project_id="grp/repo", gitlab_token="x")
        ),
        GitLabAdapter,
    )
