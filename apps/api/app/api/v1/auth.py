"""Authentication and GitHub OAuth endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.deps import (
    SESSION_COOKIE_NAME,
    get_optional_auth,
    require_auth,
    require_csrf,
)
from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.rate_limit import auth_rate_limiter, rate_limit_dependency
from app.db.session import get_db
from app.integrations.github.client import GitHubClient
from app.models.entities import AuthSession, User
from app.schemas.auth import (
    AuthMeResponse,
    DemoLoginRequest,
    GitHubStartResponse,
    UserResponse,
)
from app.services.auth_service import (
    consume_oauth_state,
    create_or_get_demo_user,
    create_user_session,
    issue_oauth_state,
    save_github_connection,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite=settings.cookie_samesite,
        secure=settings.cookie_secure,
        max_age=60 * 60 * 24 * 7,
        path="/",
    )


@router.get("/me", response_model=AuthMeResponse)
def auth_me(
    auth: tuple[AuthSession, User] | None = Depends(get_optional_auth),
) -> AuthMeResponse:
    settings = get_settings()
    github_configured = bool(settings.github_client_id and settings.github_client_secret)
    if not auth:
        return AuthMeResponse(
            authenticated=False,
            demo_mode_enabled=settings.enable_demo_mode,
            github_oauth_configured=github_configured,
        )
    session, user = auth
    return AuthMeResponse(
        authenticated=True,
        user=UserResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=user.role,
            status=user.status,
            created_at=user.created_at,
        ),
        csrf_token=session.csrf_token,
        demo_mode_enabled=settings.enable_demo_mode,
        github_oauth_configured=github_configured,
    )


@router.post(
    "/demo-login",
    response_model=AuthMeResponse,
    dependencies=[Depends(rate_limit_dependency(auth_rate_limiter))],
)
def demo_login(
    payload: DemoLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    settings = get_settings()
    user = create_or_get_demo_user(db, email=payload.email, display_name=payload.display_name)
    raw_token, session = create_user_session(db, user)
    record_audit_event(
        db,
        action="auth.demo_login",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
    )
    db.commit()
    _set_session_cookie(response, raw_token)
    return AuthMeResponse(
        authenticated=True,
        user=UserResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=user.role,
            status=user.status,
            created_at=user.created_at,
        ),
        csrf_token=session.csrf_token,
        demo_mode_enabled=settings.enable_demo_mode,
        github_oauth_configured=bool(settings.github_client_id and settings.github_client_secret),
    )


@router.get(
    "/github/start",
    response_model=GitHubStartResponse,
    dependencies=[Depends(rate_limit_dependency(auth_rate_limiter))],
)
def github_oauth_start(
    auth: tuple[AuthSession, User] | None = Depends(get_optional_auth),
    db: Session = Depends(get_db),
) -> GitHubStartResponse:
    user_id = auth[1].id if auth else None
    state = issue_oauth_state(db, user_id=user_id)
    authorize_url = GitHubClient.build_authorize_url(state)
    return GitHubStartResponse(authorize_url=authorize_url, state=state)


@router.get("/github/callback")
async def github_oauth_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    settings = get_settings()
    state_row = consume_oauth_state(db, state)

    gh = GitHubClient()
    access_token, scope = await gh.exchange_code_for_token(code)
    authed_gh = GitHubClient(access_token=access_token)
    gh_user = await authed_gh.get_authenticated_user()

    provider_user_id = str(gh_user["id"])
    github_login = str(gh_user["login"])
    email = str(gh_user.get("email") or f"{github_login}@users.noreply.github.com")
    display_name = str(gh_user.get("name") or github_login)

    user: User | None = None
    if state_row.user_id:
        user = db.get(User, state_row.user_id)
    if not user:
        user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, display_name=display_name, role="owner", status="active")
        db.add(user)
        db.flush()

    save_github_connection(
        db,
        user=user,
        provider_user_id=provider_user_id,
        github_login=github_login,
        access_token=access_token,
        permissions={"scope": scope},
    )
    raw_token, _ = create_user_session(db, user)
    db.commit()

    redirect = RedirectResponse(url=f"{settings.frontend_url.rstrip('/')}/onboarding?github=connected")
    _set_session_cookie(redirect, raw_token)
    return redirect


@router.post("/logout")
def logout(
    response: Response,
    auth: tuple[AuthSession, User] = Depends(require_auth),
    _: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    session, user = auth
    record_audit_event(
        db,
        action="auth.logout",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
    )
    db.delete(session)
    db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}
