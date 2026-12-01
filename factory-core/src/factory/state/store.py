"""Persistent state & deduplication stores (SQLite local, DynamoDB AWS, Table Storage Azure)."""

from __future__ import annotations

import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from factory.config import GuardrailPolicy
from factory.models.domain import (
    BudgetSnapshot,
    Incident,
    IncidentStatus,
    LifecycleEvent,
    ProjectRegistration,
)


def _today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class StateStore(ABC):
    """Abstract interface for incident state, deduplication, audit events, and budget tracking."""

    @abstractmethod
    def save_incident(self, incident: Incident) -> Incident: ...

    @abstractmethod
    def get_incident(self, incident_id: str) -> Incident | None: ...

    @abstractmethod
    def find_active_by_fingerprint(self, project_id: str, fingerprint: str) -> Incident | None: ...

    @abstractmethod
    def list_incidents(self, project_id: str | None = None, limit: int = 100) -> list[Incident]: ...

    @abstractmethod
    def record_event(self, event: LifecycleEvent) -> LifecycleEvent: ...

    @abstractmethod
    def list_events(self, incident_id: str | None = None, limit: int = 100) -> list[LifecycleEvent]: ...

    @abstractmethod
    def upsert_project(self, project: ProjectRegistration) -> ProjectRegistration: ...

    @abstractmethod
    def get_project(self, project_id: str) -> ProjectRegistration | None: ...

    @abstractmethod
    def list_projects(self) -> list[ProjectRegistration]: ...

    @abstractmethod
    def add_usage(self, tokens: int, cost_usd: float) -> BudgetSnapshot: ...

    @abstractmethod
    def get_budget_snapshot(self, policy: GuardrailPolicy | None = None) -> BudgetSnapshot: ...

    @abstractmethod
    def set_global_paused(self, paused: bool) -> bool: ...

    @abstractmethod
    def is_global_paused(self) -> bool: ...


class SQLiteStateStore(StateStore):
    """Thread-safe local SQLite state store used for local runs, testing, and Mission Control."""

    CLOSED_STATUSES = {IncidentStatus.VERIFIED.value, IncidentStatus.DISMISSED.value}

    def __init__(self, db_path: str | Path = ".factory_data/factory.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_incidents_fp
                    ON incidents (project_id, fingerprint, status);

                CREATE TABLE IF NOT EXISTS lifecycle_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT NOT NULL,
                    incident_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_incident
                    ON lifecycle_events (incident_id, seq DESC);

                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    data TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS daily_budget (
                    date TEXT PRIMARY KEY,
                    tokens_used INTEGER NOT NULL DEFAULT 0,
                    cost_usd REAL NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS control_flags (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def save_incident(self, incident: Incident) -> Incident:
        incident.updated_at = datetime.now(timezone.utc)
        payload = incident.model_dump_json()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO incidents (id, project_id, fingerprint, status, updated_at, data)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status,
                    updated_at=excluded.updated_at,
                    data=excluded.data
                """,
                (
                    incident.id,
                    incident.project_id,
                    incident.fingerprint,
                    incident.status.value,
                    incident.updated_at.isoformat(),
                    payload,
                ),
            )
        return incident

    def get_incident(self, incident_id: str) -> Incident | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT data FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            return Incident.model_validate_json(row["data"]) if row else None

    def find_active_by_fingerprint(self, project_id: str, fingerprint: str) -> Incident | None:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT status, data FROM incidents
                WHERE project_id = ? AND fingerprint = ?
                ORDER BY updated_at DESC
                """,
                (project_id, fingerprint),
            ).fetchall()
            for row in rows:
                if row["status"] not in self.CLOSED_STATUSES:
                    return Incident.model_validate_json(row["data"])
            return None

    def list_incidents(self, project_id: str | None = None, limit: int = 100) -> list[Incident]:
        with self._lock, self._connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT data FROM incidents WHERE project_id = ? ORDER BY updated_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT data FROM incidents ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [Incident.model_validate_json(r["data"]) for r in rows]

    def record_event(self, event: LifecycleEvent) -> LifecycleEvent:
        payload = event.model_dump_json()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO lifecycle_events (id, incident_id, project_id, timestamp, data)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event.id, event.incident_id, event.project_id, event.timestamp.isoformat(), payload),
            )
        return event

    def list_events(self, incident_id: str | None = None, limit: int = 100) -> list[LifecycleEvent]:
        with self._lock, self._connect() as conn:
            if incident_id:
                rows = conn.execute(
                    "SELECT data FROM lifecycle_events WHERE incident_id = ? ORDER BY seq DESC LIMIT ?",
                    (incident_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT data FROM lifecycle_events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [LifecycleEvent.model_validate_json(r["data"]) for r in rows]

    def upsert_project(self, project: ProjectRegistration) -> ProjectRegistration:
        payload = project.model_dump_json()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (id, updated_at, data)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, data=excluded.data
                """,
                (project.id, now, payload),
            )
        return project

    def get_project(self, project_id: str) -> ProjectRegistration | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT data FROM projects WHERE id = ?", (project_id,)).fetchone()
            return ProjectRegistration.model_validate_json(row["data"]) if row else None

    def list_projects(self) -> list[ProjectRegistration]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT data FROM projects ORDER BY updated_at DESC").fetchall()
            return [ProjectRegistration.model_validate_json(r["data"]) for r in rows]

    def add_usage(self, tokens: int, cost_usd: float) -> BudgetSnapshot:
        today = _today_str()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_budget (date, tokens_used, cost_usd)
                VALUES (?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    tokens_used = tokens_used + excluded.tokens_used,
                    cost_usd = cost_usd + excluded.cost_usd
                """,
                (today, max(0, tokens), max(0.0, cost_usd)),
            )
        return self.get_budget_snapshot()

    def get_budget_snapshot(self, policy: GuardrailPolicy | None = None) -> BudgetSnapshot:
        today = _today_str()
        pol = policy or GuardrailPolicy()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT tokens_used, cost_usd FROM daily_budget WHERE date = ?", (today,)
            ).fetchone()
            tokens_used = int(row["tokens_used"]) if row else 0
            cost_usd = float(row["cost_usd"]) if row else 0.0
        return BudgetSnapshot(
            date=today,
            tokens_used=tokens_used,
            daily_token_budget=pol.daily_token_budget,
            cost_usd=round(cost_usd, 6),
            daily_cost_cap_usd=pol.daily_cost_cap_usd,
            global_paused=self.is_global_paused(),
        )

    def set_global_paused(self, paused: bool) -> bool:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO control_flags (key, value) VALUES ('global_paused', ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value
                """,
                ("true" if paused else "false",),
            )
        return paused

    def is_global_paused(self) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM control_flags WHERE key = 'global_paused'"
            ).fetchone()
            return bool(row and row["value"] == "true")


class DynamoDBStateStore(StateStore):
    """AWS DynamoDB state store adapter (uses boto3 when deployed to AWS Lambda)."""

    def __init__(self, table_name: str, region: str = "us-east-1") -> None:
        self.table_name = table_name
        self.region = region
        self._table: Any = None

    def _get_table(self) -> Any:
        if self._table is None:
            import boto3  # type: ignore[import-untyped]

            self._table = boto3.resource("dynamodb", region_name=self.region).Table(self.table_name)
        return self._table

    def save_incident(self, incident: Incident) -> Incident:
        incident.updated_at = datetime.now(timezone.utc)
        self._get_table().put_item(
            Item={
                "pk": f"INCIDENT#{incident.id}",
                "sk": f"PROJECT#{incident.project_id}",
                "fingerprint": incident.fingerprint,
                "status": incident.status.value,
                "data": incident.model_dump_json(),
            }
        )
        return incident

    def get_incident(self, incident_id: str) -> Incident | None:
        resp = self._get_table().query(
            KeyConditionExpression="pk = :pk",
            ExpressionAttributeValues={":pk": f"INCIDENT#{incident_id}"},
        )
        items = resp.get("Items", [])
        return Incident.model_validate_json(items[0]["data"]) if items else None

    def find_active_by_fingerprint(self, project_id: str, fingerprint: str) -> Incident | None:
        for inc in self.list_incidents(project_id=project_id):
            if inc.fingerprint == fingerprint and inc.status not in (
                IncidentStatus.VERIFIED,
                IncidentStatus.DISMISSED,
            ):
                return inc
        return None

    def list_incidents(self, project_id: str | None = None, limit: int = 100) -> list[Incident]:
        resp = self._get_table().scan(Limit=limit)
        out: list[Incident] = []
        for item in resp.get("Items", []):
            if str(item.get("pk", "")).startswith("INCIDENT#"):
                inc = Incident.model_validate_json(item["data"])
                if project_id is None or inc.project_id == project_id:
                    out.append(inc)
        return sorted(out, key=lambda i: i.updated_at, reverse=True)

    def record_event(self, event: LifecycleEvent) -> LifecycleEvent:
        self._get_table().put_item(
            Item={
                "pk": f"EVENT#{event.timestamp.isoformat()}#{event.id}",
                "sk": f"INCIDENT#{event.incident_id}",
                "data": event.model_dump_json(),
            }
        )
        return event

    def list_events(self, incident_id: str | None = None, limit: int = 100) -> list[LifecycleEvent]:
        resp = self._get_table().scan(Limit=limit)
        events = [
            LifecycleEvent.model_validate_json(i["data"])
            for i in resp.get("Items", [])
            if str(i.get("pk", "")).startswith("EVENT#")
        ]
        if incident_id:
            events = [e for e in events if e.incident_id == incident_id]
        return sorted(events, key=lambda e: e.timestamp, reverse=True)[:limit]

    def upsert_project(self, project: ProjectRegistration) -> ProjectRegistration:
        self._get_table().put_item(
            Item={"pk": f"PROJECT#{project.id}", "sk": "META", "data": project.model_dump_json()}
        )
        return project

    def get_project(self, project_id: str) -> ProjectRegistration | None:
        resp = self._get_table().get_item(Key={"pk": f"PROJECT#{project_id}", "sk": "META"})
        item = resp.get("Item")
        return ProjectRegistration.model_validate_json(item["data"]) if item else None

    def list_projects(self) -> list[ProjectRegistration]:
        resp = self._get_table().scan()
        return [
            ProjectRegistration.model_validate_json(i["data"])
            for i in resp.get("Items", [])
            if str(i.get("pk", "")).startswith("PROJECT#")
        ]

    def add_usage(self, tokens: int, cost_usd: float) -> BudgetSnapshot:
        snap = self.get_budget_snapshot()
        snap.tokens_used += max(0, tokens)
        snap.cost_usd = round(snap.cost_usd + max(0.0, cost_usd), 6)
        self._get_table().put_item(
            Item={"pk": f"BUDGET#{snap.date}", "sk": "TOTAL", "data": json.dumps(snap.model_dump())}
        )
        return snap

    def get_budget_snapshot(self, policy: GuardrailPolicy | None = None) -> BudgetSnapshot:
        pol = policy or GuardrailPolicy()
        today = _today_str()
        resp = self._get_table().get_item(Key={"pk": f"BUDGET#{today}", "sk": "TOTAL"})
        item = resp.get("Item")
        if item:
            data = json.loads(item["data"])
            return BudgetSnapshot(**data, global_paused=self.is_global_paused())
        return BudgetSnapshot(
            date=today,
            daily_token_budget=pol.daily_token_budget,
            daily_cost_cap_usd=pol.daily_cost_cap_usd,
            global_paused=self.is_global_paused(),
        )

    def set_global_paused(self, paused: bool) -> bool:
        self._get_table().put_item(
            Item={"pk": "CONTROL#global_paused", "sk": "FLAG", "value": "true" if paused else "false"}
        )
        return paused

    def is_global_paused(self) -> bool:
        resp = self._get_table().get_item(Key={"pk": "CONTROL#global_paused", "sk": "FLAG"})
        item = resp.get("Item")
        return bool(item and item.get("value") == "true")


class AzureTableStateStore(StateStore):
    """Azure Table Storage state store adapter (uses azure-data-tables when deployed to Azure)."""

    def __init__(self, connection_string: str, table_name: str = "factorystate") -> None:
        self.connection_string = connection_string
        self.table_name = table_name
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            from azure.data.tables import TableServiceClient  # type: ignore[import-untyped]

            service = TableServiceClient.from_connection_string(self.connection_string)
            self._client = service.create_table_if_not_exists(self.table_name)
        return self._client

    def save_incident(self, incident: Incident) -> Incident:
        incident.updated_at = datetime.now(timezone.utc)
        self._get_client().upsert_entity(
            {
                "PartitionKey": f"INCIDENT#{incident.project_id}",
                "RowKey": incident.id,
                "fingerprint": incident.fingerprint,
                "status": incident.status.value,
                "data": incident.model_dump_json(),
            }
        )
        return incident

    def get_incident(self, incident_id: str) -> Incident | None:
        entities = self._get_client().query_entities(f"RowKey eq '{incident_id}'")
        for ent in entities:
            if str(ent.get("PartitionKey", "")).startswith("INCIDENT#"):
                return Incident.model_validate_json(ent["data"])
        return None

    def find_active_by_fingerprint(self, project_id: str, fingerprint: str) -> Incident | None:
        for inc in self.list_incidents(project_id=project_id):
            if inc.fingerprint == fingerprint and inc.status not in (
                IncidentStatus.VERIFIED,
                IncidentStatus.DISMISSED,
            ):
                return inc
        return None

    def list_incidents(self, project_id: str | None = None, limit: int = 100) -> list[Incident]:
        query = (
            f"PartitionKey eq 'INCIDENT#{project_id}'"
            if project_id
            else "PartitionKey ge 'INCIDENT#' and PartitionKey lt 'INCIDENT$'"
        )
        out = [Incident.model_validate_json(e["data"]) for e in self._get_client().query_entities(query)]
        return sorted(out, key=lambda i: i.updated_at, reverse=True)[:limit]

    def record_event(self, event: LifecycleEvent) -> LifecycleEvent:
        self._get_client().upsert_entity(
            {
                "PartitionKey": "EVENT",
                "RowKey": f"{event.timestamp.isoformat()}_{event.id}",
                "incident_id": event.incident_id,
                "data": event.model_dump_json(),
            }
        )
        return event

    def list_events(self, incident_id: str | None = None, limit: int = 100) -> list[LifecycleEvent]:
        entities = self._get_client().query_entities("PartitionKey eq 'EVENT'")
        events = [LifecycleEvent.model_validate_json(e["data"]) for e in entities]
        if incident_id:
            events = [e for e in events if e.incident_id == incident_id]
        return sorted(events, key=lambda e: e.timestamp, reverse=True)[:limit]

    def upsert_project(self, project: ProjectRegistration) -> ProjectRegistration:
        self._get_client().upsert_entity(
            {"PartitionKey": "PROJECT", "RowKey": project.id, "data": project.model_dump_json()}
        )
        return project

    def get_project(self, project_id: str) -> ProjectRegistration | None:
        try:
            ent = self._get_client().get_entity("PROJECT", project_id)
            return ProjectRegistration.model_validate_json(ent["data"])
        except Exception:
            return None

    def list_projects(self) -> list[ProjectRegistration]:
        entities = self._get_client().query_entities("PartitionKey eq 'PROJECT'")
        return [ProjectRegistration.model_validate_json(e["data"]) for e in entities]

    def add_usage(self, tokens: int, cost_usd: float) -> BudgetSnapshot:
        snap = self.get_budget_snapshot()
        snap.tokens_used += max(0, tokens)
        snap.cost_usd = round(snap.cost_usd + max(0.0, cost_usd), 6)
        self._get_client().upsert_entity(
            {"PartitionKey": "BUDGET", "RowKey": snap.date, "data": json.dumps(snap.model_dump())}
        )
        return snap

    def get_budget_snapshot(self, policy: GuardrailPolicy | None = None) -> BudgetSnapshot:
        pol = policy or GuardrailPolicy()
        today = _today_str()
        try:
            ent = self._get_client().get_entity("BUDGET", today)
            data = json.loads(ent["data"])
            return BudgetSnapshot(**data, global_paused=self.is_global_paused())
        except Exception:
            return BudgetSnapshot(
                date=today,
                daily_token_budget=pol.daily_token_budget,
                daily_cost_cap_usd=pol.daily_cost_cap_usd,
                global_paused=self.is_global_paused(),
            )

    def set_global_paused(self, paused: bool) -> bool:
        self._get_client().upsert_entity(
            {"PartitionKey": "CONTROL", "RowKey": "global_paused", "value": "true" if paused else "false"}
        )
        return paused

    def is_global_paused(self) -> bool:
        try:
            ent = self._get_client().get_entity("CONTROL", "global_paused")
            return ent.get("value") == "true"
        except Exception:
            return False
