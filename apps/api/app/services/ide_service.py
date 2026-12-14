"""IDE workspace service: safe file save, sandboxed execution, and AI Copilot pair programming."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from sqlalchemy.orm import Session

from app.agents.graph import build_user_llm_provider, load_user_ai_and_execution_settings
from app.agents.llm_provider import LLMProvider
from app.agents.prompts import UNTRUSTED_DATA_NOTICE, wrap_untrusted_content
from app.audit.service import record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.execution.sandbox import SandboxLimits, get_sandbox_provider
from app.models.entities import User
from app.repository_intelligence.indexer import resolve_safe_repo_path
from app.schemas.agents import AIIDEAssistantOutput
from app.schemas.repository import (
    IDEAssistantRequest,
    IDEAssistantResponse,
    IDEFileSaveResponse,
    IDERunResponse,
)
from app.services.repository_service import (
    get_owned_repository,
    index_repository,
    resolve_local_checkout_path,
)
from app.services.testing_service import discover_safe_test_command
from app.workspaces.manager import is_protected_path

IDE_COPILOT_SYSTEM_PROMPT = f"""You are CodeMind Copilot, an Antigravity-style autonomous IDE pair-programming agent.
{UNTRUSTED_DATA_NOTICE}

Analyze the user's request and active editor file safely inside the repository workspace:
- NEVER propose modifications to .git, .env, private keys, credentials, or CI secrets.
- For mode "explain": set `proposed_content` to null and give a concise, accurate explanation.
- For mode "edit", "fix", or "tests": return complete, clean updated source code in `proposed_content`
  targeting a safe relative file path inside `target_file`.
- Also provide `automate_task_prompt`: a crisp task description if the user wants to launch the full
  multi-agent LangGraph + Sandbox + Draft PR pipeline for this change.

Return ONLY valid JSON matching this schema:
{{
  "summary": "Short 1-sentence headline",
  "explanation": "Clear rationale and step-by-step details",
  "target_file": "relative/path/in/repo.py",
  "proposed_content": "complete updated file text or null",
  "automate_task_prompt": "Detailed engineering prompt suitable for full autonomous workflow"
}}"""


def save_ide_file(
    db: Session,
    user: User,
    repository_id: str,
    *,
    rel_path: str,
    content: str,
) -> IDEFileSaveResponse:
    """Safely save an editor buffer to the local repository checkout (protected paths enforced)."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, _ = resolve_local_checkout_path(db, repo)
    clean_rel = rel_path.replace("\\", "/").strip()
    while clean_rel.startswith("./"):
        clean_rel = clean_rel[2:]

    if is_protected_path(clean_rel):
        raise AppError(
            "protected_path",
            f"Editing protected path '{clean_rel}' is blocked from the IDE.",
            403,
        )

    target = resolve_safe_repo_path(checkout_path, clean_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    raw_bytes = content.encode("utf-8")
    target.write_bytes(raw_bytes)
    digest = hashlib.sha256(raw_bytes).hexdigest()

    record_audit_event(
        db,
        action="ide.file_saved",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={"repository_id": repo.id, "path": clean_rel, "size_bytes": len(raw_bytes)},
    )
    db.commit()
    index_repository(db, user, repo.id)
    return IDEFileSaveResponse(path=clean_rel, size_bytes=len(raw_bytes), content_hash=digest)


def run_ide_command(
    db: Session,
    user: User,
    repository_id: str,
    *,
    mode: str,
    file_path: str | None = None,
) -> IDERunResponse:
    """Execute allowlisted tests or a single Python file strictly inside SandboxProvider."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, _ = resolve_local_checkout_path(db, repo)
    _, exec_cfg = load_user_ai_and_execution_settings(db, user.id)
    settings = get_settings()
    sandbox_name = str(exec_cfg.get("sandbox_provider", settings.sandbox_provider))
    sandbox = get_sandbox_provider(sandbox_name)
    limits = SandboxLimits(
        cpu_limit=float(exec_cfg.get("cpu_limit", settings.sandbox_cpu_limit)),
        memory_limit=str(exec_cfg.get("memory_limit", settings.sandbox_memory_limit)),
        timeout_seconds=min(60, int(exec_cfg.get("timeout_seconds", settings.sandbox_timeout_seconds))),
    )

    command: list[str] | None = None
    if mode == "python_file":
        if not file_path or not file_path.strip().lower().endswith(".py"):
            raise AppError(
                "invalid_run_target",
                "Select a Python (.py) file to run directly, or use Run Test Suite.",
                400,
            )
        clean_rel = file_path.replace("\\", "/").strip()
        while clean_rel.startswith("./"):
            clean_rel = clean_rel[2:]
        resolved = resolve_safe_repo_path(checkout_path, clean_rel)
        if not resolved.exists() or not resolved.is_file():
            raise AppError("not_found", f"File '{clean_rel}' not found in repository.", 404)
        exe = sys.executable if sandbox.is_unsafe else "python"
        command = [exe, clean_rel]
    else:
        command = discover_safe_test_command(checkout_path)

    if not command:
        return IDERunResponse(
            status="not_run",
            command=[],
            exit_code=None,
            stdout="",
            stderr="No supported test runner configuration detected in this repository.",
            duration_ms=0,
            provider_name=sandbox.provider_name,
            unsafe=sandbox.is_unsafe,
        )

    res = sandbox.run_command(
        task_id=f"ide-{repo.id[:8]}",
        workspace_dir=checkout_path,
        command=command,
        limits=limits,
        network_enabled=False,
    )
    record_audit_event(
        db,
        action="ide.command_executed",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={
            "repository_id": repo.id,
            "mode": mode,
            "provider": sandbox.provider_name,
            "unsafe": sandbox.is_unsafe,
            "exit_code": res.exit_code,
        },
    )
    db.commit()
    return IDERunResponse(
        status=res.status,
        command=[Path(command[0]).name, *command[1:]],
        exit_code=res.exit_code,
        stdout=res.stdout,
        stderr=res.stderr,
        duration_ms=res.duration_ms,
        provider_name=res.provider_name,
        unsafe=res.unsafe,
    )


async def ask_ide_assistant(
    db: Session,
    user: User,
    repository_id: str,
    payload: IDEAssistantRequest,
    *,
    llm_override: LLMProvider | None = None,
) -> IDEAssistantResponse:
    """Ask CodeMind Copilot (Ollama primary / optional cloud) for edits, fixes, tests, or explanations."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, _ = resolve_local_checkout_path(db, repo)
    active_rel = (payload.active_file_path or "").replace("\\", "/").strip()
    while active_rel.startswith("./"):
        active_rel = active_rel[2:]

    file_content = payload.active_file_content
    if active_rel and not file_content:
        try:
            target = resolve_safe_repo_path(checkout_path, active_rel)
            if target.exists() and target.is_file():
                file_content = target.read_text(encoding="utf-8", errors="replace")[:16_000]
        except AppError:
            pass

    user_prompt = (
        f"Repository: {repo.full_name} (branch {repo.default_branch})\n"
        f"Mode: {payload.mode}\n"
        f"Active File: {active_rel or '(none selected)'}\n\n"
        f"User Request:\n{wrap_untrusted_content('ide_user_prompt', payload.prompt)}\n\n"
        f"Active File Content:\n{wrap_untrusted_content('active_file', file_content or '(empty)')}"
    )

    llm = llm_override or build_user_llm_provider(db, user.id)
    parsed, llm_resp = await llm.generate_structured(
        system_prompt=IDE_COPILOT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=AIIDEAssistantOutput,
    )

    safe_target = (parsed.target_file or active_rel).replace("\\", "/").strip()
    while safe_target.startswith("./"):
        safe_target = safe_target[2:]
    if safe_target and is_protected_path(safe_target):
        safe_target = active_rel
    if safe_target:
        # Ensure proposed target path stays strictly inside repo root
        resolve_safe_repo_path(checkout_path, safe_target)

    proposed = None if payload.mode == "explain" else parsed.proposed_content
    record_audit_event(
        db,
        action="ide.assistant_invoked",
        actor_type="user",
        actor_id=user.id,
        user_id=user.id,
        metadata={
            "repository_id": repo.id,
            "mode": payload.mode,
            "provider": llm_resp.provider,
            "model": llm_resp.model,
        },
    )
    db.commit()
    return IDEAssistantResponse(
        summary=parsed.summary,
        explanation=parsed.explanation,
        target_file=safe_target,
        proposed_content=proposed,
        automate_task_prompt=parsed.automate_task_prompt or payload.prompt,
        provider_name=llm_resp.provider,
        model_name=llm_resp.model,
        latency_ms=llm_resp.latency_ms,
    )
