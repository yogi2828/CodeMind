"""Shared schema types and workflow enums."""

from __future__ import annotations

from enum import StrEnum
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class TaskStatus(StrEnum):
    QUEUED = "queued"
    REPOSITORY_ANALYSIS = "repository_analysis"
    PLANNING = "planning"
    AWAITING_PLAN_APPROVAL = "awaiting_plan_approval"
    IMPLEMENTATION = "implementation"
    TESTING = "testing"
    DEBUGGING = "debugging"
    SECURITY_REVIEW = "security_review"
    CODE_REVIEW = "code_review"
    AWAITING_CHANGE_APPROVAL = "awaiting_change_approval"
    READY_FOR_PR = "ready_for_pr"
    PR_CREATED = "pr_created"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


TERMINAL_STATUSES = {
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.REJECTED,
}

ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.QUEUED: {TaskStatus.REPOSITORY_ANALYSIS, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.REPOSITORY_ANALYSIS: {TaskStatus.PLANNING, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.PLANNING: {TaskStatus.AWAITING_PLAN_APPROVAL, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.AWAITING_PLAN_APPROVAL: {
        TaskStatus.IMPLEMENTATION,
        TaskStatus.PLANNING,
        TaskStatus.REJECTED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.IMPLEMENTATION: {TaskStatus.TESTING, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.TESTING: {
        TaskStatus.DEBUGGING,
        TaskStatus.SECURITY_REVIEW,
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
    },
    TaskStatus.DEBUGGING: {TaskStatus.TESTING, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.SECURITY_REVIEW: {TaskStatus.CODE_REVIEW, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.CODE_REVIEW: {TaskStatus.AWAITING_CHANGE_APPROVAL, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.AWAITING_CHANGE_APPROVAL: {
        TaskStatus.READY_FOR_PR,
        TaskStatus.REJECTED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.READY_FOR_PR: {TaskStatus.PR_CREATED, TaskStatus.CANCELLED, TaskStatus.FAILED},
    TaskStatus.PR_CREATED: {TaskStatus.COMPLETED, TaskStatus.FAILED},
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: {TaskStatus.QUEUED, TaskStatus.REPOSITORY_ANALYSIS, TaskStatus.IMPLEMENTATION},
    TaskStatus.CANCELLED: set(),
    TaskStatus.REJECTED: set(),
}


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class HealthResponse(BaseModel):
    status: str
    environment: str
    version: str = "0.1.0"


class ReadinessResponse(BaseModel):
    status: str
    database: str
    worker_mode: str
    sandbox_provider: str
    sandbox_unsafe: bool
    demo_mode: bool
