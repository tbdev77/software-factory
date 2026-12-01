# LLM, SCM & Cloud Provider Configuration Guide

Software Factory separates every integration behind typed interfaces so you can mix providers per role and switch them without modifying a single line of code.

---

## 1. Multi-LLM Providers (Per-Role Routing)

You can assign different providers to **Triage** (`FACTORY_LLM__TRIAGE_PROVIDER`) and **Engineering** (`FACTORY_LLM__ENGINEER_PROVIDER`) — for example, **AWS Bedrock Haiku** for sub-second log triage and **Anthropic Claude Sonnet** or **OpenAI Codex** for deep multi-file code fixes.

### Anthropic Claude
```bash
export FACTORY_LLM__TRIAGE_PROVIDER=claude
export FACTORY_LLM__ENGINEER_PROVIDER=claude
export FACTORY_LLM__ANTHROPIC_API_KEY="sk-ant-..."
export FACTORY_LLM__CLAUDE_TRIAGE_MODEL="claude-haiku-4-5"
export FACTORY_LLM__CLAUDE_ENGINEER_MODEL="claude-sonnet-4-5"
```

### OpenAI / Codex
```bash
export FACTORY_LLM__TRIAGE_PROVIDER=codex
export FACTORY_LLM__ENGINEER_PROVIDER=codex
export FACTORY_LLM__OPENAI_API_KEY="sk-..."
export FACTORY_LLM__CODEX_TRIAGE_MODEL="gpt-4.1-mini"
export FACTORY_LLM__CODEX_ENGINEER_MODEL="codex-mini-latest"
```

### Azure AI Foundry (Enterprise Private Azure OpenAI)
```bash
export FACTORY_LLM__TRIAGE_PROVIDER=foundry
export FACTORY_LLM__ENGINEER_PROVIDER=foundry
export FACTORY_LLM__FOUNDRY_ENDPOINT="https://<your-resource>.openai.azure.com"
export FACTORY_LLM__FOUNDRY_API_KEY="<key-from-key-vault>"
export FACTORY_LLM__FOUNDRY_TRIAGE_DEPLOYMENT="gpt-4o-mini"
export FACTORY_LLM__FOUNDRY_ENGINEER_DEPLOYMENT="gpt-4o"
```

### AWS Bedrock (In-VPC Converse API via IAM Role)
```bash
pip install -e "./factory-core[aws]"
export FACTORY_LLM__TRIAGE_PROVIDER=bedrock
export FACTORY_LLM__ENGINEER_PROVIDER=bedrock
export FACTORY_LLM__BEDROCK_REGION="us-east-1"
export FACTORY_LLM__BEDROCK_TRIAGE_MODEL="anthropic.claude-3-5-haiku-20241022-v1:0"
export FACTORY_LLM__BEDROCK_ENGINEER_MODEL="anthropic.claude-3-7-sonnet-20250219-v1:0"
```

### Local / Self-Hosted LLM (Ollama, vLLM, LM Studio)
```bash
export FACTORY_LLM__TRIAGE_PROVIDER=local
export FACTORY_LLM__ENGINEER_PROVIDER=local
export FACTORY_LLM__LOCAL_BASE_URL="http://localhost:11434/v1"
export FACTORY_LLM__LOCAL_API_KEY="ollama"
export FACTORY_LLM__LOCAL_TRIAGE_MODEL="qwen2.5-coder:7b"
export FACTORY_LLM__LOCAL_ENGINEER_MODEL="qwen2.5-coder:14b"
```

---

## 2. SCM & Work Tracking Adapters

### Azure DevOps (Boards + Repos + Pipelines)
Required PAT scopes: `Work Items (Read & Write)`, `Code (Read & Write)`, `Pull Request Threads (Read & Write)`.
```bash
export FACTORY_PLATFORM__PLATFORM=ado
export FACTORY_PLATFORM__ADO_ORG_URL="https://dev.azure.com/<your-org>"
export FACTORY_PLATFORM__ADO_PROJECT="<your-project>"
export FACTORY_PLATFORM__ADO_REPO_ID="<repo-name-or-guid>"
export FACTORY_PLATFORM__ADO_PAT="<pat-from-key-vault>"
export FACTORY_PLATFORM__ADO_WORK_ITEM_TYPE="User Story" # or "Bug"
```

### GitLab (Issues + Merge Requests + CI/CD)
Required Token scopes: `api`, `write_repository`.
```bash
export FACTORY_PLATFORM__PLATFORM=gitlab
export FACTORY_PLATFORM__GITLAB_URL="https://gitlab.com" # or self-hosted GitLab URL
export FACTORY_PLATFORM__GITLAB_PROJECT_ID="<group/project-or-numeric-id>"
export FACTORY_PLATFORM__GITLAB_TOKEN="<glpat-from-secrets-manager>"
```

### Local Git Mode (Zero External Dependencies)
```bash
export FACTORY_PLATFORM__PLATFORM=local
```
Creates real isolated Git branches (`fix/*`), commits, and unified diffs locally while tracking Stories & PRs inside Mission Control's SQLite database.
