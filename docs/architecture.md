# Enterprise Reference Architecture

![Enterprise Architecture Diagram](assets/enterprise-architecture-diagram.png)

## 1. Architectural Principles

1. **Deploy-Time Agent Attachment (Zero Orphan Services):** Every service deployed via Terraform automatically includes `aws-factory-agent` or `azure-factory-agent`, ensuring observability, triage, and remediation ship as an atomic unit with the application.
2. **Strict Control-Plane vs. Execution-Plane Separation:**
   - The **Monitor Agent** runs inside a lightweight serverless function (`AWS Lambda` / `Azure Function App`) with **read-only log permissions** and **create-work-item** scope. It can *never* edit code or run arbitrary shells.
   - The **Engineer Agent** executes inside an **ephemeral, sandboxed CI runner** (`Azure Pipelines` / `GitLab CI` / isolated container) with **branch-scoped push (`fix/*`)** and **create-PR** permissions only.
3. **Hexagonal Multi-Provider Design:** Every external dependency (`LLMProvider`, `PlatformAdapter`, `StateStore`, `TelemetryParser`) implements a strict Python abstract base class so organizations can mix clouds, SCMs, and models freely (e.g., AWS Lambda + AWS Bedrock triage + Azure DevOps Boards + Anthropic Claude engineering).

---

## 2. Closed-Loop Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant App as Target App (AWS/Azure)
    participant Mon as Monitor Agent (Lambda / Func)
    participant Guard as Scrubber & StateStore
    participant LLM as Multi-LLM Router
    participant SCM as ADO Boards / GitLab Issues
    participant Eng as Engineer Agent (CI Sandbox)
    participant UI as Mission Control Dashboard

    App->>Mon: Runtime Error / 5xx Log Burst
    Mon->>Guard: Scrub Secrets/PII + Neutralize Prompt Injection
    Mon->>Guard: Compute SHA-256 Fingerprint & Check Dedup
    alt Duplicate Active Incident
        Guard-->>Mon: Increment occurrence_count (no ticket spam)
    else New Incident
        Mon->>LLM: Triage Prompt (Untrusted Telemetry Tags)
        LLM-->>Mon: Structured TriageAnalysis JSON
        Mon->>SCM: Create Story / Issue + Evidence + Acceptance Criteria
        Mon-->>UI: SSE Event: story.created
        SCM->>Eng: Webhook / Pipeline Trigger (agent:ready)
        Eng->>Eng: Clone Repo & Checkout fix/<id>-<slug>
        loop Bounded Self-Healing (Max 3 Attempts)
            Eng->>LLM: Story + Code Context (+ prior test stderr)
            LLM-->>Eng: RemediationPlan + Patches + Regression Tests
            Eng->>Guard: BlastRadiusGuard (files/lines/forbidden paths)
            Eng->>Eng: Apply Patches & Run pytest / lint
        end
        alt Tests Passed
            Eng->>SCM: Commit + Open Linked PR/MR + Unified Diff
            Eng-->>UI: SSE Event: pr.opened
        else Retries Exhausted / Guardrail Violation
            Eng->>SCM: Mark needs-human + Diagnostic Comment
            Eng-->>UI: SSE Event: incident.escalated
        end
    end
```

---

## 3. Incident Lifecycle State Machine

![Autonomous Lifecycle Flow](assets/autonomous-lifecycle-flow.png)

```mermaid
stateDiagram-v2
    [*] --> detected: Error burst detected
    detected --> triaged: Story/Issue created
    triaged --> engineering: Webhook triggers CI runner (L2/L3)
    engineering --> verifying: Patches applied (passed BlastRadiusGuard)
    verifying --> engineering: Tests failed (attempt < max_retries)
    verifying --> needs_human: Retries exhausted or guardrail violation
    verifying --> pr_open: Tests green & PR/MR opened
    pr_open --> deployed: PR merged & pipeline deployed
    deployed --> verified: Post-deploy bake window healthy
    pr_open --> verified: Operator verify / L3 low-risk canary
    needs_human --> engineering: Operator retries after guidance
    detected --> dismissed: Operator dismissed
    triaged --> dismissed: Operator dismissed
```

---

## 4. Mission Control Control Plane (`dashboard/`)

- **FastAPI Backend (`dashboard/api/app.py`):**
  - Shares `factory-core` domain models and `StateStore`.
  - Streams live `LifecycleEvent` records over **Server-Sent Events (`GET /api/stream`)** so operators see every agent step with sub-second latency.
  - Exposes webhook receivers (`/api/webhooks/cloudwatch`, `/api/webhooks/azure-monitor`, `/api/telemetry`), runtime configuration endpoints (`/api/config`, `/api/config/export`), and compliance audit export (`/api/audit/export`).
- **Node.js / React Web App (`dashboard/web/`):**
  - Built with Vite + TypeScript + Lucide Icons.
  - Provides Kanban lifecycle tracking, Incident Inspector Drawer (scrubbed evidence, plan, pytest logs, syntax-colored diff), Live Agent Stream, Fleet & Provider controls, and the optional **Visual Walkthrough Setup Wizard**.
