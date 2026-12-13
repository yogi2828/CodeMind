"""AI provider and execution settings endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import build_user_llm_provider, load_user_ai_and_execution_settings
from app.agents.llm_provider import build_llm_provider
from app.api.v1.deps import require_csrf, require_user
from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret, validate_safe_http_url
from app.db.session import get_db
from app.models.entities import AppSetting, User
from app.schemas.settings import (
    AISettingsPayload,
    AITestResponse,
    ExecutionSettingsPayload,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/ai", response_model=AISettingsPayload)
def get_ai_settings(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> AISettingsPayload:
    ai_cfg, _ = load_user_ai_and_execution_settings(db, user.id)
    return AISettingsPayload.model_validate(ai_cfg)


@router.put("/ai", response_model=AISettingsPayload)
def update_ai_settings(
    payload: AISettingsPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AISettingsPayload:
    settings = get_settings()
    if payload.ollama_base_url:
        validate_safe_http_url(payload.ollama_base_url, allow_localhost=True, field_name="Ollama URL")
    if payload.openai_compat_base_url:
        validate_safe_http_url(
            payload.openai_compat_base_url,
            allow_localhost=True,
            field_name="OpenAI-compatible URL",
        )
    row = db.scalar(select(AppSetting).where(AppSetting.user_id == user.id))
    stored = payload.model_dump(exclude={"api_key", "has_api_key"})
    existing_enc = (
        row.ai_settings_json.get("encrypted_api_key")
        if row and isinstance(row.ai_settings_json, dict)
        else None
    )
    if payload.api_key and payload.api_key.strip():
        stored["encrypted_api_key"] = encrypt_secret(payload.api_key.strip())
    elif existing_enc:
        stored["encrypted_api_key"] = existing_enc

    if not row:
        row = AppSetting(user_id=user.id, ai_settings_json=stored, execution_settings_json={})
        db.add(row)
    else:
        row.ai_settings_json = stored
    record_audit_event(
        db,
        action="settings.ai_updated",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"provider": payload.provider, "model_name": payload.model_name},
    )
    db.commit()
    has_key = bool(
        stored.get("encrypted_api_key")
        or (payload.provider == "gemini" and settings.gemini_api_key)
        or (payload.provider == "openai_compatible" and settings.openai_compat_api_key)
    )
    return AISettingsPayload.model_validate({**stored, "has_api_key": has_key})


@router.post("/ai/test", response_model=AITestResponse)
async def test_ai_connection(
    payload: AISettingsPayload | None = None,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> AITestResponse:
    settings = get_settings()
    if payload is None:
        provider = build_user_llm_provider(db, user.id, timeout_override=15)
    else:
        api_key = (payload.api_key or "").strip()
        if not api_key:
            row = db.scalar(select(AppSetting).where(AppSetting.user_id == user.id))
            if row and isinstance(row.ai_settings_json, dict) and row.ai_settings_json.get("encrypted_api_key"):
                try:
                    api_key = decrypt_secret(str(row.ai_settings_json["encrypted_api_key"]))
                except ValueError:
                    api_key = ""
        provider = build_llm_provider(
            provider=payload.provider,
            ollama_base_url=payload.ollama_base_url,
            openai_compat_base_url=payload.openai_compat_base_url,
            model_name=payload.model_name,
            timeout_seconds=min(payload.request_timeout_seconds, 15),
            context_window=payload.context_window,
            openai_api_key=api_key or settings.openai_compat_api_key,
            gemini_api_key=api_key or settings.gemini_api_key,
            gemini_base_url=settings.gemini_base_url,
        )
    status = await provider.health_check()
    return AITestResponse(
        ok=status.ok,
        provider=status.provider,
        model_name=status.model_name,
        latency_ms=status.latency_ms,
        available_models=status.available_models,
        message=status.message,
    )


@router.get("/execution", response_model=ExecutionSettingsPayload)
def get_execution_settings(
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> ExecutionSettingsPayload:
    _, exec_cfg = load_user_ai_and_execution_settings(db, user.id)
    return ExecutionSettingsPayload.model_validate(exec_cfg)


@router.put("/execution", response_model=ExecutionSettingsPayload)
def update_execution_settings(
    payload: ExecutionSettingsPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ExecutionSettingsPayload:
    row = db.scalar(select(AppSetting).where(AppSetting.user_id == user.id))
    if not row:
        row = AppSetting(user_id=user.id, ai_settings_json={}, execution_settings_json=payload.model_dump())
        db.add(row)
    else:
        row.execution_settings_json = payload.model_dump()
    record_audit_event(
        db,
        action="settings.execution_updated",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"sandbox_provider": payload.sandbox_provider},
    )
    db.commit()
    return payload
