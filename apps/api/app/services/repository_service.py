"""Repository connection, cloning, fixture seeding, and indexing service."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import validate_git_ref_name, validate_safe_github_clone_url
from app.models.entities import (
    GitHubConnection,
    IndexedFile,
    Repository,
    RepositoryIndex,
    User,
)
from app.repository_intelligence.indexer import index_repository_directory, resolve_safe_repo_path
from app.schemas.repository import RepositoryCreateRequest
from app.services.auth_service import get_decrypted_github_token


def _ensure_git_repo(path: Path, default_branch: str = "main") -> str:
    """Ensure a local directory is initialized as a Git repo and return HEAD SHA."""
    if not (path / ".git").exists():
        subprocess.run(["git", "init", "-b", default_branch], cwd=path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "CodeMind Demo"],
            cwd=path,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "demo@codemind.local"],
            cwd=path,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "add", "."], cwd=path, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial sample fixture commit"],
            cwd=path,
            check=True,
            capture_output=True,
        )
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def ensure_demo_fixture_repository(db: Session, user: User) -> Repository:
    """Create or return the local fixture repository for demo/E2E workflows."""
    settings = get_settings()
    if not settings.enable_demo_mode:
        raise AppError("demo_disabled", "Demo repository is only available when demo mode is enabled.", 403)

    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.full_name == "codemind-demo/sample-repo",
        )
    )
    fixture_src = settings.repo_root / "fixtures" / "sample-repo"
    if not fixture_src.exists():
        # Also check relative to cwd
        alt = Path.cwd().resolve().parents[1] / "fixtures" / "sample-repo"
        if alt.exists():
            fixture_src = alt
        else:
            raise AppError("fixture_missing", "Local fixture repository not found.", 500)

    repo_cache_dir = settings.resolve_storage_path(settings.repo_cache_path) / f"demo-{user.id[:8]}"
    if not repo_cache_dir.exists():
        shutil.copytree(fixture_src, repo_cache_dir)
    head_sha = _ensure_git_repo(repo_cache_dir, default_branch="main")

    if existing:
        if not existing.local_fixture_path or not Path(existing.local_fixture_path).exists():
            existing.local_fixture_path = str(repo_cache_dir)
            db.commit()
        return existing

    repo = Repository(
        user_id=user.id,
        connection_id=None,
        provider_repo_id="demo-sample-repo",
        owner="codemind-demo",
        name="sample-repo",
        full_name="codemind-demo/sample-repo",
        description="Disposable local Python fixture repository for end-to-end CodeMind workflows.",
        primary_language="Python",
        default_branch="main",
        visibility="local-demo",
        clone_url=str(repo_cache_dir),
        local_fixture_path=str(repo_cache_dir),
        is_demo=True,
        last_indexed_sha=head_sha,
        index_status="pending",
    )
    db.add(repo)
    db.flush()
    record_audit_event(
        db,
        action="repository.demo_connected",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"repository_id": repo.id, "full_name": repo.full_name},
    )
    db.commit()
    db.refresh(repo)
    return repo


def connect_repository(
    db: Session,
    user: User,
    payload: RepositoryCreateRequest,
) -> Repository:
    """Connect an authorized GitHub repository to the user's workspace."""
    if payload.connection_id:
        conn = db.scalar(
            select(GitHubConnection).where(
                GitHubConnection.id == payload.connection_id,
                GitHubConnection.user_id == user.id,
                GitHubConnection.status == "connected",
            )
        )
        if not conn:
            raise AppError("forbidden", "Authorized GitHub connection not found.", 403)
    else:
        conn = db.scalar(
            select(GitHubConnection).where(
                GitHubConnection.user_id == user.id,
                GitHubConnection.status == "connected",
            )
        )
        if not conn:
            raise AppError("github_required", "Connect a GitHub account before adding remote repositories.", 400)

    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.full_name == payload.full_name,
        )
    )
    if existing:
        return existing

    safe_branch = validate_git_ref_name(payload.default_branch)
    safe_clone_url = validate_safe_github_clone_url(payload.clone_url)

    repo = Repository(
        user_id=user.id,
        connection_id=conn.id,
        provider_repo_id=payload.provider_repo_id,
        owner=payload.owner,
        name=payload.name,
        full_name=payload.full_name,
        description=payload.description,
        primary_language=payload.primary_language,
        default_branch=safe_branch,
        visibility=payload.visibility,
        clone_url=safe_clone_url,
        is_demo=False,
        index_status="pending",
    )
    db.add(repo)
    db.flush()
    record_audit_event(
        db,
        action="repository.connected",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"repository_id": repo.id, "full_name": repo.full_name},
    )
    db.commit()
    db.refresh(repo)
    return repo


def get_owned_repository(db: Session, user: User, repository_id: str) -> Repository:
    repo = db.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.user_id == user.id,
        )
    )
    if not repo:
        raise AppError("not_found", "Repository not found.", 404)
    return repo


def delete_owned_repository(db: Session, user: User, repository_id: str) -> None:
    """Delete an owned repository connection and local cache safely."""
    repo = get_owned_repository(db, user, repository_id)
    full_name = repo.full_name
    if repo.is_demo and repo.local_fixture_path:
        shutil.rmtree(repo.local_fixture_path, ignore_errors=True)
    else:
        settings = get_settings()
        cache_dir = settings.resolve_storage_path(settings.repo_cache_path) / repo.id
        if cache_dir.exists():
            shutil.rmtree(cache_dir, ignore_errors=True)
    db.delete(repo)
    record_audit_event(
        db,
        action="repository.deleted",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"repository_id": repository_id, "full_name": full_name},
    )
    db.commit()


def resolve_local_checkout_path(db: Session, repo: Repository) -> tuple[Path, str]:
    """Ensure repository has a local Git mirror and return (path, head_sha)."""
    settings = get_settings()
    if repo.is_demo and repo.local_fixture_path:
        path = Path(repo.local_fixture_path)
        sha = _ensure_git_repo(path, repo.default_branch)
        return path, sha

    cache_dir = settings.resolve_storage_path(settings.repo_cache_path) / repo.id
    if not repo.connection_id:
        raise AppError("missing_connection", "Repository has no active GitHub connection.", 400)
    conn = db.get(GitHubConnection, repo.connection_id)
    if not conn:
        raise AppError("missing_connection", "GitHub connection not found.", 400)
    token = get_decrypted_github_token(conn)
    safe_branch = validate_git_ref_name(repo.default_branch)
    safe_clone_url = validate_safe_github_clone_url(repo.clone_url)

    # Inject token via ephemeral URL without logging it
    auth_url = safe_clone_url
    if auth_url.startswith("https://") and "@" not in auth_url:
        auth_url = auth_url.replace("https://", f"https://x-access-token:{token}@", 1)

    if not cache_dir.exists():
        res = subprocess.run(
            ["git", "clone", "--branch", safe_branch, "--depth", "20", "--", auth_url, str(cache_dir)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if res.returncode != 0:
            raise AppError("git_clone_failed", "Unable to clone repository from GitHub.", 502)
    else:
        subprocess.run(
            ["git", "remote", "set-url", "origin", "--", auth_url],
            cwd=cache_dir,
            capture_output=True,
            check=False,
        )
        subprocess.run(
            ["git", "fetch", "origin", safe_branch],
            cwd=cache_dir,
            capture_output=True,
            timeout=60,
            check=False,
        )
        subprocess.run(
            ["git", "checkout", safe_branch],
            cwd=cache_dir,
            capture_output=True,
            check=False,
        )
        subprocess.run(
            ["git", "reset", "--hard", f"origin/{safe_branch}"],
            cwd=cache_dir,
            capture_output=True,
            check=False,
        )

    sha_proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=cache_dir,
        capture_output=True,
        text=True,
        check=True,
    )
    return cache_dir, sha_proc.stdout.strip()


def index_repository(db: Session, user: User, repository_id: str) -> RepositoryIndex:
    """Run commit-pinned safe indexing on an owned repository."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, commit_sha = resolve_local_checkout_path(db, repo)

    # Incremental skip if already indexed at same commit SHA
    existing_idx = db.scalar(
        select(RepositoryIndex)
        .where(
            RepositoryIndex.repository_id == repo.id,
            RepositoryIndex.commit_sha == commit_sha,
            RepositoryIndex.status == "completed",
        )
        .order_by(RepositoryIndex.indexed_at.desc())
    )
    if existing_idx:
        repo.last_indexed_sha = commit_sha
        repo.index_status = "completed"
        db.commit()
        return existing_idx

    result = index_repository_directory(checkout_path, commit_sha)
    idx_row = RepositoryIndex(
        repository_id=repo.id,
        commit_sha=commit_sha,
        status="completed",
        file_count=len([f for f in result.files if not f.excluded_reason]),
        summary_json={
            "languages": result.languages,
            "manifests": result.manifests,
            "test_commands": result.test_commands,
            "entry_points": result.entry_points,
            "key_directories": result.key_directories,
            "readme_excerpt": result.readme_excerpt,
            "excluded_count": result.excluded_count,
        },
    )
    db.add(idx_row)
    db.flush()

    for f in result.files:
        db.add(
            IndexedFile(
                index_id=idx_row.id,
                path=f.path,
                language=f.language,
                size_bytes=f.size_bytes,
                content_hash=f.content_hash,
                symbol_metadata_json=f.symbols,
                excluded_reason=f.excluded_reason,
            )
        )

    repo.last_indexed_sha = commit_sha
    repo.index_status = "completed"
    if not repo.primary_language and result.languages:
        repo.primary_language = max(result.languages.items(), key=lambda item: item[1])[0].capitalize()

    record_audit_event(
        db,
        action="repository.indexed",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"repository_id": repo.id, "commit_sha": commit_sha, "file_count": idx_row.file_count},
    )
    db.commit()
    db.refresh(idx_row)
    return idx_row


def read_repository_file_preview(db: Session, user: User, repository_id: str, rel_path: str) -> dict[str, object]:
    """Safely read a non-secret file from the repository checkout."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, _ = resolve_local_checkout_path(db, repo)
    safe_path = resolve_safe_repo_path(checkout_path, rel_path)
    if not safe_path.exists() or not safe_path.is_file():
        raise AppError("file_not_found", "File not found in repository.", 404)
    if safe_path.name.startswith(".env") or safe_path.suffix.lower() in {".pem", ".key"}:
        raise AppError("forbidden_file", "Secret files cannot be previewed.", 403)
    raw = safe_path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise AppError("binary_file", "Binary files cannot be previewed.", 400)
    import hashlib

    return {
        "path": rel_path,
        "language": safe_path.suffix.lstrip(".") or "text",
        "content_hash": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "content": raw[:200_000].decode("utf-8", errors="replace"),
    }
