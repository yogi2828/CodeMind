"""Authentication, session management, CSRF, and GitHub OAuth service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    generate_random_token,
    hash_token,
)
from app.models.entities import AuthSession, GitHubConnection, OAuthState, User

SESSION_TTL_HOURS = 24 * 7
OAUTH_STATE_TTL_MINUTES = 15


def create_user_session(db: Session, user: User) -> tuple[str, AuthSession]:
    """Create a new persisted auth session and return (raw_session_token, session)."""
    raw_token = generate_random_token(32)
    csrf_token = generate_random_token(24)
    session = AuthSession(
        user_id=user.id,
        session_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        expires_at=datetime.now(UTC) + timedelta(hours=SESSION_TTL_HOURS),
    )
    db.add(session)
    db.flush()
    return raw_token, session


def get_session_and_user(db: Session, raw_token: str | None) -> tuple[AuthSession, User] | None:
    """Validate raw session token and return active (AuthSession, User) or None."""
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    session = db.scalar(select(AuthSession).where(AuthSession.session_hash == token_hash))
    if not session:
        return None
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at < datetime.now(UTC):
        db.delete(session)
        db.commit()
        return None
    user = db.get(User, session.user_id)
    if not user or user.status != "active":
        return None
    return session, user


def revoke_session(db: Session, raw_token: str | None) -> None:
    """Invalidate a session token."""
    if not raw_token:
        return
    token_hash = hash_token(raw_token)
    db.execute(delete(AuthSession).where(AuthSession.session_hash == token_hash))
    db.commit()


def create_or_get_demo_user(db: Session, email: str, display_name: str) -> User:
    """Get or create a local development/demo user."""
    settings = get_settings()
    if not settings.enable_demo_mode:
        raise AppError("demo_disabled", "Local demo sign-in is disabled in this environment.", 403)
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, display_name=display_name, role="owner", status="active")
        db.add(user)
        db.flush()
        record_audit_event(
            db,
            action="user.demo_created",
            actor_type="user",
            actor_id=user.id,
            user_id=user.id,
            metadata={"email": email},
        )
    return user


def issue_oauth_state(db: Session, user_id: str | None) -> str:
    """Create and persist an expiring OAuth state token for CSRF protection."""
    raw_state = generate_random_token(24)
    state_row = OAuthState(
        state_hash=hash_token(raw_state),
        user_id=user_id,
        expires_at=datetime.now(UTC) + timedelta(minutes=OAUTH_STATE_TTL_MINUTES),
    )
    db.add(state_row)
    db.commit()
    return raw_state


def consume_oauth_state(db: Session, raw_state: str) -> OAuthState:
    """Validate and consume a single-use OAuth state token."""
    if not raw_state:
        raise AppError("invalid_oauth_state", "Missing OAuth state parameter.", 400)
    state_row = db.scalar(select(OAuthState).where(OAuthState.state_hash == hash_token(raw_state)))
    if not state_row:
        raise AppError("invalid_oauth_state", "Invalid or unknown OAuth state.", 400)
    expires_at = state_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    db.delete(state_row)
    db.flush()
    if expires_at < datetime.now(UTC):
        db.commit()
        raise AppError("expired_oauth_state", "OAuth state has expired. Please try again.", 400)
    return state_row


def save_github_connection(
    db: Session,
    *,
    user: User,
    provider_user_id: str,
    github_login: str,
    access_token: str,
    permissions: dict[str, object],
) -> GitHubConnection:
    """Store or update an encrypted GitHub connection for a user."""
    existing = db.scalar(
        select(GitHubConnection).where(
            GitHubConnection.user_id == user.id,
            GitHubConnection.provider_user_id == provider_user_id,
        )
    )
    encrypted = encrypt_secret(access_token)
    if existing:
        existing.github_login = github_login
        existing.encrypted_token = encrypted
        existing.permissions_json = dict(permissions)
        existing.status = "connected"
        conn = existing
    else:
        conn = GitHubConnection(
            user_id=user.id,
            provider_user_id=provider_user_id,
            github_login=github_login,
            encrypted_token=encrypted,
            permissions_json=dict(permissions),
            status="connected",
        )
        db.add(conn)
    db.flush()
    record_audit_event(
        db,
        action="github.connected",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"github_login": github_login, "connection_id": conn.id},
    )
    db.commit()
    db.refresh(conn)
    return conn


def get_decrypted_github_token(conn: GitHubConnection) -> str:
    """Decrypt stored GitHub token for backend API/git calls only."""
    if conn.status != "connected" or not conn.encrypted_token:
        raise AppError("github_disconnected", "GitHub connection is disconnected or revoked.", 401)
    return decrypt_secret(conn.encrypted_token)


def disconnect_github_connection(db: Session, user: User, connection_id: str, purge: bool = False) -> None:
    """Revoke and wipe stored credentials for a user's GitHub connection."""
    conn = db.scalar(
        select(GitHubConnection).where(
            GitHubConnection.id == connection_id,
            GitHubConnection.user_id == user.id,
        )
    )
    if not conn:
        raise AppError("not_found", "GitHub connection not found.", 404)
    login = conn.github_login
    conn.encrypted_token = ""
    conn.status = "revoked"
    if purge:
        db.delete(conn)
    record_audit_event(
        db,
        action="github.deleted" if purge else "github.disconnected",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"connection_id": connection_id, "github_login": login},
    )
    db.commit()
