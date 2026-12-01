"""Integration tests for the Mission Control FastAPI Control Plane API."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.api.app import create_app  # noqa: E402
from factory.config import FactorySettings  # noqa: E402


def test_dashboard_api_overview_projects_and_kill_switch(tmp_path: Path) -> None:
    app = create_app(FactorySettings(state_db_path=tmp_path / "dash.db"))
    client = TestClient(app)

    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    projects = client.get("/api/projects").json()
    assert len(projects) >= 3
    assert any(p["id"] == "orders-api" for p in projects)

    # Test Pause / Resume emergency kill switch
    assert client.post("/api/control/pause").json()["global_paused"] is True
    assert client.get("/api/overview").json()["budget"]["global_paused"] is True
    assert client.post("/api/control/resume").json()["global_paused"] is False

    # Test updating a project's autonomy policy
    upd = client.patch("/api/projects/orders-api", json={"autonomy_level": "L3_AUTONOMOUS_CANARY"})
    assert upd.status_code == 200
    assert upd.json()["autonomy_level"] == "L3_AUTONOMOUS_CANARY"
