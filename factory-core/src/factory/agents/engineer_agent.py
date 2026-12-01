"""Engineer Agent: autonomously branches, patches code & tests, runs verification, and opens PRs."""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from factory.config import GuardrailPolicy
from factory.llm.base import LLMMessage, LLMRouter, extract_json_block
from factory.models.domain import (
    Incident,
    IncidentStatus,
    LifecycleEvent,
    PatchRunAttempt,
    RemediationPlan,
)
from factory.platforms.adapters import PlatformAdapter
from factory.security.guardrails import BlastRadiusGuard, CircuitBreaker
from factory.state.store import StateStore

EventCallback = Callable[[LifecycleEvent], None]


def _slugify(text: str, max_len: int = 36) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].strip("-") or "autonomous-fix"


class EngineerAgent:
    """
    Executes the autonomous software engineering loop inside an isolated git sandbox:
    1. Clone/prepare repo & checkout fix/<incident-id>-<slug>
    2. Inspect relevant source & test files
    3. Generate structured RemediationPlan + code/test patches via configured LLM
    4. Enforce BlastRadiusGuard & branch protection
    5. Apply patches & run test suite (bounded self-healing retry loop)
    6. Commit changes, capture unified diff, and open linked PR/MR
    """

    def __init__(
        self,
        store: StateStore,
        llm_router: LLMRouter,
        platform: PlatformAdapter,
        policy: GuardrailPolicy,
        default_branch: str = "main",
        on_event: EventCallback | None = None,
    ) -> None:
        self.store = store
        self.llm_router = llm_router
        self.platform = platform
        self.policy = policy
        self.default_branch = default_branch
        self.blast_guard = BlastRadiusGuard(policy)
        self.circuit_breaker = CircuitBreaker(policy)
        self.on_event = on_event

    def _emit(
        self,
        incident: Incident,
        event_type: str,
        message: str,
        *,
        level: str = "info",
        payload: dict[str, object] | None = None,
    ) -> LifecycleEvent:
        evt = LifecycleEvent(
            project_id=incident.project_id,
            incident_id=incident.id,
            agent="engineer",
            event_type=event_type,
            level=level,
            message=message,
            payload=payload or {},
        )
        self.store.record_event(evt)
        if self.on_event:
            self.on_event(evt)
        return evt

    def _collect_repo_context(self, repo_dir: Path, suspected_files: list[str]) -> dict[str, str]:
        """Read repository source & test files (bounded size) to ground the Engineer LLM."""
        files: dict[str, str] = {}
        candidates: list[Path] = []

        for rel in suspected_files:
            p = repo_dir / rel
            if p.is_file():
                candidates.append(p)

        for p in sorted(repo_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(repo_dir).as_posix()
            if any(part.startswith(".") or part in ("node_modules", "__pycache__", ".venv", "venv") for part in p.relative_to(repo_dir).parts):
                continue
            if p.suffix in (".py", ".ts", ".js", ".tf", ".yml", ".yaml", ".json", ".toml"):
                if p not in candidates:
                    candidates.append(p)

        total_bytes = 0
        for p in candidates[:20]:
            rel = p.relative_to(repo_dir).as_posix()
            content = p.read_text(encoding="utf-8", errors="replace")
            if total_bytes + len(content) > 40_000:
                continue
            files[rel] = content
            total_bytes += len(content)
        return files

    def _prepare_sandbox_repo(self, source_repo: Path, branch_name: str) -> Path:
        """Create an isolated temporary git workspace cloned/copied from source_repo."""
        tmp_dir = Path(tempfile.mkdtemp(prefix="sf-sandbox-"))
        work_dir = tmp_dir / "repo"
        shutil.copytree(
            source_repo,
            work_dir,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "node_modules"),
        )

        # Ensure it's an initialized git repo with an initial commit on default_branch
        if not (work_dir / ".git").exists():
            subprocess.run(["git", "init", "-b", self.default_branch], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "Software Factory Agent"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "agent@software-factory.local"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "add", "-A"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "chore: baseline snapshot"], cwd=work_dir, check=True, capture_output=True)
        else:
            subprocess.run(["git", "config", "user.name", "Software Factory Agent"], cwd=work_dir, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "agent@software-factory.local"], cwd=work_dir, check=True, capture_output=True)

        subprocess.run(["git", "checkout", "-B", branch_name], cwd=work_dir, check=True, capture_output=True)
        return work_dir

    def _run_tests(self, work_dir: Path, test_command: str) -> tuple[bool, str]:
        """Run repository test command using the active Python environment when pytest is invoked."""
        cmd = test_command.strip() or "pytest -q"
        if cmd.startswith("pytest"):
            cmd = f'"{sys.executable}" -m {cmd}'

        proc = subprocess.run(
            cmd,
            cwd=work_dir,
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = (proc.stdout + "\n" + proc.stderr).strip()
        return proc.returncode == 0, output[-4000:]

    async def remediate(
        self,
        incident: Incident,
        repo_path: str | Path,
        *,
        test_command: str = "pytest -q",
    ) -> Incident:
        """Run the bounded autonomous remediation & PR creation loop."""
        project = self.store.get_project(incident.project_id)
        budget = self.store.get_budget_snapshot(self.policy)
        budget_check = self.circuit_breaker.check_budget(
            budget,
            incident_tokens=incident.tokens_used,
            project_paused=bool(project and project.paused),
        )
        if not budget_check.allowed:
            return self._escalate(incident, "; ".join(budget_check.violations))

        slug = _slugify(incident.title)
        branch_name = f"fix/{incident.id.lower()}-{slug}"
        branch_check = self.blast_guard.check_branch(branch_name, self.default_branch)
        if not branch_check.allowed:
            return self._escalate(incident, "; ".join(branch_check.violations))

        incident.status = IncidentStatus.ENGINEERING
        self.store.save_incident(incident)
        self._emit(
            incident,
            "engineer.started",
            f"Engineer Agent started on branch `{branch_name}`.",
            payload={"branch": branch_name, "repo_path": str(repo_path)},
        )

        work_dir = await asyncio.to_thread(self._prepare_sandbox_repo, Path(repo_path), branch_name)
        previous_error = ""

        try:
            suspected = incident.triage.suspected_files if incident.triage else []
            repo_files = self._collect_repo_context(work_dir, suspected)
            files_blob = "\n\n".join(
                f"--- FILE: {path} ---\n{content}" for path, content in repo_files.items()
            )

            for attempt_num in range(1, self.policy.max_retries + 1):
                self._emit(
                    incident,
                    "engineer.attempt",
                    f"Generating fix & regression tests (Attempt {attempt_num}/{self.policy.max_retries})...",
                    payload={"attempt": attempt_num},
                )

                retry_context = (
                    f"\n\nPrevious attempt failed verification with output:\n```\n{previous_error}\n```\n"
                    "Fix the failure cleanly while preserving all requirements."
                    if previous_error
                    else ""
                )
                messages = [
                    LLMMessage(
                        role="system",
                        content=(
                            "You are a Staff Software Engineer fixing a production incident autonomously. "
                            "Return ONLY valid JSON matching schema: "
                            "{summary, root_cause, plan_steps: list[str], "
                            "patches: [{path, action: 'modify'|'create'|'delete', content, rationale}], "
                            "test_command, rollback_notes, risk_level: 'low'|'medium'|'high'}. "
                            "Always include unit/regression tests proving the fix."
                        ),
                    ),
                    LLMMessage(
                        role="user",
                        content=(
                            f"ENGINEER_AGENT_TASK\n"
                            f"Incident: {incident.id} ({incident.severity.value}) — {incident.title}\n"
                            f"Work Item: {incident.work_item.id if incident.work_item else 'N/A'}\n"
                            f"Summary: {incident.summary}\n"
                            f"Evidence:\n{incident.scrubbed_evidence[:2500]}\n\n"
                            f"Repository Files:\n{files_blob}"
                            f"{retry_context}"
                        ),
                    ),
                ]

                llm_resp = await self.llm_router.complete_for_role("engineer", messages, json_mode=True)
                incident.tokens_used += llm_resp.usage.total_tokens
                incident.cost_usd = round(incident.cost_usd + llm_resp.estimated_cost_usd, 6)
                incident.llm_provider = llm_resp.provider
                incident.llm_model = llm_resp.model
                self.store.add_usage(llm_resp.usage.total_tokens, llm_resp.estimated_cost_usd)

                plan = RemediationPlan.model_validate(extract_json_block(llm_resp.content))
                incident.plan = plan

                # Enforce blast-radius & forbidden path guardrails
                patch_check = self.blast_guard.check_patches(plan.patches, existing_contents=repo_files)
                if not patch_check.allowed:
                    return self._escalate(
                        incident, f"Guardrail violation: {'; '.join(patch_check.violations)}"
                    )

                # Reset working tree before applying attempt patches
                subprocess.run(["git", "checkout", "--", "."], cwd=work_dir, check=True, capture_output=True)

                files_changed: list[str] = []
                lines_changed = 0
                for patch in plan.patches:
                    target = work_dir / patch.path
                    if patch.action == "delete":
                        if target.exists():
                            target.unlink()
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        old = repo_files.get(patch.path, "")
                        target.write_text(patch.content, encoding="utf-8")
                        lines_changed += abs(len(patch.content.splitlines()) - len(old.splitlines())) + 1
                    files_changed.append(patch.path)

                if incident.work_item and attempt_num == 1:
                    steps_md = "\n".join(f"{i+1}. {s}" for i, s in enumerate(plan.plan_steps))
                    await self.platform.add_comment(
                        incident.work_item.id,
                        f"### Autonomous Engineering Plan (`{branch_name}`)\n{steps_md}",
                    )
                    self._emit(
                        incident,
                        "engineer.plan",
                        f"Posted engineering plan ({len(plan.plan_steps)} steps, {len(files_changed)} files).",
                        payload={"plan_steps": plan.plan_steps, "files": files_changed},
                    )

                # Verify via real test execution
                incident.status = IncidentStatus.VERIFYING
                self.store.save_incident(incident)
                effective_cmd = test_command or plan.test_command
                passed, test_out = await asyncio.to_thread(self._run_tests, work_dir, effective_cmd)

                attempt_rec = PatchRunAttempt(
                    attempt=attempt_num,
                    success=passed,
                    test_command=effective_cmd,
                    test_output=test_out,
                    files_changed=files_changed,
                    lines_changed=lines_changed,
                    tokens_used=llm_resp.usage.total_tokens,
                    cost_usd=llm_resp.estimated_cost_usd,
                    error="" if passed else "Test suite failed",
                )
                incident.attempts.append(attempt_rec)
                self.store.save_incident(incident)

                if passed:
                    self._emit(
                        incident,
                        "tests.passed",
                        f"Verification passed (`{effective_cmd}`) on attempt {attempt_num}.",
                        level="success",
                        payload={"output": test_out},
                    )

                    # Commit & capture unified git diff
                    diff_proc = subprocess.run(["git", "diff"], cwd=work_dir, capture_output=True, text=True)
                    subprocess.run(["git", "add", "-A"], cwd=work_dir, check=True, capture_output=True)
                    commit_msg = f"fix({incident.service_name}): {plan.summary} ({incident.id})"
                    subprocess.run(["git", "commit", "-m", commit_msg], cwd=work_dir, check=True, capture_output=True)
                    sha_proc = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=work_dir, capture_output=True, text=True)
                    commit_sha = sha_proc.stdout.strip()

                    # Open PR/MR
                    pr_desc = (
                        f"## Autonomous Fix for {incident.id}\n\n"
                        f"**Work Item:** `{incident.work_item.id if incident.work_item else 'N/A'}`\n"
                        f"**Root Cause:** {plan.root_cause}\n"
                        f"**Risk Level:** `{plan.risk_level}`\n"
                        f"**Verification:** `{effective_cmd}` passed on attempt {attempt_num}\n\n"
                        f"### Plan Executed\n"
                        + "\n".join(f"- {s}" for s in plan.plan_steps)
                        + f"\n\n### Rollback\n{plan.rollback_notes}\n"
                    )
                    pr = await self.platform.create_pull_request(
                        title=f"fix: {plan.summary}",
                        description=pr_desc,
                        source_branch=branch_name,
                        target_branch=self.default_branch,
                        work_item_id=incident.work_item.id if incident.work_item else None,
                        diff=diff_proc.stdout,
                        commit_sha=commit_sha,
                    )

                    incident.pull_request = pr
                    incident.status = IncidentStatus.PR_OPEN
                    self.store.save_incident(incident)
                    self._emit(
                        incident,
                        "pr.opened",
                        f"Opened {pr.platform.upper()} {pr.id} on branch `{branch_name}` (commit `{commit_sha}`).",
                        level="success",
                        payload={"pr_id": pr.id, "branch": branch_name, "commit_sha": commit_sha, "url": pr.url},
                    )
                    return incident

                previous_error = test_out
                self._emit(
                    incident,
                    "tests.failed",
                    f"Attempt {attempt_num} failed `{effective_cmd}`; feeding failure back to Engineer Agent.",
                    level="warn",
                    payload={"attempt": attempt_num, "output": test_out[:1000]},
                )

            return self._escalate(
                incident, f"Exhausted max_retries={self.policy.max_retries} without passing tests."
            )
        finally:
            shutil.rmtree(work_dir.parent, ignore_errors=True)

    def _escalate(self, incident: Incident, reason: str) -> Incident:
        incident.status = IncidentStatus.NEEDS_HUMAN
        incident.escalation_reason = reason
        self.store.save_incident(incident)
        self._emit(
            incident,
            "incident.escalated",
            f"Escalated {incident.id} to human engineer: {reason}",
            level="error",
            payload={"reason": reason},
        )
        return incident
