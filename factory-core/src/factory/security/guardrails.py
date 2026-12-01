"""Blast-radius, branch protection, and budget circuit-breaker guardrails."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from factory.config import GuardrailPolicy
from factory.models.domain import BudgetSnapshot, FilePatch


@dataclass
class GuardrailCheckResult:
    allowed: bool
    violations: list[str]


class BlastRadiusGuard:
    """Enforces safe code-change boundaries before committing or opening PRs."""

    def __init__(self, policy: GuardrailPolicy) -> None:
        self.policy = policy

    def check_branch(self, branch_name: str, default_branch: str = "main") -> GuardrailCheckResult:
        violations: list[str] = []
        if branch_name in (default_branch, "main", "master", "production"):
            violations.append(f"Direct push to protected branch '{branch_name}' is forbidden.")
        if not any(branch_name.startswith(prefix) for prefix in self.policy.allowed_branch_prefixes):
            violations.append(
                f"Branch '{branch_name}' must start with one of {self.policy.allowed_branch_prefixes}."
            )
        return GuardrailCheckResult(allowed=not violations, violations=violations)

    def check_patches(
        self,
        patches: list[FilePatch],
        existing_contents: dict[str, str] | None = None,
    ) -> GuardrailCheckResult:
        violations: list[str] = []
        existing = existing_contents or {}

        if not patches:
            violations.append("Remediation plan produced zero file patches.")
            return GuardrailCheckResult(allowed=False, violations=violations)

        if len(patches) > self.policy.max_files_changed:
            violations.append(
                f"Patch touches {len(patches)} files, exceeding max_files_changed={self.policy.max_files_changed}."
            )

        total_lines_changed = 0
        for patch in patches:
            raw_posix = PurePosixPath(patch.path).as_posix()
            if ".." in PurePosixPath(raw_posix).parts or raw_posix.startswith("/"):
                violations.append(f"Path traversal or absolute path blocked: '{patch.path}'.")
                continue

            clean_path = raw_posix[2:] if raw_posix.startswith("./") else raw_posix
            for forbidden in self.policy.forbidden_paths:
                if clean_path == forbidden.rstrip("/") or clean_path.startswith(forbidden):
                    violations.append(f"Modifying forbidden path '{clean_path}' is blocked by policy.")

            old_lines = existing.get(clean_path, "").splitlines()
            new_lines = patch.content.splitlines() if patch.action != "delete" else []
            delta = abs(len(new_lines) - len(old_lines)) + sum(
                1 for a, b in zip(old_lines, new_lines, strict=False) if a != b
            )
            total_lines_changed += max(delta, 1 if patch.action == "delete" else 0)

        if total_lines_changed > self.policy.max_lines_changed:
            violations.append(
                f"Estimated {total_lines_changed} lines changed exceeds max_lines_changed={self.policy.max_lines_changed}."
            )

        return GuardrailCheckResult(allowed=not violations, violations=violations)


class CircuitBreaker:
    """Prevents runaway LLM spend or execution while paused."""

    def __init__(self, policy: GuardrailPolicy) -> None:
        self.policy = policy

    def check_budget(
        self,
        snapshot: BudgetSnapshot,
        incident_tokens: int = 0,
        project_paused: bool = False,
    ) -> GuardrailCheckResult:
        violations: list[str] = []
        if snapshot.global_paused:
            violations.append("Global Software Factory emergency kill switch is PAUSED.")
        if project_paused:
            violations.append("Autonomous remediation is PAUSED for this project.")
        if snapshot.tokens_used >= self.policy.daily_token_budget:
            violations.append(
                f"Daily token budget exceeded ({snapshot.tokens_used}/{self.policy.daily_token_budget})."
            )
        if snapshot.cost_usd >= self.policy.daily_cost_cap_usd:
            violations.append(
                f"Daily cost cap exceeded (${snapshot.cost_usd:.2f}/${self.policy.daily_cost_cap_usd:.2f})."
            )
        if incident_tokens >= self.policy.per_incident_token_budget:
            violations.append(
                f"Per-incident token budget exceeded ({incident_tokens}/{self.policy.per_incident_token_budget})."
            )
        return GuardrailCheckResult(allowed=not violations, violations=violations)
