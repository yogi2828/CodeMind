"""Artifact persistence with SHA-256 checksums and secret redaction."""

from __future__ import annotations

import hashlib
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import redact_secrets
from app.models.entities import Artifact


def save_text_artifact(
    db: Session,
    *,
    task_id: str,
    kind: str,
    name: str,
    content: str,
) -> Artifact:
    """Persist a sanitized text artifact on disk and record metadata in DB."""
    settings = get_settings()
    base_dir = settings.resolve_storage_path(settings.artifact_storage_path) / task_id
    base_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(name).name
    target = base_dir / safe_name
    clean_content = redact_secrets(content)
    encoded = clean_content.encode("utf-8", errors="replace")
    target.write_bytes(encoded)
    checksum = hashlib.sha256(encoded).hexdigest()

    artifact = Artifact(
        task_id=task_id,
        kind=kind,
        name=safe_name,
        storage_ref=str(target),
        checksum=checksum,
        size_bytes=len(encoded),
    )
    db.add(artifact)
    db.flush()
    return artifact


def read_artifact_content(artifact: Artifact) -> str:
    """Safely read stored artifact text."""
    settings = get_settings()
    base_dir = settings.resolve_storage_path(settings.artifact_storage_path).resolve()
    target = Path(artifact.storage_ref).resolve()
    try:
        target.relative_to(base_dir)
    except ValueError as exc:
        raise AppError("forbidden_artifact_path", "Artifact path outside storage root.", 403) from exc
    if not target.exists():
        raise AppError("not_found", "Artifact file not found on disk.", 404)
    return target.read_text(encoding="utf-8", errors="replace")


def delete_artifact_record(db: Session, artifact: Artifact) -> None:
    """Safely delete an artifact file from disk and remove its DB row."""
    settings = get_settings()
    base_dir = settings.resolve_storage_path(settings.artifact_storage_path).resolve()
    target = Path(artifact.storage_ref).resolve()
    try:
        target.relative_to(base_dir)
        if target.exists() and target.is_file():
            target.unlink()
    except ValueError:
        pass
    db.delete(artifact)
    db.commit()
