# Configuration Guide & Visual Setup Wizard

Software Factory supports two complementary ways to configure cloud targets, SCM platforms, LLM routing, and governance guardrails:

1. **Optional Visual Walkthrough Setup Wizard** *(zero manual file editing — built into Mission Control)*
2. **Environment Variables / `.env` / `terraform.tfvars`** *(GitOps & CI/CD friendly)*

---

## 1. Visual Walkthrough Setup Wizard (Optional UI Feature)

![Visual Setup Wizard](assets/visual-setup-wizard-live.png)

When launching Mission Control for the first time, a dismissible banner offers the **5-Step Visual Setup Wizard** (also accessible anytime via the **Setup Wizard** button in the top navigation bar):

1. **Step 1 — Cloud & App:** Choose `Local Sandbox`, `AWS`, or `Azure`, and define your primary project ID, display name, environment, and verification test command (e.g., `pytest -q`).
2. **Step 2 — SCM & Boards:** Select `Local Git`, `Azure DevOps (ADO)`, or `GitLab`, specify your protected default branch (`main`), and optionally enter organization/project URLs and access tokens.
3. **Step 3 — Multi-LLM Routing:** Independently assign providers to:
   - **Monitor & Triage Agent** (fast, cost-efficient model for log analysis and story generation)
   - **Autonomous Engineer Agent** (frontier coding model for repo analysis, patching, and test writing)
   - Supports **Anthropic Claude**, **OpenAI Codex**, **Azure AI Foundry**, **AWS Bedrock**, **Local LLM (Ollama/vLLM)**, and **Offline Simulator (Mock)**.
4. **Step 4 — Security & Governance Guardrails:** Pick your Autonomy Level (`L1`, `L2`, `L3`) and tune circuit-breaker caps (max retries, max files changed, daily token budget, daily USD spend cap).
5. **Step 5 — Export & Apply:**
   - Click **Save & Apply Live** to persist settings to `.factory_data/config.json` and hot-reload the active orchestrator immediately.
   - Click **Copy** or **Download** to export ready-to-use **`terraform.tfvars`** or **`.env`** files (secrets are intentionally omitted from exports so you never accidentally commit credentials).

> **Secret Masking:** Any API key or PAT saved through the wizard is returned masked (`••••••••`) on subsequent `GET /api/config` calls and preserved automatically unless overwritten.

---

## 2. Autonomy Levels (`FACTORY_AUTONOMY_LEVEL`)

| Level | Mode | Behavior | Recommended Use |
| :--- | :--- | :--- | :--- |
| **`L1_ADVISORY`** | Advisory Only | Scans logs, scrubs PII, deduplicates, analyzes root cause, and opens an ADO Story / GitLab Issue. **Does not modify code.** | First 2 weeks of onboarding a production service |
| **`L2_PR_GATED`** *(Default)* | PR-Gated Engineering | Full closed loop through isolated branch creation, code fix, regression tests, `pytest`/CI verification, and linked PR/MR. **Human approves merge.** | Enterprise production standard |
| **`L3_AUTONOMOUS_CANARY`** | Autonomous Canary | Auto-verifies low-risk fixes that pass all CI gates and blast-radius policies. Escalates medium/high risk changes to humans. | Staging environments & low-risk internal microservices |

---

## 3. Complete Environment Variable Reference

All settings use the `FACTORY_` prefix with `__` separating nested sections (see [`.env.example`](../.env.example)):

### Core & Runtime
| Variable | Default | Description |
| :--- | :--- | :--- |
| `FACTORY_ENVIRONMENT` | `local` | `local` \| `staging` \| `production` |
| `FACTORY_CLOUD_PROVIDER` | `local` | `local` \| `aws` \| `azure` |
| `FACTORY_AUTONOMY_LEVEL` | `L2_PR_GATED` | `L1_ADVISORY` \| `L2_PR_GATED` \| `L3_AUTONOMOUS_CANARY` |
| `FACTORY_STATE_DB_PATH` | `.factory_data/factory.db` | Local SQLite database path |
| `FACTORY_DASHBOARD_API_URL` | `http://127.0.0.1:8088` | Control Plane endpoint for remote agents |

### Multi-LLM Routing (`FACTORY_LLM__*`)
| Variable | Default | Description |
| :--- | :--- | :--- |
| `FACTORY_LLM__TRIAGE_PROVIDER` | `mock` | `mock` \| `claude` \| `codex` \| `foundry` \| `bedrock` \| `local` |
| `FACTORY_LLM__ENGINEER_PROVIDER` | `mock` | `mock` \| `claude` \| `codex` \| `foundry` \| `bedrock` \| `local` |
| `FACTORY_LLM__CLAUDE_TRIAGE_MODEL` | `claude-haiku-4-5` | Anthropic model for Monitor/Triage |
| `FACTORY_LLM__CLAUDE_ENGINEER_MODEL` | `claude-sonnet-4-5` | Anthropic model for Engineer Agent |
| `FACTORY_LLM__CODEX_ENGINEER_MODEL` | `codex-mini-latest` | OpenAI/Codex model for Engineer Agent |
| `FACTORY_LLM__FOUNDRY_ENDPOINT` | *(empty)* | Azure AI Foundry endpoint URL |
| `FACTORY_LLM__BEDROCK_REGION` | `us-east-1` | AWS Bedrock region |
| `FACTORY_LLM__LOCAL_BASE_URL` | `http://localhost:11434/v1` | Ollama / vLLM OpenAI-compatible base URL |

### Guardrails & Circuit Breakers (`FACTORY_GUARDRAILS__*`)
| Variable | Default | Description |
| :--- | :--- | :--- |
| `FACTORY_GUARDRAILS__MAX_RETRIES` | `3` | Max Engineer Agent self-healing test iterations before escalating to human |
| `FACTORY_GUARDRAILS__COOLDOWN_MINUTES` | `60` | Minimum interval before re-remediating the same fingerprint |
| `FACTORY_GUARDRAILS__MAX_FILES_CHANGED` | `10` | Blast-radius cap on files modified in a single PR |
| `FACTORY_GUARDRAILS__MAX_LINES_CHANGED` | `400` | Blast-radius cap on total line delta |
| `FACTORY_GUARDRAILS__DAILY_TOKEN_BUDGET` | `500000` | Global daily LLM token ceiling |
| `FACTORY_GUARDRAILS__DAILY_COST_CAP_USD` | `25.0` | Global daily estimated USD spend ceiling |
