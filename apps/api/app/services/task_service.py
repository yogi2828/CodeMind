"""Task lifecycle, approval gates, workflow execution, and idempotent PR creation."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import (
    GraphContext,
    build_phase1_graph,
    build_phase2_graph,
    build_user_llm_provider,
    load_user_ai_and_execution_settings,
)
from app.agents.llm_provider import LLMProvider
from app.audit.service import emit_task_event, record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import validate_git_ref_name, validate_safe_http_url
from app.execution.sandbox import SandboxLimits
from app.integrations.github.client import GitHubClient
from app.models.entities import (
    Approval,
    Finding,
    GitHubConnection,
    Patch,
    Plan,
    PullRequest,
    Repository,
    Task,
    TestRun,
    User,
    Workspace,
)
from app.schemas.common import TERMINAL_STATUSES, TaskStatus
from app.schemas.task import (
    ChangeApprovalRequest,
    PlanApprovalRequest,
    PullRequestCreateRequest,
    TaskCreateRequest,
)
from app.services.auth_service import get_decrypted_github_token
from app.services.repository_service import get_owned_repository
from app.workspaces.manager import WorkspaceManager

logger = logging.getLogger(__name__)


def get_owned_task(db: Session, user: User, task_id: str) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if not task:
        raise AppError("not_found", "Task not found.", 404)
    return task


def create_task(db: Session, user: User, payload: TaskCreateRequest) -> Task:
    repo = get_owned_repository(db, user, payload.repository_id)
    _, exec_cfg = load_user_ai_and_execution_settings(db, user.id)
    base_branch = validate_git_ref_name(payload.base_branch or repo.default_branch or "main")
    safe_issue_url = (
        validate_safe_http_url(payload.issue_url, allow_localhost=False, field_name="Issue URL")
        if payload.issue_url
        else None
    )

    task = Task(
        user_id=user.id,
        repository_id=repo.id,
        title=payload.title.strip(),
        prompt=payload.prompt.strip(),
        issue_url=safe_issue_url,
        base_branch=base_branch,
        status=TaskStatus.QUEUED,
        current_stage=TaskStatus.QUEUED,
        max_debug_retries=int(exec_cfg.get("max_debug_retries", 2)),
    )
    db.add(task)
    db.flush()

    emit_task_event(
        db,
        task_id=task.id,
        event_type="task.created",
        actor_type="user",
        actor_id=user.id,
        stage=TaskStatus.QUEUED,
        summary=f"Task created for {repo.full_name} (base: {base_branch}).",
    )
    record_audit_event(
        db,
        action="task.created",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        task_id=task.id,
        metadata={"repository": repo.full_name, "base_branch": base_branch},
    )
    db.commit()
    db.refresh(task)
    return task


def cancel_task(db: Session, user: User, task_id: str) -> Task:
    task = get_owned_task(db, user, task_id)
    if task.status in TERMINAL_STATUSES:
        raise AppError("invalid_state", f"Cannot cancel task in terminal state '{task.status}'.", 409)

    task.cancellation_requested = True
    task.status = TaskStatus.CANCELLED
    task.current_stage = TaskStatus.CANCELLED
    emit_task_event(
        db,
        task_id=task.id,
        event_type="task.cancelled",
        actor_type="user",
        actor_id=user.id,
        stage=TaskStatus.CANCELLED,
        summary="Task cancelled by user.",
    )
    record_audit_event(
        db,
        action="task.cancelled",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        task_id=task.id,
    )
    db.commit()
    db.refresh(task)
    return task


def delete_owned_task(db: Session, user: User, task_id: str) -> None:
    """Delete an owned task along with its workspace and artifact files."""
    import shutil
    from pathlib import Path

    task = get_owned_task(db, user, task_id)
    settings = get_settings()
    ws_dir = settings.resolve_storage_path(settings.workspace_storage_path) / task.id
    if ws_dir.exists():
        shutil.rmtree(ws_dir, ignore_errors=True)
    art_dir = settings.resolve_storage_path(settings.artifact_storage_path) / task.id
    if art_dir.exists():
        shutil.rmtree(art_dir, ignore_errors=True)
    for ws in db.scalars(select(Workspace).where(Workspace.task_id == task.id)):
        p = Path(ws.path_ref)
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)

    title = task.title
    db.delete(task)
    record_audit_event(
        db,
        action="task.deleted",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"deleted_task_id": task_id, "title": title},
    )
    db.commit()


def _build_graph_context(
    db: Session,
    user: User,
    task: Task,
    llm_override: LLMProvider | None = None,
) -> GraphContext:
    repo = db.get(Repository, task.repository_id)
    if not repo:
        raise AppError("not_found", "Task repository not found.", 404)
    _, exec_cfg = load_user_ai_and_execution_settings(db, user.id)
    settings = get_settings()
    llm = llm_override or build_user_llm_provider(db, user.id)
    limits = SandboxLimits(
        cpu_limit=float(exec_cfg.get("cpu_limit", settings.sandbox_cpu_limit)),
        memory_limit=str(exec_cfg.get("memory_limit", settings.sandbox_memory_limit)),
        timeout_seconds=int(exec_cfg.get("timeout_seconds", settings.sandbox_timeout_seconds)),
    )
    return GraphContext(
        db=db,
        task=task,
        repo=repo,
        user=user,
        llm=llm,
        sandbox_provider_name=str(exec_cfg.get("sandbox_provider", settings.sandbox_provider)),
        limits=limits,
        network_enabled=bool(exec_cfg.get("network_enabled", False)),
    )


async def run_task_phase1(
    db: Session,
    user: User,
    task_id: str,
    llm_override: LLMProvider | None = None,
) -> Task:
    """Execute Phase 1 (Repository Analysis -> Planning -> Awaiting Plan Approval)."""
    task = get_owned_task(db, user, task_id)
    if task.status not in {TaskStatus.QUEUED, TaskStatus.FAILED, TaskStatus.PLANNING}:
        raise AppError("invalid_state", f"Task cannot start Phase 1 from status '{task.status}'.", 409)

    task.error_message = None
    db.commit()

    ctx = _build_graph_context(db, user, task, llm_override=llm_override)
    graph = build_phase1_graph(ctx)
    try:
        await graph.ainvoke({})
    except AppError as exc:
        task.status = TaskStatus.FAILED
        task.error_message = exc.message
        emit_task_event(
            db,
            task_id=task.id,
            event_type="task.failed",
            actor_type="system",
            actor_id="orchestrator",
            stage=task.current_stage,
            summary=exc.message,
        )
        db.commit()
    except Exception as exc:
        logger.exception("Unexpected error during Phase 1 for task %s", task.id)
        task.status = TaskStatus.FAILED
        task.error_message = str(exc)
        emit_task_event(
            db,
            task_id=task.id,
            event_type="task.failed",
            actor_type="system",
            actor_id="orchestrator",
            stage=task.current_stage,
            summary=f"Workflow error: {exc}",
        )
        db.commit()
    db.refresh(task)
    return task


async def run_task_phase2(
    db: Session,
    user: User,
    task_id: str,
    llm_override: LLMProvider | None = None,
) -> Task:
    """Execute Phase 2 (Implementation -> Testing -> Bounded Debugging -> Security -> Review)."""
    task = get_owned_task(db, user, task_id)
    if task.status not in {TaskStatus.IMPLEMENTATION, TaskStatus.FAILED}:
        raise AppError("invalid_state", f"Task cannot run Phase 2 from status '{task.status}'.", 409)

    approved_plan = db.scalar(
        select(Plan)
        .where(Plan.task_id == task.id, Plan.approval_status == "approved")
        .order_by(Plan.version.desc())
    )
    if not approved_plan:
        raise AppError("plan_not_approved", "Explicit plan approval is required before implementation.", 403)

    task.error_message = None
    db.commit()

    ctx = _build_graph_context(db, user, task, llm_override=llm_override)
    graph = build_phase2_graph(ctx)
    try:
        await graph.ainvoke({})
    except AppError as exc:
        task.status = TaskStatus.FAILED
        task.error_message = exc.message
        emit_task_event(
            db,
            task_id=task.id,
            event_type="task.failed",
            actor_type="system",
            actor_id="orchestrator",
            stage=task.current_stage,
            summary=exc.message,
        )
        db.commit()
    except Exception as exc:
        logger.exception("Unexpected error during Phase 2 for task %s", task.id)
        task.status = TaskStatus.FAILED
        task.error_message = str(exc)
        emit_task_event(
            db,
            task_id=task.id,
            event_type="task.failed",
            actor_type="system",
            actor_id="orchestrator",
            stage=task.current_stage,
            summary=f"Workflow error: {exc}",
        )
        db.commit()
    db.refresh(task)
    return task


def approve_plan(db: Session, user: User, task_id: str, payload: PlanApprovalRequest) -> Task:
    task = get_owned_task(db, user, task_id)
    if task.status != TaskStatus.AWAITING_PLAN_APPROVAL:
        raise AppError("invalid_state", "Task is not awaiting plan approval.", 409)

    plan = db.scalar(select(Plan).where(Plan.task_id == task.id).order_by(Plan.version.desc()))
    if not plan:
        raise AppError("not_found", "No plan found for task.", 404)

    plan.approval_status = payload.decision
    plan.comment = payload.comment
    if payload.decision == "approved":
        plan.approved_by = user.id
        plan.approved_at = datetime.now(UTC)
        task.status = TaskStatus.IMPLEMENTATION
        task.current_stage = TaskStatus.IMPLEMENTATION
    elif payload.decision == "changes_requested":
        task.status = TaskStatus.PLANNING
        task.current_stage = TaskStatus.PLANNING
    else:
        task.status = TaskStatus.REJECTED
        task.current_stage = TaskStatus.REJECTED

    db.add(
        Approval(
            task_id=task.id,
            stage="plan",
            decision=payload.decision,
            user_id=user.id,
            comment=payload.comment,
        )
    )
    emit_task_event(
        db,
        task_id=task.id,
        event_type="approval.recorded",
        actor_type="user",
        actor_id=user.id,
        stage=task.current_stage,
        summary=f"Plan {payload.decision}" + (f": {payload.comment}" if payload.comment else "."),
    )
    record_audit_event(
        db,
        action=f"plan.{payload.decision}",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        task_id=task.id,
        metadata={"plan_version": plan.version, "comment": payload.comment or ""},
    )
    db.commit()
    db.refresh(task)
    return task


def approve_changes(db: Session, user: User, task_id: str, payload: ChangeApprovalRequest) -> Task:
    task = get_owned_task(db, user, task_id)
    if task.status != TaskStatus.AWAITING_CHANGE_APPROVAL:
        raise AppError("invalid_state", "Task is not awaiting change approval.", 409)

    if payload.decision == "approved":
        blocking_findings = list(
            db.scalars(
                select(Finding).where(
                    Finding.task_id == task.id,
                    Finding.category == "security",
                    Finding.severity.in_(["critical", "high"]),
                    Finding.status == "open",
                )
            )
        )
        if blocking_findings and not payload.override_security_block:
            raise AppError(
                "security_block_active",
                (
                    f"{len(blocking_findings)} critical/high security finding(s) block PR approval "
                    "unless explicitly overridden."
                ),
                409,
            )
        if blocking_findings and payload.override_security_block:
            for f in blocking_findings:
                f.status = "overridden"
            db.add(
                Approval(
                    task_id=task.id,
                    stage="security_override",
                    decision="approved",
                    user_id=user.id,
                    comment=payload.comment or "Explicit security block override",
                )
            )
            record_audit_event(
                db,
                action="security.block_overridden",
                actor_type="user",
                actor_id=user.id,
                user_id=user.id,
                task_id=task.id,
                metadata={"count": len(blocking_findings)},
            )
        task.status = TaskStatus.READY_FOR_PR
        task.current_stage = TaskStatus.READY_FOR_PR
    elif payload.decision == "changes_requested":
        task.status = TaskStatus.IMPLEMENTATION
        task.current_stage = TaskStatus.IMPLEMENTATION
    else:
        task.status = TaskStatus.REJECTED
        task.current_stage = TaskStatus.REJECTED

    db.add(
        Approval(
            task_id=task.id,
            stage="changes",
            decision=payload.decision,
            user_id=user.id,
            comment=payload.comment,
        )
    )
    emit_task_event(
        db,
        task_id=task.id,
        event_type="approval.recorded",
        actor_type="user",
        actor_id=user.id,
        stage=task.current_stage,
        summary=f"Changes {payload.decision}.",
    )
    record_audit_event(
        db,
        action=f"changes.{payload.decision}",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        task_id=task.id,
        metadata={"override_security": payload.override_security_block},
    )
    db.commit()
    db.refresh(task)
    return task


async def create_pull_request(
    db: Session,
    user: User,
    task_id: str,
    payload: PullRequestCreateRequest,
    github_client_override: GitHubClient | None = None,
) -> PullRequest:
    """Create a GitHub Pull Request (or local demo PR record) ONLY after explicit final approval."""
    task = get_owned_task(db, user, task_id)

    # Idempotency check
    existing_by_key = db.scalar(
        select(PullRequest).where(PullRequest.idempotency_key == payload.idempotency_key)
    )
    if existing_by_key:
        if existing_by_key.task_id != task.id:
            raise AppError("idempotency_conflict", "Idempotency key already used for another task.", 409)
        return existing_by_key

    existing_for_task = db.scalar(select(PullRequest).where(PullRequest.task_id == task.id))
    if existing_for_task:
        return existing_for_task

    if task.status != TaskStatus.READY_FOR_PR:
        raise AppError(
            "approval_required",
            "Pull request creation requires explicit final change approval (status must be ready_for_pr).",
            403,
        )

    final_approval = db.scalar(
        select(Approval).where(
            Approval.task_id == task.id,
            Approval.stage == "changes",
            Approval.decision == "approved",
        )
    )
    if not final_approval:
        raise AppError("approval_required", "Missing recorded final change approval.", 403)

    repo = get_owned_repository(db, user, task.repository_id)
    ws = db.scalar(select(Workspace).where(Workspace.task_id == task.id).order_by(Workspace.created_at.desc()))
    if not ws or not task.working_branch:
        raise AppError("missing_workspace", "Task workspace or working branch not found.", 409)

    if task.working_branch == repo.default_branch or not task.working_branch.startswith("codemind/task-"):
        raise AppError("forbidden_branch_push", "Refusing to create PR from default or invalid branch.", 403)

    latest_patch = db.scalar(select(Patch).where(Patch.task_id == task.id).order_by(Patch.created_at.desc()))
    if not latest_patch or not latest_patch.changed_files_json:
        raise AppError("no_changes", "Cannot create a pull request with empty diff.", 409)

    latest_test = db.scalar(select(TestRun).where(TestRun.task_id == task.id).order_by(TestRun.created_at.desc()))
    test_summary_line = (
        f"Tests: {latest_test.status} ({latest_test.counts_json})" if latest_test else "Tests: not_run"
    )
    enriched_body = (
        f"{payload.body.strip()}\n\n"
        f"---\n"
        f"- CodeMind Task ID: `{task.id}`\n"
        f"- Base Commit: `{task.base_sha or 'unknown'}`\n"
        f"- {test_summary_line}\n"
    )

    ws_manager = WorkspaceManager()
    from pathlib import Path

    if repo.is_demo:
        ws_manager.commit_and_push_task_branch(
            ws_dir=Path(ws.path_ref),
            branch_name=task.working_branch,
            default_branch=repo.default_branch,
            commit_message=payload.title,
            push=False,
        )
        pr_record = PullRequest(
            task_id=task.id,
            provider_pr_id=f"local-demo-{task.id[:8]}",
            url=f"local-demo://{repo.full_name}/pull/{task.id[:8]}",
            number=1,
            title=payload.title,
            body=enriched_body,
            base_branch=task.base_branch,
            head_branch=task.working_branch,
            draft=payload.draft,
            idempotency_key=payload.idempotency_key,
            status="local_demo_open",
        )
    else:
        if not repo.connection_id:
            raise AppError("github_required", "Repository has no connected GitHub account.", 400)
        conn = db.get(GitHubConnection, repo.connection_id)
        if not conn:
            raise AppError("github_required", "GitHub connection not found.", 400)
        token = get_decrypted_github_token(conn)
        remote_url = repo.clone_url
        if remote_url.startswith("https://") and "@" not in remote_url:
            remote_url = remote_url.replace("https://", f"https://x-access-token:{token}@", 1)

        ws_manager.commit_and_push_task_branch(
            ws_dir=Path(ws.path_ref),
            branch_name=task.working_branch,
            default_branch=repo.default_branch,
            commit_message=payload.title,
            remote_url=remote_url,
            push=True,
        )
        gh = github_client_override or GitHubClient(access_token=token)
        gh_pr = await gh.create_pull_request(
            owner=repo.owner,
            repo=repo.name,
            title=payload.title,
            body=enriched_body,
            head=task.working_branch,
            base=task.base_branch,
            draft=payload.draft,
        )
        pr_record = PullRequest(
            task_id=task.id,
            provider_pr_id=str(gh_pr.get("id", "")),
            url=str(gh_pr.get("html_url", "")),
            number=int(gh_pr.get("number", 0)),
            title=payload.title,
            body=enriched_body,
            base_branch=task.base_branch,
            head_branch=task.working_branch,
            draft=payload.draft,
            idempotency_key=payload.idempotency_key,
            status="open",
        )

    db.add(pr_record)
    task.status = TaskStatus.COMPLETED
    task.current_stage = TaskStatus.PR_CREATED
    emit_task_event(
        db,
        task_id=task.id,
        event_type="pr.created",
        actor_type="agent",
        actor_id="pr_agent",
        stage=TaskStatus.PR_CREATED,
        summary=f"Created PR #{pr_record.number}: {pr_record.title}",
        payload={"url": pr_record.url, "draft": pr_record.draft},
    )
    record_audit_event(
        db,
        action="pr.created",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        task_id=task.id,
        metadata={"url": pr_record.url, "head": pr_record.head_branch, "base": pr_record.base_branch},
    )
    db.commit()
    db.refresh(pr_record)
    return pr_record
