"""Authentication, CSRF, OAuth state, token encryption, and webhook signature tests."""

from __future__ import annotations

import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from sqlalchemy import select

import app.db.session as db_session
from app.core.security import verify_github_webhook_signature
from app.models.entities import GitHubConnection, User
from app.services.auth_service import (
    consume_oauth_state,
    issue_oauth_state,
    save_github_connection,
)


def test_health_and_readiness(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"


def test_demo_login_csrf_and_logout(client: TestClient) -> None:
    # Unauthenticated check
    me_before = client.get("/api/v1/auth/me")
    assert me_before.status_code == 200
    assert me_before.json()["authenticated"] is False

    # Demo login sets HttpOnly cookie and returns CSRF token
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"display_name": "Test Dev", "email": "dev@example.com"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]
    assert csrf

    # Mutation without CSRF fails
    no_csrf = client.post("/api/v1/repositories/demo")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_invalid"

    # Logout with valid CSRF succeeds
    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200

    me_after = client.get("/api/v1/auth/me")
    assert me_after.json()["authenticated"] is False


def test_oauth_state_single_use_and_tamper(client: TestClient) -> None:
    db = db_session.SessionLocal()
    try:
        state = issue_oauth_state(db, user_id=None)
        consumed = consume_oauth_state(db, state)
        assert consumed is not None

        # Replay fails
        try:
            consume_oauth_state(db, state)
            raise AssertionError("Replay should fail")
        except Exception as exc:
            assert "invalid_oauth_state" in str(getattr(exc, "code", exc))

        # Tampered state fails
        try:
            consume_oauth_state(db, "tampered-state")
            raise AssertionError("Tampered state should fail")
        except Exception as exc:
            assert "invalid_oauth_state" in str(getattr(exc, "code", exc))
    finally:
        db.close()


def test_github_token_encrypted_and_redacted(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"display_name": "Sec Dev", "email": "sec@example.com"},
    )
    csrf = login.json()["csrf_token"]
    secret_token = "gho_super_secret_token_1234567890"

    db = db_session.SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == "sec@example.com"))
        assert user is not None
        conn = save_github_connection(
            db,
            user=user,
            provider_user_id="999",
            github_login="sec-dev",
            access_token=secret_token,
            permissions={"scope": "repo"},
        )
        # Stored encrypted_token must NOT match plaintext
        assert conn.encrypted_token != secret_token
        assert secret_token not in conn.encrypted_token
    finally:
        db.close()

    # API response never exposes token
    conns = client.get("/api/v1/github/connections")
    assert conns.status_code == 200
    assert secret_token not in conns.text
    conn_id = conns.json()[0]["id"]

    # Disconnect revokes and wipes token
    disc = client.delete(f"/api/v1/github/connections/{conn_id}", headers={"X-CSRF-Token": csrf})
    assert disc.status_code == 200
    db = db_session.SessionLocal()
    try:
        refreshed = db.get(GitHubConnection, conn_id)
        assert refreshed is not None
        assert refreshed.status == "revoked"
        assert refreshed.encrypted_token == ""
    finally:
        db.close()


def test_webhook_hmac_verification(client: TestClient) -> None:
    body = json.dumps({"action": "opened"}).encode("utf-8")
    good_sig = "sha256=" + hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    assert verify_github_webhook_signature(body, good_sig, "test-webhook-secret") is True
    assert verify_github_webhook_signature(body, "sha256=bad", "test-webhook-secret") is False

    bad_res = client.post(
        "/api/v1/github/webhooks",
        content=body,
        headers={"X-Hub-Signature-256": "sha256=bad", "X-GitHub-Event": "issues"},
    )
    assert bad_res.status_code == 401

    good_res = client.post(
        "/api/v1/github/webhooks",
        content=body,
        headers={"X-Hub-Signature-256": good_sig, "X-GitHub-Event": "issues"},
    )
    assert good_res.status_code == 200


def test_issue_lookup_validation_and_demo_branches(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"display_name": "Branch Dev", "email": "branch@example.com"},
    )
    csrf = login.json()["csrf_token"]
    repo = client.post("/api/v1/repositories/demo", headers={"X-CSRF-Token": csrf}).json()

    branches = client.get(f"/api/v1/repositories/{repo['id']}/branches")
    assert branches.status_code == 200
    assert branches.json() == ["main"]

    bad_issue = client.get("/api/v1/github/issue-lookup?url=https://evil.example.com/a/b/issues/1")
    assert bad_issue.status_code == 400
    assert bad_issue.json()["error"]["code"] == "invalid_issue_url"
