"""Audit and task event recording services."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_var, redact_secrets
from app.models.entities import AuditEvent, TaskEvent


def record_audit_event(
    db: Session,
    *,
    action: str,
    actor_type: str,
    actor_id: str,
    user_id: str | None = None,
    task_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Persist an immutable audit event with redacted string values."""
    clean_meta: dict[str, Any] = {}
    for k, v in (metadata or {}).items():
        clean_meta[k] = redact_secrets(v) if isinstance(v, str) else v

    event = AuditEvent(
        task_id=task_id,
        user_id=user_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        metadata_json=clean_meta,
    )
    db.add(event)
    db.flush()
    return event


def emit_task_event(
    db: Session,
    *,
    task_id: str,
    event_type: str,
    actor_type: str,
    actor_id: str,
    stage: str,
    summary: str,
    data_ref: str | None = None,
    payload: dict[str, Any] | None = None,
) -> TaskEvent:
    """Persist a task timeline event for SSE streaming and history."""
    clean_summary = redact_secrets(summary)
    clean_payload: dict[str, Any] = {}
    for k, v in (payload or {}).items():
        clean_payload[k] = redact_secrets(v) if isinstance(v, str) else v

    event = TaskEvent(
        task_id=task_id,
        event_type=event_type,
        actor_type=actor_type,
        actor_id=actor_id,
        stage=stage,
        summary=clean_summary,
        data_ref=data_ref,
        correlation_id=correlation_id_var.get("-"),
        payload_json=clean_payload,
    )
    db.add(event)
    db.flush()
    return event
