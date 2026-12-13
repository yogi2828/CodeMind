"""Trusted test command discovery, sandbox execution, and honest result parsing."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session

from app.execution.sandbox import SandboxLimits, SandboxProvider
from app.schemas.agents import TestReport
from app.services.artifact_service import save_text_artifact


def discover_safe_test_command(workspace_dir: Path) -> list[str] | None:
    """Determine a trusted test command from repository structure without running arbitrary scripts."""
    if (workspace_dir / "pyproject.toml").exists() or list(workspace_dir.glob("tests/test_*.py")):
        return ["pytest", "-q"]
    if (workspace_dir / "package.json").exists():
        return ["npm", "test"]
    if (workspace_dir / "go.mod").exists():
        return ["go", "test", "./..."]
    if (workspace_dir / "Cargo.toml").exists():
        return ["cargo", "test"]
    return None


def _parse_pytest_counts(stdout: str) -> tuple[int, int, int]:
    passed = 0
    failed = 0
    skipped = 0
    if m := re.search(r"(\d+)\s+passed", stdout):
        passed = int(m.group(1))
    if m := re.search(r"(\d+)\s+(?:failed|error)", stdout):
        failed = int(m.group(1))
    if m := re.search(r"(\d+)\s+skipped", stdout):
        skipped = int(m.group(1))
    return passed, failed, skipped


def execute_workspace_tests(
    db: Session,
    *,
    task_id: str,
    workspace_dir: Path,
    sandbox: SandboxProvider,
    limits: SandboxLimits,
    network_enabled: bool = False,
) -> TestReport:
    """Run discovered tests in the configured sandbox and return an evidence-backed TestReport."""
    command = discover_safe_test_command(workspace_dir)
    if not command:
        return TestReport(
            status="not_run",
            commands=[],
            failure_summaries=["No supported test runner configuration detected in repository."],
            environment_fingerprint={"provider": sandbox.provider_name},
        )

    result = sandbox.run_command(
        task_id=task_id,
        workspace_dir=workspace_dir,
        command=command,
        limits=limits,
        network_enabled=network_enabled,
    )

    stdout_art = save_text_artifact(
        db,
        task_id=task_id,
        kind="test_stdout",
        name=f"test-{result.execution_id[:8]}-stdout.log",
        content=result.stdout or "(empty stdout)",
    )
    stderr_art = save_text_artifact(
        db,
        task_id=task_id,
        kind="test_stderr",
        name=f"test-{result.execution_id[:8]}-stderr.log",
        content=result.stderr or "(empty stderr)",
    )

    if result.status == "unavailable":
        return TestReport(
            status="not_run",
            commands=[" ".join(command)],
            duration_ms=result.duration_ms,
            stdout_ref=stdout_art.id,
            stderr_ref=stderr_art.id,
            failure_summaries=[result.stderr or "Sandbox runtime unavailable."],
            environment_fingerprint=result.environment,
        )

    if result.status == "timeout":
        return TestReport(
            status="error",
            commands=[" ".join(command)],
            duration_ms=result.duration_ms,
            stdout_ref=stdout_art.id,
            stderr_ref=stderr_art.id,
            failure_summaries=[result.stderr],
            environment_fingerprint=result.environment,
        )

    passed, failed, skipped = _parse_pytest_counts(result.stdout + "\n" + result.stderr)
    status: Literal["passed", "failed", "not_run", "error"]
    if result.exit_code == 0:
        status = "passed"
    else:
        status = "failed"
        if failed == 0:
            failed = 1

    failure_summaries: list[str] = []
    if status != "passed":
        combined = (result.stdout + "\n" + result.stderr).strip()
        tail_lines = [ln for ln in combined.splitlines() if ln.strip()][-12:]
        if tail_lines:
            failure_summaries.append("\n".join(tail_lines))

    return TestReport(
        status=status,
        commands=[" ".join(command)],
        passed_count=passed,
        failed_count=failed,
        skipped_count=skipped,
        duration_ms=result.duration_ms,
        stdout_ref=stdout_art.id,
        stderr_ref=stderr_art.id,
        failure_summaries=failure_summaries,
        environment_fingerprint=result.environment,
    )
