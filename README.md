# Autonomous Agentic Software Factory

[![CI](https://github.com/tbdev77/software-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/tbdev77/software-factory/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Node 20+](https://img.shields.io/badge/node-20%2B-339933.svg)](https://nodejs.org/)

> **Enterprise, Multi-Cloud, Multi-LLM Autonomous Software Lifecycle Platform** — from Terraform deployment and runtime log monitoring to automated ADO/GitLab stories, sandboxed code fixes, regression tests, Pull Requests, and a real-time **Mission Control Web Dashboard**.

![Enterprise Reference Architecture](docs/assets/enterprise-architecture-diagram.png)

---

## Why Software Factory?

Traditional CI/CD automates *build and deploy*, leaving incident detection, root-cause triage, ticket writing, branching, patching, and PR preparation to manual on-call effort. **Software Factory** closes the loop with production DevSecOps guardrails:

1. **Deploy-Time Agent Attachment (`terraform/modules/`):** Deploying any service via Terraform automatically provisions its paired **Monitor Agent** (`AWS Lambda` or `Azure Function App`) wired to CloudWatch Logs or Azure Log Analytics.
2. **Scrub, Fingerprint & Deduplicate (`factory-core/src/factory/security/`):** Runtime errors pass through deterministic secret/PII scrubbing, log prompt-injection neutralization, and normalized SHA-256 stack-trace fingerprinting.
3. **Structured Backlog Generation (`triage_agent.py`):** Actionable incidents automatically generate documented **Azure DevOps User Stories/Bugs** or **GitLab Issues** with root-cause hypotheses and acceptance criteria.
4. **Autonomous Sandboxed Engineering (`engineer_agent.py`):** An ephemeral CI runner checks out `fix/<id>-<slug>`, generates code fixes + regression tests using your configured LLM, enforces blast-radius guardrails, runs `pytest`/lint in a bounded self-healing loop, and opens a linked **PR/MR**.
5. **Real-Time Mission Control & Optional Visual Setup (`dashboard/`):** Monitor every incident live via SSE in a Python FastAPI + Node.js/React web app, complete with diff/test inspection, cost circuit breakers, an emergency kill switch, and an optional **5-Step Visual Setup Wizard**.

---

## Visual Showcase

### Mission Control — Live Lifecycle Kanban Board
![Mission Control Dashboard](docs/assets/mission-control-dashboard.png)

### Autonomous Incident Inspector (Scrubbed Telemetry, Green `pytest` & Unified Git Diff)
![Incident Inspector Diff](docs/assets/incident-inspector-diff.png)

### Live Agent Execution Stream & Managed Multi-Cloud Fleet
![Live Agent Stream](docs/assets/live-agent-stream.png)

![Managed Fleet & Providers](docs/assets/managed-fleet-providers.png)

### 6-Stage Closed-Loop Lifecycle
![Autonomous Lifecycle Flow](docs/assets/autonomous-lifecycle-flow.png)

### Optional Visual Walkthrough Setup Wizard (Zero Config Editing)
![Visual Setup Wizard](docs/assets/visual-setup-wizard-live.png)

![Visual Setup Wizard Export](docs/assets/visual-setup-wizard-export.png)

---

## Supported Enterprise Stack Matrix

| Layer | Supported Providers |
| :--- | :--- |
| **Cloud & IaC** | **AWS** (Lambda, CloudWatch Logs, DynamoDB, Secrets Manager) • **Azure** (Function App, Log Analytics Alerts, Table Storage, Managed Identity) • **Local Sandbox** |
| **LLM / Coding Backends** | **Anthropic Claude** • **OpenAI Codex** • **Azure AI Foundry** • **AWS Bedrock** • **Local LLM (Ollama / vLLM)** • **Offline Simulator** |
| **SCM & Work Tracking** | **Azure DevOps** (Boards, Repos, Pipelines) • **GitLab** (Issues, MRs, GitLab CI) • **Local Git** |
| **Mission Control UI** | **Python 3.12 FastAPI** (REST + SSE) + **Node.js 20+ React / Vite / TypeScript** |

---

## 60-Second Local Quickstart (No Cloud Keys Required)

```bash
# 1. Install Python & Node.js dependencies
make setup

# 2. Run all unit, security guardrail, API, and real Git/pytest E2E tests
make test

# 3. Launch Mission Control API + Web UI locally
./scripts/run-local.sh
```

Open **http://localhost:5188** (or **http://127.0.0.1:8088** for the built production bundle):
- Click **Run Autonomous Loop** to inject a real runtime bug into `examples/buggy-orders-api` and watch the incident glide live through `Detected → Triaged → Engineering & Tests → PR Open`, then inspect the scrubbed stack trace, `pytest` results, and syntax-colored Git diff.
- Click **Setup Wizard** in the topbar to walk through the optional visual configurator and export `terraform.tfvars` or `.env`.

---

## Documentation Index

| Document | Contents |
| :--- | :--- |
| **[Installation & Local Quickstart](docs/installation.md)** | Prerequisites, Python/Node setup, Docker Compose, Ollama local LLM, troubleshooting |
| **[Configuration & Visual Setup Wizard](docs/configuration.md)** | 5-step Setup Wizard walkthrough, Autonomy Levels (`L1`/`L2`/`L3`), full env var reference |
| **[Enterprise Reference Architecture](docs/architecture.md)** | System diagrams, closed-loop sequence diagram, state machine, Mission Control internals |
| **[Security & Governance Model](docs/security-model.md)** | Prompt-injection defense, PII scrubbing, blast-radius policies, least-privilege IAM, audit export |
| **[LLM & SCM Provider Guides](docs/providers.md)** | Configuring Claude, Codex, Azure AI Foundry, AWS Bedrock, Ollama/vLLM, ADO, and GitLab |
| **[Cloud Deployment (AWS & Azure)](docs/deployment-cloud.md)** | Terraform module usage, Lambda/Function App deployment, ADO & GitLab webhook wiring |

---

## Project Status (v0.1) & Roadmap

**Verified & working locally today (`v0.1.0`):**
- Full local closed loop: secret/PII scrubbing, log prompt-injection neutralization, SHA-256 deduplication, isolated Git sandbox branching, code/test patching, real `pytest` self-healing loop, unified diff capture, and SQLite state persistence.
- Real Mission Control web app (FastAPI + live SSE + React/Vite) with the optional 5-step Visual Setup Wizard (masked secret storage + `.env` / `terraform.tfvars` export) and JSON audit export.
- Real REST/SDK adapters for Claude, Codex, Azure AI Foundry, AWS Bedrock, Ollama/vLLM, Azure DevOps, and GitLab, plus reusable AWS & Azure Terraform modules and CI/CD templates.
- Out-of-the-box offline demo defaults to `MockCodingLLMProvider` so anyone can run the loop with zero API keys; switch to any live or local LLM via the Setup Wizard or environment variables.

**Planned for `v0.2`:**
- Remote `git push` + automated PR creation verification in live ADO / GitLab pipelines.
- Multi-turn agentic code navigation (`ripgrep` / targeted edits / Claude Code & Codex CLI runner delegation) for large enterprise monorepos.
- Mission Control SSO/OIDC authentication (Entra ID / Okta) and Redis-backed SSE scaling for multi-replica deployments.
- Live AWS & Azure Terraform integration test suite.

---

## License

Licensed under the [Apache License 2.0](LICENSE).
