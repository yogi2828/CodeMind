"""Standalone local worker loop for CodeMind tasks."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Allow running directly as `python apps/worker/main.py`
API_DIR = Path(__file__).resolve().parents[1] / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.entities import Task, User  # noqa: E402
from app.schemas.common import TaskStatus  # noqa: E402
from app.services.task_service import run_task_phase1, run_task_phase2  # noqa: E402

logger = logging.getLogger("codemind.worker")


async def poll_once() -> int:
    """Process at most one pending task per tick (laptop-friendly concurrency=1)."""
    db = SessionLocal()
    processed = 0
    try:
        task = db.scalar(
            select(Task)
            .where(Task.status.in_([TaskStatus.QUEUED, TaskStatus.IMPLEMENTATION]))
            .order_by(Task.created_at.asc())
        )
        if not task:
            return 0
        user = db.get(User, task.user_id)
        if not user:
            return 0
        if task.status == TaskStatus.QUEUED:
            logger.info("Worker picked up Phase 1 for task %s", task.id)
            await run_task_phase1(db, user, task.id)
            processed += 1
        elif task.status == TaskStatus.IMPLEMENTATION:
            logger.info("Worker picked up Phase 2 for task %s", task.id)
            await run_task_phase2(db, user, task.id)
            processed += 1
    finally:
        db.close()
    return processed


async def main_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("CodeMind local worker started (concurrency=1)")
    while True:
        try:
            count = await poll_once()
            await asyncio.sleep(0.5 if count else 2.0)
        except KeyboardInterrupt:
            logger.info("Worker shutting down")
            break
        except Exception:
            logger.exception("Worker loop error")
            await asyncio.sleep(3.0)


if __name__ == "__main__":
    asyncio.run(main_loop())
