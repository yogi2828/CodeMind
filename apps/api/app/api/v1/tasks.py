"""Task lifecycle, SSE event streaming, plans, diffs, tests, security, artifacts, and PR endpoints."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_csrf, require_user
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import pr_rate_limiter, rate_limit_dependency, task_rate_limiter
from app.db.session import SessionLocal, get_db
from app.models.entities import (
    AgentRun,
    Artifact,
    AuditEvent,
    Finding,
    Patch,
    Plan,
    PullRequest,
    Repository,
    Task,
    TaskEvent,
    TestRun,
    ToolExecution,
    User,
)
from app.schemas.agents import ImplementationPlan
from app.schemas.common import TERMINAL_STATUSES, PaginatedResponse, TaskStatus
from app.schemas.task import (
    AgentRunResponse,
    ArtifactResponse,
    AuditEventResponse,
    ChangeApprovalRequest,
    DiffResponse,
    FindingResponse,
    PlanApprovalRequest,
    PlanResponse,
    PullRequestCreateRequest,
    PullRequestResponse,
    TaskCreateRequest,
    TaskEventResponse,
    TaskResponse,
    TestRunResponse,
    ToolExecutionResponse,
)
from app.services.artifact_service import delete_artifact_record, read_artifact_content
from app.services.task_service import (
    approve_changes,
    approve_plan,
    cancel_task,
    create_pull_request,
    create_task,
    delete_owned_task,
    get_owned_task,
    run_task_phase1,
    run_task_phase2,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _to_task_response(t: Task, repo_name: str | None = None) -> TaskResponse:
    return TaskResponse(
        id=t.id,
        repository_id=t.repository_id,
        repository_name=repo_name,
        title=t.title,
        prompt=t.prompt,
        issue_url=t.issue_url,
        base_branch=t.base_branch,
        base_sha=t.base_sha,
        working_branch=t.working_branch,
        status=t.status,
        current_stage=t.current_stage,
        debug_attempts=t.debug_attempts,
        max_debug_retries=t.max_debug_retries,
        cancellation_requested=t.cancellation_requested,
        error_message=t.error_message,
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


async def _bg_run_phase1(user_id: str, task_id: str) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if user:
            await run_task_phase1(db, user, task_id)
    finally:
        db.close()


async def _bg_run_phase2(user_id: str, task_id: str) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if user:
            await run_task_phase2(db, user, task_id)
    finally:
        db.close()


@router.post(
    "",
    response_model=TaskResponse,
    dependencies=[Depends(rate_limit_dependency(task_rate_limiter))],
)
def create_task_endpoint(
    payload: TaskCreateRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = create_task(db, user, payload)
    repo = db.get(Repository, task.repository_id)
    if payload.auto_start and get_settings().enable_inline_worker:
        background_tasks.add_task(_bg_run_phase1, user.id, task.id)
    return _to_task_response(task, repo.full_name if repo else None)


@router.get("", response_model=PaginatedResponse[TaskResponse])
def list_tasks_endpoint(
    status: str | None = None,
    repository_id: str | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TaskResponse]:
    stmt = select(Task).where(Task.user_id == user.id)
    count_stmt = select(func.count(Task.id)).where(Task.user_id == user.id)
    if status:
        stmt = stmt.where(Task.status == status)
        count_stmt = count_stmt.where(Task.status == status)
    if repository_id:
        stmt = stmt.where(Task.repository_id == repository_id)
        count_stmt = count_stmt.where(Task.repository_id == repository_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(Task.title.ilike(like) | Task.prompt.ilike(like))
        count_stmt = count_stmt.where(Task.title.ilike(like) | Task.prompt.ilike(like))

    total = db.scalar(count_stmt) or 0
    rows = list(db.scalars(stmt.order_by(Task.created_at.desc()).limit(limit).offset(offset)))
    repo_ids = {r.repository_id for r in rows}
    repos = {
        r.id: r.full_name
        for r in db.scalars(select(Repository).where(Repository.id.in_(repo_ids)))
    } if repo_ids else {}

    return PaginatedResponse(
        items=[_to_task_response(r, repos.get(r.repository_id)) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/{task_id}", response_model=TaskResponse)
def get_task_endpoint(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = get_owned_task(db, user, task_id)
    repo = db.get(Repository, task.repository_id)
    return _to_task_response(task, repo.full_name if repo else None)


@router.post("/{task_id}/start", response_model=TaskResponse)
def start_or_resume_task_endpoint(
    task_id: str,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = get_owned_task(db, user, task_id)
    repo = db.get(Repository, task.repository_id)
    if task.status in {TaskStatus.QUEUED, TaskStatus.PLANNING}:
        background_tasks.add_task(_bg_run_phase1, user.id, task.id)
    elif task.status == TaskStatus.IMPLEMENTATION:
        background_tasks.add_task(_bg_run_phase2, user.id, task.id)
    elif task.status == TaskStatus.FAILED:
        approved_plan = db.scalar(
            select(Plan).where(Plan.task_id == task.id, Plan.approval_status == "approved")
        )
        if approved_plan:
            task.status = TaskStatus.IMPLEMENTATION
            db.commit()
            background_tasks.add_task(_bg_run_phase2, user.id, task.id)
        else:
            task.status = TaskStatus.QUEUED
            db.commit()
            background_tasks.add_task(_bg_run_phase1, user.id, task.id)
    else:
        raise AppError("invalid_state", f"Task in status '{task.status}' cannot be started.", 409)
    return _to_task_response(task, repo.full_name if repo else None)


@router.post("/{task_id}/cancel", response_model=TaskResponse)
def cancel_task_endpoint(
    task_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = cancel_task(db, user, task_id)
    repo = db.get(Repository, task.repository_id)
    return _to_task_response(task, repo.full_name if repo else None)


@router.delete("/{task_id}")
def delete_task_endpoint(
    task_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    delete_owned_task(db, user, task_id)
    return {"status": "deleted"}


def _format_event(ev: TaskEvent) -> TaskEventResponse:
    return TaskEventResponse(
        seq=ev.seq,
        event_id=ev.event_id,
        task_id=ev.task_id,
        type=ev.event_type,
        actor={"type": ev.actor_type, "id": ev.actor_id},
        stage=ev.stage,
        summary=ev.summary,
        data_ref=ev.data_ref,
        correlation_id=ev.correlation_id,
        payload=ev.payload_json or {},
        timestamp=ev.created_at,
    )


@router.get("/{task_id}/events")
async def stream_task_events(
    task_id: str,
    request: Request,
    stream: bool = Query(default=True),
    last_seq: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Stream task timeline events via SSE (with reconnect backfill) or return JSON snapshot."""
    task = get_owned_task(db, user, task_id)
    cursor_seq = last_seq
    if last_event_id and last_event_id.isdigit():
        cursor_seq = max(cursor_seq, int(last_event_id))

    if not stream:
        rows = list(
            db.scalars(
                select(TaskEvent)
                .where(TaskEvent.task_id == task.id, TaskEvent.seq > cursor_seq)
                .order_by(TaskEvent.seq.asc())
            )
        )
        return [_format_event(r) for r in rows]

    async def event_generator() -> AsyncGenerator[str, None]:
        nonlocal cursor_seq
        ticks = 0
        while True:
            if await request.is_disconnected():
                break
            poll_db = SessionLocal()
            try:
                rows = list(
                    poll_db.scalars(
                        select(TaskEvent)
                        .where(TaskEvent.task_id == task_id, TaskEvent.seq > cursor_seq)
                        .order_by(TaskEvent.seq.asc())
                    )
                )
                for ev in rows:
                    cursor_seq = ev.seq
                    data = _format_event(ev).model_dump_json()
                    yield f"id: {ev.seq}\nevent: {ev.event_type}\ndata: {data}\n\n"
                current_task = poll_db.get(Task, task_id)
                if current_task and current_task.status in TERMINAL_STATUSES and not rows:
                    yield f"event: stream.end\ndata: {json.dumps({'status': current_task.status})}\n\n"
                    break
            finally:
                poll_db.close()

            ticks += 1
            if ticks % 15 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{task_id}/plan", response_model=PlanResponse | None)
def get_task_plan(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PlanResponse | None:
    task = get_owned_task(db, user, task_id)
    plan = db.scalar(select(Plan).where(Plan.task_id == task.id).order_by(Plan.version.desc()))
    if not plan:
        return None
    return PlanResponse(
        id=plan.id,
        task_id=plan.task_id,
        version=plan.version,
        plan=ImplementationPlan.model_validate(plan.structured_json),
        approval_status=plan.approval_status,
        comment=plan.comment,
        created_at=plan.created_at,
        approved_at=plan.approved_at,
    )


@router.post("/{task_id}/plan/approval", response_model=TaskResponse)
def approve_plan_endpoint(
    task_id: str,
    payload: PlanApprovalRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = approve_plan(db, user, task_id, payload)
    repo = db.get(Repository, task.repository_id)
    if get_settings().enable_inline_worker:
        if task.status == TaskStatus.IMPLEMENTATION:
            background_tasks.add_task(_bg_run_phase2, user.id, task.id)
        elif task.status == TaskStatus.PLANNING:
            background_tasks.add_task(_bg_run_phase1, user.id, task.id)
    return _to_task_response(task, repo.full_name if repo else None)


@router.get("/{task_id}/diff", response_model=DiffResponse)
def get_task_diff(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> DiffResponse:
    task = get_owned_task(db, user, task_id)
    patch = db.scalar(select(Patch).where(Patch.task_id == task.id).order_by(Patch.created_at.desc()))
    if not patch:
        return DiffResponse(task_id=task.id, branch=task.working_branch, base_sha=task.base_sha)
    return DiffResponse(
        task_id=task.id,
        branch=task.working_branch,
        base_sha=task.base_sha,
        changed_files=patch.changed_files_json or [],
        diff_stat=patch.diff_stat_json or {},
        diff_text=patch.diff_text,
    )


@router.get("/{task_id}/tests", response_model=list[TestRunResponse])
def get_task_tests(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[TestRunResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(select(TestRun).where(TestRun.task_id == task.id).order_by(TestRun.created_at.desc()))
    )
    return [
        TestRunResponse(
            id=r.id,
            status=r.status,
            commands=r.commands_json or [],
            counts=r.counts_json or {},
            failure_summaries=r.failure_summaries_json or [],
            environment=r.environment_json or {},
            duration_ms=r.duration_ms,
            stdout_ref=r.stdout_ref,
            stderr_ref=r.stderr_ref,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{task_id}/security", response_model=list[FindingResponse])
def get_task_findings(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[FindingResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(select(Finding).where(Finding.task_id == task.id).order_by(Finding.created_at.asc()))
    )
    return [
        FindingResponse(
            id=r.id,
            category=r.category,
            rule_id=r.rule_id,
            severity=r.severity,
            file_path=r.file_path,
            line_start=r.line_start,
            line_end=r.line_end,
            description=r.description,
            remediation=r.remediation,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{task_id}/artifacts", response_model=list[ArtifactResponse])
def get_task_artifacts(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[ArtifactResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(select(Artifact).where(Artifact.task_id == task.id).order_by(Artifact.created_at.desc()))
    )
    return [
        ArtifactResponse(
            id=r.id,
            kind=r.kind,
            name=r.name,
            checksum=r.checksum,
            size_bytes=r.size_bytes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{task_id}/artifacts/{artifact_id}")
def get_task_artifact_content(
    task_id: str,
    artifact_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    task = get_owned_task(db, user, task_id)
    artifact = db.scalar(
        select(Artifact).where(Artifact.id == artifact_id, Artifact.task_id == task.id)
    )
    if not artifact:
        raise AppError("not_found", "Artifact not found.", 404)
    return {
        "id": artifact.id,
        "kind": artifact.kind,
        "name": artifact.name,
        "checksum": artifact.checksum,
        "content": read_artifact_content(artifact),
    }


@router.delete("/{task_id}/artifacts/{artifact_id}")
def delete_task_artifact_endpoint(
    task_id: str,
    artifact_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    task = get_owned_task(db, user, task_id)
    artifact = db.scalar(
        select(Artifact).where(Artifact.id == artifact_id, Artifact.task_id == task.id)
    )
    if not artifact:
        raise AppError("not_found", "Artifact not found.", 404)
    delete_artifact_record(db, artifact)
    return {"status": "deleted"}


@router.get("/{task_id}/agents", response_model=list[AgentRunResponse])
def get_task_agent_runs(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[AgentRunResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(select(AgentRun).where(AgentRun.task_id == task.id).order_by(AgentRun.started_at.asc()))
    )
    return [
        AgentRunResponse(
            id=r.id,
            agent_name=r.agent_name,
            prompt_version=r.prompt_version,
            model_provider=r.model_provider,
            model_name=r.model_name,
            status=r.status,
            rationale=r.rationale,
            usage=r.usage_json or {},
            started_at=r.started_at,
            completed_at=r.completed_at,
        )
        for r in rows
    ]


@router.get("/{task_id}/tools", response_model=list[ToolExecutionResponse])
def get_task_tool_executions(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[ToolExecutionResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(
            select(ToolExecution)
            .where(ToolExecution.task_id == task.id)
            .order_by(ToolExecution.created_at.asc())
        )
    )
    return [
        ToolExecutionResponse(
            id=r.id,
            tool_name=r.tool_name,
            input_summary=r.input_summary,
            output_summary=r.output_summary,
            exit_code=r.exit_code,
            status=r.status,
            duration_ms=r.duration_ms,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{task_id}/audit", response_model=list[AuditEventResponse])
def get_task_audit(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    task = get_owned_task(db, user, task_id)
    rows = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.task_id == task.id)
            .order_by(AuditEvent.created_at.asc())
        )
    )
    return [
        AuditEventResponse(
            id=r.id,
            task_id=r.task_id,
            user_id=r.user_id,
            actor_type=r.actor_type,
            actor_id=r.actor_id,
            action=r.action,
            metadata=r.metadata_json or {},
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/{task_id}/changes/approval", response_model=TaskResponse)
def approve_changes_endpoint(
    task_id: str,
    payload: ChangeApprovalRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = approve_changes(db, user, task_id, payload)
    repo = db.get(Repository, task.repository_id)
    if task.status == TaskStatus.IMPLEMENTATION and get_settings().enable_inline_worker:
        background_tasks.add_task(_bg_run_phase2, user.id, task.id)
    return _to_task_response(task, repo.full_name if repo else None)


@router.post(
    "/{task_id}/pull-request",
    response_model=PullRequestResponse,
    dependencies=[Depends(rate_limit_dependency(pr_rate_limiter))],
)
async def create_pr_endpoint(
    task_id: str,
    payload: PullRequestCreateRequest,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> PullRequestResponse:
    pr = await create_pull_request(db, user, task_id, payload)
    return PullRequestResponse(
        id=pr.id,
        task_id=pr.task_id,
        provider_pr_id=pr.provider_pr_id,
        url=pr.url,
        number=pr.number,
        title=pr.title,
        body=pr.body,
        base_branch=pr.base_branch,
        head_branch=pr.head_branch,
        draft=pr.draft,
        status=pr.status,
        created_at=pr.created_at,
    )


@router.get("/{task_id}/pull-request", response_model=PullRequestResponse | None)
def get_pr_endpoint(
    task_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PullRequestResponse | None:
    task = get_owned_task(db, user, task_id)
    pr = db.scalar(select(PullRequest).where(PullRequest.task_id == task.id))
    if not pr:
        return None
    return PullRequestResponse(
        id=pr.id,
        task_id=pr.task_id,
        provider_pr_id=pr.provider_pr_id,
        url=pr.url,
        number=pr.number,
        title=pr.title,
        body=pr.body,
        base_branch=pr.base_branch,
        head_branch=pr.head_branch,
        draft=pr.draft,
        status=pr.status,
        created_at=pr.created_at,
    )
