"""Shared test fixtures with isolated temporary database and storage paths."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.agents.llm_provider import LLMHealthStatus, LLMProvider, LLMResponse
from app.core.config import get_settings
from app.db.session import Base


class FakeLLMProvider(LLMProvider):
    """Deterministic LLM double for CI and integration tests."""

    provider_name = "fake_ollama"
    model_name = "qwen2.5-coder:7b"

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, str]] = []

    async def health_check(self) -> LLMHealthStatus:
        return LLMHealthStatus(
            ok=True,
            provider=self.provider_name,
            model_name=self.model_name,
            latency_ms=5,
            available_models=[self.model_name],
            message="Fake LLM ready",
        )

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
    ) -> LLMResponse:
        self.calls.append({"system": system_prompt, "user": user_prompt})
        content = self._responses.pop(0) if self._responses else "{}"
        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            latency_ms=12,
            prompt_tokens=100,
            completion_tokens=80,
            raw_usage={"prompt_tokens": 100, "completion_tokens": 80},
        )


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    db_path = tmp_path / "test_codemind.db"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ENABLE_DEMO_MODE", "true")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("APP_SECRET_KEY", "test-secret-key-32-chars-minimum-01")
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv("ARTIFACT_STORAGE_PATH", str(tmp_path / "artifacts"))
    monkeypatch.setenv("WORKSPACE_STORAGE_PATH", str(tmp_path / "workspaces"))
    monkeypatch.setenv("REPO_CACHE_PATH", str(tmp_path / "repos"))
    monkeypatch.setenv("SANDBOX_PROVIDER", "local_unsafe")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", "")
    get_settings.cache_clear()
    from app.core.rate_limit import auth_rate_limiter, pr_rate_limiter, task_rate_limiter

    auth_rate_limiter.reset()
    task_rate_limiter.reset()
    pr_rate_limiter.reset()

    # Re-bind engine and SessionLocal for isolated DB
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    import app.db.session as db_session
    import app.models  # noqa: F401

    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(test_engine, "connect")
    def _pragma(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    db_session.engine = test_engine
    db_session.SessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=test_engine)

    # Also patch modules importing SessionLocal directly
    import app.api.v1.tasks as tasks_api
    tasks_api.SessionLocal = db_session.SessionLocal

    yield tmp_path

    test_engine.dispose()
    get_settings.cache_clear()
    from app.core.rate_limit import auth_rate_limiter, pr_rate_limiter, task_rate_limiter

    auth_rate_limiter.reset()
    task_rate_limiter.reset()
    pr_rate_limiter.reset()
    _ = os.environ


@pytest.fixture()
def client(isolated_env: Path) -> Generator[TestClient, None, None]:
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
