"""Repository and indexing schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class GitHubRemoteRepoResponse(BaseModel):
    provider_repo_id: str
    owner: str
    name: str
    full_name: str
    description: str = ""
    primary_language: str | None = None
    default_branch: str = "main"
    visibility: str = "private"
    clone_url: str = ""
    permissions: dict[str, bool] = Field(default_factory=dict)


class RepositoryCreateRequest(BaseModel):
    connection_id: str | None = None
    provider_repo_id: str = Field(min_length=1, max_length=64)
    owner: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    full_name: str = Field(min_length=3, max_length=512)
    description: str = Field(default="", max_length=2000)
    primary_language: str | None = None
    default_branch: str = Field(default="main", min_length=1, max_length=128)
    visibility: str = Field(default="private", max_length=32)
    clone_url: str = Field(default="", max_length=1024)


class RepositoryResponse(BaseModel):
    id: str
    connection_id: str | None = None
    provider_repo_id: str
    owner: str
    name: str
    full_name: str
    description: str
    primary_language: str | None
    default_branch: str
    visibility: str
    is_demo: bool
    last_indexed_sha: str | None
    index_status: str
    created_at: datetime


class RepositoryIndexSummary(BaseModel):
    languages: dict[str, int] = Field(default_factory=dict)
    manifests: list[str] = Field(default_factory=list)
    test_commands: list[str] = Field(default_factory=list)
    entry_points: list[str] = Field(default_factory=list)
    key_directories: list[str] = Field(default_factory=list)
    readme_excerpt: str = ""
    excluded_count: int = 0


class RepositoryIndexResponse(BaseModel):
    id: str
    repository_id: str
    commit_sha: str
    status: str
    file_count: int
    summary: RepositoryIndexSummary
    indexed_at: datetime


class IndexedFileResponse(BaseModel):
    id: str
    path: str
    language: str
    size_bytes: int
    content_hash: str
    symbols: list[dict[str, Any]] = Field(default_factory=list)
    excluded_reason: str | None = None


class FilePreviewResponse(BaseModel):
    path: str
    language: str
    content_hash: str
    size_bytes: int
    content: str


class RepoFlowNode(BaseModel):
    id: str
    label: str
    path: str
    layer: str
    language: str
    symbol_count: int = 0
    symbols: list[str] = Field(default_factory=list)
    title: str = ""
    description: str = ""
    files: list[str] = Field(default_factory=list)
    stage: int = 0
    shape: Literal["triangle", "diamond", "rect", "cylinder", "hexagon"] = "rect"


class RepoFlowEdge(BaseModel):
    source: str
    target: str
    kind: str
    label: str = ""


class RepoFlowStage(BaseModel):
    index: int
    key: str
    title: str
    subtitle: str = ""


class RepositoryFlowResponse(BaseModel):
    repository_id: str
    full_name: str
    commit_sha: str
    title: str = ""
    summary: str = ""
    generation_mode: Literal["ai_synthesized", "static_ast"] = "static_ast"
    ai_provider: str | None = None
    ai_model: str | None = None
    node_count: int
    edge_count: int
    layers: dict[str, str]
    stages: list[RepoFlowStage] = Field(default_factory=list)
    nodes: list[RepoFlowNode]
    edges: list[RepoFlowEdge]
    mermaid_diagram: str


class IDEFileSaveRequest(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(default="", max_length=512_000)


class IDEFileSaveResponse(BaseModel):
    path: str
    size_bytes: int
    content_hash: str
    status: str = "saved"


class IDERunRequest(BaseModel):
    mode: Literal["test_suite", "python_file"] = "test_suite"
    file_path: str | None = Field(default=None, max_length=512)


class IDERunResponse(BaseModel):
    status: str
    command: list[str]
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int
    provider_name: str
    unsafe: bool


class IDEAssistantRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=4000)
    active_file_path: str | None = Field(default=None, max_length=512)
    active_file_content: str = Field(default="", max_length=64_000)
    mode: Literal["edit", "explain", "fix", "tests"] = "edit"


class IDEAssistantResponse(BaseModel):
    summary: str
    explanation: str
    target_file: str = ""
    proposed_content: str | None = None
    automate_task_prompt: str = ""
    provider_name: str = ""
    model_name: str = ""
    latency_ms: int = 0
