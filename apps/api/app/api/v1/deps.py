"""FastAPI dependencies for cookie session authentication, CSRF, and authorization."""

from __future__ import annotations

import hmac

from fastapi import Cookie, Depends, Header
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.models.entities import AuthSession, User
from app.services.auth_service import get_session_and_user

SESSION_COOKIE_NAME = "codemind_session"


def get_optional_auth(
    db: Session = Depends(get_db),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> tuple[AuthSession, User] | None:
    return get_session_and_user(db, session_cookie)


def require_auth(
    auth: tuple[AuthSession, User] | None = Depends(get_optional_auth),
) -> tuple[AuthSession, User]:
    if not auth:
        raise AppError("unauthorized", "Authentication required.", 401)
    return auth


def require_user(auth: tuple[AuthSession, User] = Depends(require_auth)) -> User:
    return auth[1]


def require_csrf(
    auth: tuple[AuthSession, User] = Depends(require_auth),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> User:
    session, user = auth
    if not x_csrf_token or not hmac.compare_digest(session.csrf_token, x_csrf_token):
        raise AppError("csrf_invalid", "Missing or invalid CSRF token.", 403)
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role not in {"owner", "admin"}:
        raise AppError("forbidden", "Owner or admin role required.", 403)
    return user
