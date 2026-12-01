# Contributing to Software Factory

Thank you for your interest in contributing!

## Local Development Workflow
1. Fork and clone the repository.
2. Run `make setup` to install the Python virtual environment (`factory-core[dev]`) and Node.js dashboard dependencies.
3. Run `make test`, `make lint`, and `make build-web` before opening a Pull Request.
4. Ensure any new LLM, SCM, or Cloud State adapter implements the corresponding ABC in `factory-core/src/factory/` and includes unit/contract tests.

## Code Standards
- **Python:** Python 3.10+, strict type hints, Pydantic v2 models, `ruff` clean, `pytest` green.
- **TypeScript / React:** Strict TypeScript (`tsc` clean) and zero console errors in `dashboard/web`.
- **Terraform:** `>= 1.7`, least-privilege IAM/RBAC, zero hardcoded secrets.
