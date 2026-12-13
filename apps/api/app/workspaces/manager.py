"""Isolated per-task Git workspace manager, path safety, protected path policy, and diffing."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import validate_git_ref_name
from app.repository_intelligence.indexer import resolve_safe_repo_path
from app.schemas.agents import FileEdit

PROTECTED_PATH_PREFIXES = (
    ".git/",
    ".github/workflows/",
    "infra/",
)
PROTECTED_EXACT_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
}


def slugify_task_title(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:36] or "change"


def is_protected_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if any(norm.startswith(prefix) for prefix in PROTECTED_PATH_PREFIXES):
        return True
    name = Path(norm).name
    if name in PROTECTED_EXACT_NAMES or name.startswith(".env.") or name.endswith((".pem", ".key")):
        return True
    return False


class WorkspaceManager:
    """Manages isolated task Git clones/branches and safe patch application."""

    def __init__(self, workspace_root: Path | None = None) -> None:
        settings = get_settings()
        self.base_dir = workspace_root or settings.resolve_storage_path(settings.workspace_storage_path)

    def create_task_workspace(
        self,
        *,
        task_id: str,
        task_title: str,
        source_repo_path: Path,
        base_sha: str,
    ) -> tuple[Path, str]:
        """Clone source repo into an isolated per-task directory and create codemind/task-* branch."""
        ws_dir = self.base_dir / task_id
        if ws_dir.exists():
            shutil.rmtree(ws_dir, ignore_errors=True)

        safe_base = validate_git_ref_name(base_sha)
        branch_name = validate_git_ref_name(f"codemind/task-{task_id[:8]}-{slugify_task_title(task_title)}")
        subprocess.run(
            ["git", "clone", "--", str(source_repo_path), str(ws_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "checkout", "-b", branch_name, safe_base],
            cwd=ws_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "CodeMind Agent"],
            cwd=ws_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "codemind-agent@local"],
            cwd=ws_dir,
            check=True,
            capture_output=True,
        )
        return ws_dir, branch_name

    def apply_edits(
        self,
        ws_dir: Path,
        edits: list[FileEdit],
        *,
        allow_protected: bool = False,
    ) -> list[str]:
        """Validate and apply file edits strictly within the task workspace."""
        changed_files: list[str] = []
        for edit in edits:
            rel_norm = edit.path.replace("\\", "/")
            while rel_norm.startswith("./"):
                rel_norm = rel_norm[2:]
            if not allow_protected and is_protected_path(rel_norm):
                raise AppError(
                    "protected_path_blocked",
                    f"Modification of protected path '{rel_norm}' is blocked by policy.",
                    403,
                )
            target = resolve_safe_repo_path(ws_dir, rel_norm)
            if edit.action == "delete":
                if target.exists():
                    target.unlink()
                    changed_files.append(rel_norm)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(edit.content, encoding="utf-8")
                changed_files.append(rel_norm)
        return sorted(set(changed_files))

    def generate_diff(self, ws_dir: Path, base_sha: str) -> tuple[str, list[str], dict[str, int]]:
        """Generate real unified diff and stat against base_sha including untracked files."""
        subprocess.run(["git", "add", "-N", "."], cwd=ws_dir, check=True, capture_output=True)
        diff_proc = subprocess.run(
            ["git", "diff", base_sha],
            cwd=ws_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        names_proc = subprocess.run(
            ["git", "diff", "--name-only", base_sha],
            cwd=ws_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        diff_text = diff_proc.stdout
        changed_files = [line.strip() for line in names_proc.stdout.splitlines() if line.strip()]
        additions = sum(
            1 for line in diff_text.splitlines() if line.startswith("+") and not line.startswith("+++")
        )
        deletions = sum(
            1 for line in diff_text.splitlines() if line.startswith("-") and not line.startswith("---")
        )
        return diff_text, changed_files, {
            "files_changed": len(changed_files),
            "additions": additions,
            "deletions": deletions,
        }

    def commit_and_push_task_branch(
        self,
        *,
        ws_dir: Path,
        branch_name: str,
        default_branch: str,
        commit_message: str,
        remote_url: str | None = None,
        push: bool = True,
    ) -> str:
        """Commit task changes and optionally push ONLY to the task branch (never default branch)."""
        if not branch_name.startswith("codemind/task-") or branch_name == default_branch:
            raise AppError(
                "forbidden_branch_push",
                "Refusing to commit or push to default or non-task branch.",
                403,
            )
        subprocess.run(["git", "add", "."], cwd=ws_dir, check=True, capture_output=True)
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ws_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        if status_proc.stdout.strip():
            subprocess.run(
                ["git", "commit", "-m", commit_message],
                cwd=ws_dir,
                check=True,
                capture_output=True,
                text=True,
            )
        sha_proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ws_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        if push and remote_url:
            subprocess.run(
                ["git", "remote", "set-url", "origin", remote_url],
                cwd=ws_dir,
                check=True,
                capture_output=True,
            )
            push_proc = subprocess.run(
                ["git", "push", "-u", "origin", branch_name],
                cwd=ws_dir,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if push_proc.returncode != 0:
                raise AppError("git_push_failed", "Failed to push task branch to GitHub.", 502)
        return sha_proc.stdout.strip()
