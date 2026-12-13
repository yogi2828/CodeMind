"""Settings and operations schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AISettingsPayload(BaseModel):
    provider: Literal["ollama", "gemini", "openai_compatible"] = "ollama"
    ollama_base_url: str = Field(default="http://localhost:11434", max_length=512)
    openai_compat_base_url: str = Field(default="", max_length=512)
    model_name: str = Field(default="codemind-engineer:latest", max_length=128)
    context_window: int = Field(default=4096, ge=1024, le=131072)
    request_timeout_seconds: int = Field(default=300, ge=5, le=1800)
    api_key: str | None = Field(default=None, max_length=512)
    has_api_key: bool = False


class AITestResponse(BaseModel):
    ok: bool
    provider: str
    model_name: str
    latency_ms: int
    available_models: list[str] = Field(default_factory=list)
    message: str


class ExecutionSettingsPayload(BaseModel):
    sandbox_provider: Literal["podman", "docker", "local_unsafe"] = "local_unsafe"
    cpu_limit: float = Field(default=1.0, ge=0.25, le=16.0)
    memory_limit: str = Field(default="2g", max_length=16)
    timeout_seconds: int = Field(default=300, ge=10, le=3600)
    max_debug_retries: int = Field(default=2, ge=0, le=5)
    network_enabled: bool = False
    artifact_retention_days: int = Field(default=30, ge=1, le=365)


class WorkerStatusResponse(BaseModel):
    worker_mode: str
    queue_depth: int
    active_tasks: int
    failed_tasks: int
    sandbox_provider: str
    sandbox_unsafe: bool
    container_runtime_available: bool
    ollama_reachable: bool
