# Security Policy

## Reporting a Vulnerability
Please do **not** open public GitHub issues for security vulnerabilities. Report suspected security issues privately to the maintainers with reproduction details and affected component paths.

## Built-in Security Controls
- All runtime telemetry is passed through deterministic secret/PII redaction and prompt-injection neutralization (`factory-core/src/factory/security/scrubber.py`) before any LLM invocation.
- Monitor Agents operate strictly read-only on logs and never hold Git push or deployment credentials.
- Engineer Agents enforce protected branch blocks, forbidden path rules, and blast-radius limits (`factory-core/src/factory/security/guardrails.py`).
- Secrets configured via the Visual Setup Wizard are masked in API responses and excluded from `.env` / `terraform.tfvars` exports.
