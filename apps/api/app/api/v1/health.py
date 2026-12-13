"""Health, readiness, and admin worker status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agents.graph import build_user_llm_provider, load_user_ai_and_execution_settings
from app.api.v1.deps import require_admin
from app.core.config import get_settings
from app.db.session import get_db
from app.execution.sandbox import get_sandbox_provider
from app.models.entities import AuditEvent, Task, User
from app.schemas.common import HealthResponse, PaginatedResponse, ReadinessResponse
from app.schemas.settings import WorkerStatusResponse
from app.schemas.task import AuditEventResponse

router = APIRouter(tags=["operations"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", environment=settings.app_env)


@router.get("/ready", response_model=ReadinessResponse)
def ready(db: Session = Depends(get_db)) -> ReadinessResponse:
    settings = get_settings()
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    sandbox = get_sandbox_provider()
    return ReadinessResponse(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        worker_mode="redis" if settings.redis_url else "local_db_worker",
        sandbox_provider=sandbox.provider_name,
        sandbox_unsafe=sandbox.is_unsafe,
        demo_mode=settings.enable_demo_mode,
    )


@router.get("/admin/worker-status", response_model=WorkerStatusResponse)
async def admin_worker_status(
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> WorkerStatusResponse:
    settings = get_settings()
    _, exec_cfg = load_user_ai_and_execution_settings(db, user.id)
    sandbox = get_sandbox_provider(str(exec_cfg.get("sandbox_provider", settings.sandbox_provider)))
    llm = build_user_llm_provider(db, user.id, timeout_override=5)
    llm_health = await llm.health_check()

    queue_depth = db.scalar(select(func.count(Task.id)).where(Task.status == "queued")) or 0
    active_tasks = (
        db.scalar(
            select(func.count(Task.id)).where(
                Task.status.in_(
                    [
                        "repository_analysis",
                        "planning",
                        "implementation",
                        "testing",
                        "debugging",
                        "security_review",
                        "code_review",
                    ]
                )
            )
        )
        or 0
    )
    failed_tasks = db.scalar(select(func.count(Task.id)).where(Task.status == "failed")) or 0

    return WorkerStatusResponse(
        worker_mode="redis" if settings.redis_url else "local_db_worker",
        queue_depth=int(queue_depth),
        active_tasks=int(active_tasks),
        failed_tasks=int(failed_tasks),
        sandbox_provider=sandbox.provider_name,
        sandbox_unsafe=sandbox.is_unsafe,
        container_runtime_available=(
            sandbox.is_available() if not sandbox.is_unsafe else False
        ),
        ollama_reachable=llm_health.ok,
    )


@router.get("/admin/audit-events", response_model=PaginatedResponse[AuditEventResponse])
def admin_audit_events(
    limit: int = 50,
    offset: int = 0,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventResponse]:
    total = db.scalar(select(func.count(AuditEvent.id)).where(AuditEvent.user_id == user.id)) or 0
    rows = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.user_id == user.id)
            .order_by(AuditEvent.created_at.desc())
            .limit(min(limit, 200))
            .offset(max(offset, 0))
        )
    )
    return PaginatedResponse(
        items=[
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
        ],
        total=int(total),
        limit=limit,
        offset=offset,
    )
