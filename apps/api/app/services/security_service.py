"""Static security scanning (Bandit + secret/injection pattern checks)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Literal

from app.core.errors import AppError
from app.repository_intelligence.indexer import resolve_safe_repo_path
from app.schemas.agents import SecurityFindingItem, SecurityReport

SECRET_REGEXES: list[tuple[str, str, re.Pattern[str]]] = [
    ("CM-SEC-001", "critical", re.compile(r"gh[pousr]_[A-Za-z0-9_]{16,}")),
    ("CM-SEC-002", "critical", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("CM-SEC-003", "critical", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "CM-SEC-004",
        "high",
        re.compile(r"(?i)(aws_secret_access_key|api_key|secret_key)\s*=\s*['\"][^'\"]{12,}['\"]"),
    ),
]

DANGEROUS_CODE_REGEXES: list[tuple[str, str, str, re.Pattern[str]]] = [
    (
        "CM-CODE-001",
        "high",
        "Use of eval() or exec() on potentially untrusted data.",
        re.compile(r"\b(eval|exec)\s*\("),
    ),
    (
        "CM-CODE-002",
        "high",
        "Subprocess called with shell=True.",
        re.compile(r"subprocess\.[A-Za-z_]+\([^)]*shell\s*=\s*True"),
    ),
    (
        "CM-CODE-003",
        "medium",
        "Unsafe pickle.loads deserialization.",
        re.compile(r"\bpickle\.loads?\s*\("),
    ),
]


def run_security_scan(workspace_dir: Path, changed_files: list[str]) -> SecurityReport:
    """Run Bandit (if Python files changed) and deterministic secret/pattern checks."""
    findings: list[SecurityFindingItem] = []
    scanner_versions: dict[str, str] = {"codemind-pattern-scanner": "1.0"}

    # 1. Secret & dangerous-pattern scan across changed files
    for rel_path in changed_files:
        try:
            file_path = resolve_safe_repo_path(workspace_dir, rel_path)
        except AppError:
            continue
        if not file_path.exists() or not file_path.is_file():
            continue
        content = file_path.read_text(encoding="utf-8", errors="replace")
        for idx, line in enumerate(content.splitlines(), start=1):
            for rule_id, severity, pattern in SECRET_REGEXES:
                if pattern.search(line):
                    findings.append(
                        SecurityFindingItem(
                            rule_id=rule_id,
                            severity=severity,  # type: ignore[arg-type]
                            file=rel_path,
                            line=idx,
                            explanation="Hardcoded secret or private key material detected.",
                            remediation="Remove secret literal and load credentials from environment/secret store.",
                        )
                    )
            for rule_id, severity, desc, pattern in DANGEROUS_CODE_REGEXES:
                if pattern.search(line) and not rel_path.startswith("tests/"):
                    findings.append(
                        SecurityFindingItem(
                            rule_id=rule_id,
                            severity=severity,  # type: ignore[arg-type]
                            file=rel_path,
                            line=idx,
                            explanation=desc,
                            remediation="Replace dynamic execution/shell=True with safe parameterized APIs.",
                        )
                    )

    # 2. Bandit static scan on Python changed files
    py_targets = [f for f in changed_files if f.endswith(".py")]
    if py_targets:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "bandit", "-f", "json", "-q", *py_targets],
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            scanner_versions["bandit"] = "installed"
            if proc.stdout.strip():
                data = json.loads(proc.stdout)
                for issue in data.get("results", []):
                    sev_raw = str(issue.get("issue_severity", "LOW")).lower()
                    sev = sev_raw if sev_raw in {"critical", "high", "medium", "low"} else "low"
                    findings.append(
                        SecurityFindingItem(
                            rule_id=str(issue.get("test_id", "BANDIT")),
                            severity=sev,  # type: ignore[arg-type]
                            file=str(issue.get("filename", "")).lstrip("./\\"),
                            line=int(issue.get("line_number", 1)),
                            explanation=str(issue.get("issue_text", "Bandit security issue")),
                            remediation=str(issue.get("more_info", "")),
                        )
                    )
        except (FileNotFoundError, json.JSONDecodeError, subprocess.SubprocessError):
            scanner_versions["bandit"] = "unavailable"

    blocked = any(f.severity in {"critical", "high"} for f in findings)
    status: Literal["passed", "blocked", "warning"] = (
        "blocked" if blocked else ("warning" if findings else "passed")
    )
    return SecurityReport(
        status=status,
        findings=findings,
        blocked=blocked,
        scanner_versions=scanner_versions,
    )
