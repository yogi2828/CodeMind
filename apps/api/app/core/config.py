"""Application configuration loaded from environment variables."""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    enable_demo_mode: bool = Field(default=True)
    enable_inline_worker: bool = Field(default=True)
    app_secret_key: str = Field(default="dev-only-secret-key-change-in-production-32bytes")
    database_url: str = Field(default="sqlite:///./codemind.db")
    frontend_url: str = Field(default="http://localhost:5173")
    backend_url: str = Field(default="http://localhost:8000")

    github_client_id: str = Field(default="")
    github_client_secret: str = Field(default="")
    github_oauth_scope: str = Field(default="read:user repo")
    github_app_id: str = Field(default="")
    github_webhook_secret: str = Field(default="")
    token_encryption_key: str = Field(default="")

    llm_provider: str = Field(default="ollama")
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_model: str = Field(default="codemind-engineer:latest")
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta")
    gemini_model: str = Field(default="gemini-2.5-flash")
    gemini_api_key: str = Field(default="")
    openai_compat_base_url: str = Field(default="")
    openai_compat_api_key: str = Field(default="")
    llm_request_timeout: int = Field(default=300, ge=5, le=1800)
    llm_context_window: int = Field(default=4096, ge=1024, le=131072)

    redis_url: str = Field(default="")
    artifact_storage_path: str = Field(default="./.codemind-artifacts")
    workspace_storage_path: str = Field(default="./.codemind-workspaces")
    repo_cache_path: str = Field(default="./.codemind-repos")

    sandbox_provider: str = Field(default="local_unsafe")
    sandbox_container_runtime: str = Field(default="podman")
    sandbox_image: str = Field(default="python:3.12-slim")
    sandbox_cpu_limit: float = Field(default=1.0, ge=0.25, le=16.0)
    sandbox_memory_limit: str = Field(default="2g")
    sandbox_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    max_debug_retries: int = Field(default=2, ge=0, le=5)
    log_level: str = Field(default="INFO")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production and self.frontend_url.startswith("https://")

    @property
    def cookie_samesite(self) -> Literal["lax", "none"]:
        if self.cookie_secure:
            fe_host = urlparse(self.frontend_url).hostname
            be_host = urlparse(self.backend_url).hostname
            if fe_host and be_host and fe_host != be_host:
                return "none"
        return "lax"

    @property
    def derived_fernet_key(self) -> bytes:
        """Return configured Fernet key or derive one locally in development."""
        if self.token_encryption_key:
            raw = self.token_encryption_key.encode("utf-8")
            # Validate 44-byte urlsafe base64 key or hash arbitrary string into 32 bytes
            try:
                decoded = base64.urlsafe_b64decode(raw)
                if len(decoded) == 32:
                    return raw
            except ValueError:
                pass  # noqa: S110
            digest = hashlib.sha256(raw).digest()
            return base64.urlsafe_b64encode(digest)

        digest = hashlib.sha256(f"codemind-token:{self.app_secret_key}".encode()).digest()
        return base64.urlsafe_b64encode(digest)

    @property
    def repo_root(self) -> Path:
        return Path(__file__).resolve().parents[4]

    def resolve_storage_path(self, configured: str) -> Path:
        path = Path(configured)
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
