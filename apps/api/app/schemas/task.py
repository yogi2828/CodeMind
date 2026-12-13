"""Task, event, diff, approval, security, and PR schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.agents import ImplementationPlan


class TaskCreateRequest(BaseModel):
    repository_id: str
    title: str = Field(min_length=3, max_length=255)
    prompt: str = Field(min_length=5, max_length=15000)
    base_branch: str | None = Field(default=None, max_length=128)
    issue_url: str | None = Field(default=None, max_length=1024)
    auto_start: bool = Field(default=True)


class TaskResponse(BaseModel):
    id: str
    repository_id: str
    repository_name: str | None = None
    title: str
    prompt: str
    issue_url: str | None
    base_branch: str
    base_sha: str | None
    working_branch: str | None
    status: str
    current_stage: str
    debug_attempts: int
    max_debug_retries: int
    cancellation_requested: bool
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class TaskEventResponse(BaseModel):
    seq: int
    event_id: str
    task_id: str
    type: str
    actor: dict[str, str]
    stage: str
    summary: str
    data_ref: str | None
    correlation_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime


class PlanResponse(BaseModel):
    id: str
    task_id: str
    version: int
    plan: ImplementationPlan
    approval_status: str
    comment: str | None
    created_at: datetime
    approved_at: datetime | None


class PlanApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    comment: str | None = Field(default=None, max_length=2000)


class ChangeApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    comment: str | None = Field(default=None, max_length=2000)
    override_security_block: bool = False


class DiffResponse(BaseModel):
    task_id: str
    branch: str | None
    base_sha: str | None
    changed_files: list[str] = Field(default_factory=list)
    diff_stat: dict[str, int] = Field(default_factory=dict)
    diff_text: str = ""


class TestRunResponse(BaseModel):
    id: str
    status: str
    commands: list[str]
    counts: dict[str, int]
    failure_summaries: list[str]
    environment: dict[str, Any]
    duration_ms: int
    stdout_ref: str | None
    stderr_ref: str | None
    created_at: datetime


class FindingResponse(BaseModel):
    id: str
    category: str
    rule_id: str
    severity: str
    file_path: str
    line_start: int
    line_end: int
    description: str
    remediation: str
    status: str
    created_at: datetime


class ArtifactResponse(BaseModel):
    id: str
    kind: str
    name: str
    checksum: str
    size_bytes: int
    created_at: datetime


class PullRequestCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=512)
    body: str = Field(min_length=1, max_length=30000)
    draft: bool = True
    idempotency_key: str = Field(min_length=8, max_length=128)


class PullRequestResponse(BaseModel):
    id: str
    task_id: str
    provider_pr_id: str
    url: str
    number: int
    title: str
    body: str
    base_branch: str
    head_branch: str
    draft: bool
    status: str
    created_at: datetime


class AgentRunResponse(BaseModel):
    id: str
    agent_name: str
    prompt_version: str
    model_provider: str
    model_name: str
    status: str
    rationale: str
    usage: dict[str, Any]
    started_at: datetime
    completed_at: datetime | None


class ToolExecutionResponse(BaseModel):
    id: str
    tool_name: str
    input_summary: str
    output_summary: str
    exit_code: int | None
    status: str
    duration_ms: int
    created_at: datetime


class AuditEventResponse(BaseModel):
    id: str
    task_id: str | None
    user_id: str | None
    actor_type: str
    actor_id: str
    action: str
    metadata: dict[str, Any]
    created_at: datetime
