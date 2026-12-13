"""GitHub connections, authorized repository listing, and verified webhooks."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_csrf, require_user
from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import verify_github_webhook_signature
from app.db.session import get_db
from app.integrations.github.client import GitHubClient
from app.models.entities import GitHubConnection, User
from app.schemas.auth import GitHubConnectionResponse
from app.schemas.repository import GitHubRemoteRepoResponse
from app.services.auth_service import disconnect_github_connection, get_decrypted_github_token

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/connections", response_model=list[GitHubConnectionResponse])
def list_connections(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[GitHubConnectionResponse]:
    rows = list(
        db.scalars(
            select(GitHubConnection)
            .where(GitHubConnection.user_id == user.id)
            .order_by(GitHubConnection.created_at.desc())
        )
    )
    return [
        GitHubConnectionResponse(
            id=r.id,
            provider_user_id=r.provider_user_id,
            github_login=r.github_login,
            installation_id=r.installation_id,
            permissions=r.permissions_json or {},
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.delete("/connections/{connection_id}")
def delete_connection(
    connection_id: str,
    purge: bool = Query(default=False),
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    disconnect_github_connection(db, user, connection_id, purge=purge)
    return {"status": "deleted" if purge else "disconnected"}


@router.get("/repositories", response_model=list[GitHubRemoteRepoResponse])
async def list_authorized_github_repos(
    page: int = Query(default=1, ge=1, le=20),
    per_page: int = Query(default=30, ge=1, le=100),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[GitHubRemoteRepoResponse]:
    conn = db.scalar(
        select(GitHubConnection)
        .where(GitHubConnection.user_id == user.id, GitHubConnection.status == "connected")
        .order_by(GitHubConnection.updated_at.desc())
    )
    if not conn:
        raise AppError(
            "github_not_connected",
            "No active GitHub connection found. Connect GitHub in Onboarding or Settings.",
            400,
        )
    token = get_decrypted_github_token(conn)
    client = GitHubClient(access_token=token)
    raw_repos = await client.list_repositories(page=page, per_page=per_page)
    return [
        GitHubRemoteRepoResponse(
            provider_repo_id=str(r["id"]),
            owner=str(r["owner"]["login"]),
            name=str(r["name"]),
            full_name=str(r["full_name"]),
            description=str(r.get("description") or ""),
            primary_language=r.get("language"),
            default_branch=str(r.get("default_branch") or "main"),
            visibility="private" if r.get("private") else "public",
            clone_url=str(r.get("clone_url") or ""),
            permissions={
                "admin": bool(r.get("permissions", {}).get("admin", False)),
                "push": bool(r.get("permissions", {}).get("push", False)),
                "pull": bool(r.get("permissions", {}).get("pull", True)),
            },
        )
        for r in raw_repos
    ]


@router.get("/issue-lookup")
async def lookup_github_issue(
    url: str = Query(min_length=10, max_length=1024),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Fetch issue title/body from an authorized GitHub repository URL."""
    match = re.match(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/issues/(\d+)(?:[/?#].*)?$", url.strip())
    if not match:
        raise AppError("invalid_issue_url", "Provide a valid https://github.com/owner/repo/issues/<number> URL.", 400)
    owner, repo, number_str = match.groups()

    conn = db.scalar(
        select(GitHubConnection)
        .where(GitHubConnection.user_id == user.id, GitHubConnection.status == "connected")
        .order_by(GitHubConnection.updated_at.desc())
    )
    if not conn:
        raise AppError("github_not_connected", "Connect GitHub first to import issues.", 400)
    token = get_decrypted_github_token(conn)
    client = GitHubClient(access_token=token)
    issue = await client.get_issue(owner, repo, int(number_str))
    return {
        "number": issue.get("number"),
        "title": str(issue.get("title") or ""),
        "body": str(issue.get("body") or ""),
        "state": str(issue.get("state") or "open"),
        "html_url": str(issue.get("html_url") or url),
    }


@router.post("/webhooks")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    x_github_event: str = Header(default="ping", alias="X-GitHub-Event"),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    body = await request.body()
    if not verify_github_webhook_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise AppError("invalid_webhook_signature", "Webhook signature verification failed.", 401)
    record_audit_event(
        db,
        action="github.webhook_received",
        actor_type="github",
        actor_id="webhook",
        metadata={"event": x_github_event, "bytes": len(body)},
    )
    db.commit()
    return {"status": "accepted", "event": x_github_event}
