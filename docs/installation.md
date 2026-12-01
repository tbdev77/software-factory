# Installation & Local Quickstart Guide

This guide covers setting up **Autonomous Agentic Software Factory** locally on macOS, Linux, or via Docker Compose—with **zero external cloud accounts or API keys required** to run the full end-to-end autonomous loop.

---

## 1. Prerequisites

| Tool | Minimum Version | Purpose |
| :--- | :--- | :--- |
| **Python** | `3.10+` (3.12 recommended) | Core engine (`factory-core`), serverless runtimes, FastAPI Control Plane |
| **Node.js & npm** | `Node 20+` | Mission Control Web Dashboard & Visual Setup Wizard (`dashboard/web`) |
| **Git** | `2.30+` | Ephemeral sandbox branching, patching, diff capture, and commits |
| **uv** *(optional)* | Latest | Ultra-fast Python virtualenv & package installation |
| **Terraform** *(cloud deploy only)* | `1.7+` | Deploying `aws-factory-agent` / `azure-factory-agent` modules |
| **Ollama / vLLM** *(optional)* | Latest | Running 100% air-gapped local coding LLMs |

---

## 2. Standard Local Installation (macOS / Linux)

```bash
cd softwarefactory

# 1. Create virtual environment and install factory-core + dev/test tools
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e "./factory-core[dev]"

# (Alternative without uv)
# python3 -m venv .venv
# .venv/bin/pip install -e "./factory-core[dev]"

# 2. Install & build the Node.js Mission Control Web UI
npm --prefix dashboard/web install
npm --prefix dashboard/web run build
```

### Verify Your Installation

```bash
# Run the full unit, security guardrail, API, and real Git/pytest E2E test suite
.venv/bin/pytest -v factory-core/tests
```

Expected output: All tests pass, including the live sandbox Git branch → code fix → `pytest` → unified diff → PR loop against `examples/buggy-orders-api`.

---

## 3. Running Mission Control Locally

### Option A: One-Command Launch (Recommended)
```bash
./scripts/run-local.sh
```
- **Control Plane API (FastAPI + SSE):** `http://127.0.0.1:8088` (OpenAPI docs at `/docs`)
- **Mission Control Web UI (Vite dev server):** `http://localhost:5188`
  - *(Note: Once `dashboard/web/dist` is built, FastAPI also serves the production UI directly at `http://127.0.0.1:8088`. Override defaults anytime via `API_PORT=9000 WEB_PORT=5200 ./scripts/run-local.sh`.)*

### Option B: CLI-Only Autonomous Demo (No Browser Needed)
```bash
.venv/bin/python -m factory.cli demo --root .
```

### Option C: Docker Compose (Including Optional Local Ollama LLM)
```bash
# Offline simulation mode
docker compose -f docker-compose.local.yml up

# With local Ollama container
docker compose -f docker-compose.local.yml --profile local-llm up
```

---

## 4. Connecting a 100% Local LLM (Ollama)

To run real LLM inference completely offline on your workstation:

```bash
# Install & pull local coding models in Ollama
ollama pull qwen2.5-coder:7b
ollama pull qwen2.5-coder:14b
```

Then either:
- Open **Mission Control → Setup Wizard → Step 3 (Multi-LLM Routing)** and select **Local LLM (Ollama/vLLM)**, OR
- Set environment variables before running `./scripts/run-local.sh`:
  ```bash
  export FACTORY_LLM__TRIAGE_PROVIDER=local
  export FACTORY_LLM__ENGINEER_PROVIDER=local
  export FACTORY_LLM__LOCAL_BASE_URL=http://localhost:11434/v1
  export FACTORY_LLM__LOCAL_TRIAGE_MODEL=qwen2.5-coder:7b
  export FACTORY_LLM__LOCAL_ENGINEER_MODEL=qwen2.5-coder:14b
  ```

---

## 5. Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `zsh: no matches found: factory-core[dev]` | Zsh interprets `[dev]` as a glob | Wrap in quotes: `pip install -e "./factory-core[dev]"` |
| `Live Stream` badge shows `Reconnecting` | FastAPI backend is not running on port `8088` | Start backend with `./scripts/run-local.sh` or check `http://127.0.0.1:8088/api/health` |
| `git commit` fails inside Engineer sandbox | Git binary missing in minimal container | Install `git` (`apt-get install git` / Xcode CLT) |
| Engineer Agent stops with `Escalated: Global kill switch is PAUSED` | Kill switch is toggled ON | Click **Resume Factory** in Mission Control or `POST /api/control/resume` |
