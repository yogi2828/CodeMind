"""LangGraph deterministic multi-agent orchestration for CodeMind."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.llm_provider import LLMProvider
from app.agents.prompts import (
    CODER_SYSTEM_PROMPT,
    DEBUGGER_SYSTEM_PROMPT,
    PLANNER_SYSTEM_PROMPT,
    PROMPT_VERSION,
    REVIEWER_SYSTEM_PROMPT,
    wrap_untrusted_content,
)
from app.audit.service import emit_task_event, record_audit_event
from app.core.config import get_settings
from app.core.errors import AppError
from app.execution.sandbox import SandboxLimits, get_sandbox_provider
from app.models.entities import (
    AgentRun,
    AppSetting,
    Finding,
    IndexedFile,
    Patch,
    Plan,
    Repository,
    Task,
    TestRun,
    ToolExecution,
    User,
    Workspace,
)
from app.repository_intelligence.indexer import resolve_safe_repo_path, search_repository
from app.schemas.agents import (
    ImplementationPlan,
    PatchProposal,
    RepoMap,
    ResearchNotes,
    ReviewReport,
    SecurityReport,
    TestReport,
)
from app.schemas.common import TaskStatus
from app.services.artifact_service import save_text_artifact
from app.services.repository_service import index_repository, resolve_local_checkout_path
from app.services.security_service import run_security_scan
from app.services.testing_service import execute_workspace_tests
from app.workspaces.manager import WorkspaceManager


class GraphContext:
    """Dependency container passed into graph node closures (not exposed to LLM)."""

    def __init__(
        self,
        *,
        db: Session,
        task: Task,
        repo: Repository,
        user: User,
        llm: LLMProvider,
        sandbox_provider_name: str,
        limits: SandboxLimits,
        network_enabled: bool = False,
    ) -> None:
        self.db = db
        self.task = task
        self.repo = repo
        self.user = user
        self.llm = llm
        self.sandbox_provider_name = sandbox_provider_name
        self.limits = limits
        self.network_enabled = network_enabled
        self.workspace_manager = WorkspaceManager()


class Phase1State(TypedDict, total=False):
    repo_map: dict[str, Any]
    plan: dict[str, Any]
    cancelled: bool


class Phase2State(TypedDict, total=False):
    workspace_id: str
    workspace_dir: str
    branch_name: str
    research_notes: dict[str, Any]
    changed_files: list[str]
    diff_text: str
    diff_stat: dict[str, int]
    test_report: dict[str, Any]
    debug_attempts: int
    max_debug_retries: int
    security_report: dict[str, Any]
    review_report: dict[str, Any]
    cancelled: bool


def _check_cancelled(ctx: GraphContext) -> bool:
    ctx.db.refresh(ctx.task)
    if ctx.task.cancellation_requested or ctx.task.status == TaskStatus.CANCELLED:
        ctx.task.status = TaskStatus.CANCELLED
        ctx.task.current_stage = TaskStatus.CANCELLED
        emit_task_event(
            ctx.db,
            task_id=ctx.task.id,
            event_type="task.cancelled",
            actor_type="system",
            actor_id="orchestrator",
            stage=TaskStatus.CANCELLED,
            summary="Task cancelled before next agent step.",
        )
        ctx.db.commit()
        return True
    return False


def _transition_stage(ctx: GraphContext, new_status: TaskStatus, summary: str) -> None:
    prev = ctx.task.status
    ctx.task.status = new_status
    ctx.task.current_stage = new_status
    emit_task_event(
        ctx.db,
        task_id=ctx.task.id,
        event_type="task.stage_started",
        actor_type="agent",
        actor_id="orchestrator",
        stage=new_status,
        summary=summary,
        payload={"from": prev, "to": new_status},
    )
    record_audit_event(
        ctx.db,
        action="task.stage_transition",
        actor_type="system",
        actor_id="orchestrator",
        user_id=ctx.user.id,
        task_id=ctx.task.id,
        metadata={"from": prev, "to": new_status},
    )
    ctx.db.commit()


def _start_agent_run(ctx: GraphContext, agent_name: str, rationale: str) -> AgentRun:
    run = AgentRun(
        task_id=ctx.task.id,
        agent_name=agent_name,
        prompt_version=PROMPT_VERSION,
        model_provider=ctx.llm.provider_name,
        model_name=ctx.llm.model_name,
        status="running",
        rationale=rationale,
    )
    ctx.db.add(run)
    ctx.db.flush()
    emit_task_event(
        ctx.db,
        task_id=ctx.task.id,
        event_type="agent.started",
        actor_type="agent",
        actor_id=agent_name,
        stage=ctx.task.current_stage,
        summary=rationale,
    )
    ctx.db.commit()
    return run


def _complete_agent_run(
    ctx: GraphContext,
    run: AgentRun,
    summary: str,
    usage: dict[str, Any] | None = None,
) -> None:
    run.status = "completed"
    run.completed_at = datetime.now(UTC)
    run.usage_json = usage or {}
    emit_task_event(
        ctx.db,
        task_id=ctx.task.id,
        event_type="agent.completed",
        actor_type="agent",
        actor_id=run.agent_name,
        stage=ctx.task.current_stage,
        summary=summary,
        payload={"usage": run.usage_json},
    )
    ctx.db.commit()


def _record_tool_exec(
    ctx: GraphContext,
    *,
    agent_run_id: str | None,
    tool_name: str,
    input_summary: str,
    output_summary: str,
    exit_code: int | None = 0,
    status: str = "completed",
    duration_ms: int = 0,
) -> ToolExecution:
    te = ToolExecution(
        task_id=ctx.task.id,
        agent_run_id=agent_run_id,
        tool_name=tool_name,
        input_summary=input_summary[:500],
        output_summary=output_summary[:1000],
        exit_code=exit_code,
        status=status,
        duration_ms=duration_ms,
    )
    ctx.db.add(te)
    ctx.db.flush()
    emit_task_event(
        ctx.db,
        task_id=ctx.task.id,
        event_type="tool.completed" if status == "completed" else "tool.failed",
        actor_type="tool",
        actor_id=tool_name,
        stage=ctx.task.current_stage,
        summary=output_summary[:240],
        payload={
            "tool_execution_id": te.id,
            "tool_name": tool_name,
            "status": status,
            "input_summary": input_summary[:300],
            "output_summary": output_summary[:500],
            "duration_ms": duration_ms,
            "exit_code": exit_code,
        },
    )
    ctx.db.commit()
    return te


def _gather_context_snippets(
    repo_root: Path, files: list[str], max_files: int = 5, max_chars_per_file: int = 2400
) -> str:
    chunks: list[str] = []
    for rel in files[:max_files]:
        try:
            p = resolve_safe_repo_path(repo_root, rel)
            if p.exists() and p.is_file() and p.stat().st_size < 32_000:
                text = p.read_text(encoding="utf-8", errors="replace")
                chunks.append(wrap_untrusted_content(f"file:{rel}", text[:max_chars_per_file]))
        except (AppError, OSError):
            continue
    return "\n\n".join(chunks)


def build_phase1_graph(ctx: GraphContext):
    """Build LangGraph for repository analysis + planning (pauses at awaiting_plan_approval)."""

    async def repository_analyst_node(state: Phase1State) -> Phase1State:
        if _check_cancelled(ctx):
            return {"cancelled": True}
        _transition_stage(
            ctx,
            TaskStatus.REPOSITORY_ANALYSIS,
            "Analyzing repository structure and pinning base commit.",
        )
        run = _start_agent_run(
            ctx,
            "repository_analyst",
            "Indexing repository files, manifests, entry points, and test layout.",
        )

        analyst_start = time.monotonic()
        idx_row = index_repository(ctx.db, ctx.user, ctx.repo.id)
        ctx.task.base_sha = idx_row.commit_sha
        ctx.db.commit()

        checkout_path, _ = resolve_local_checkout_path(ctx.db, ctx.repo)
        indexed_files = list(
            ctx.db.scalars(
                select(IndexedFile).where(
                    IndexedFile.index_id == idx_row.id,
                    IndexedFile.excluded_reason.is_(None),
                )
            )
        )
        file_paths = [f.path for f in indexed_files]
        test_files = [p for p in file_paths if "test" in p.lower()]

        keywords = [w for w in ctx.task.title.split() if len(w) > 3][:3]
        search_hits: list[dict[str, Any]] = []
        for kw in keywords:
            search_hits.extend(search_repository(checkout_path, kw, max_matches=8))
        analyst_ms = int((time.monotonic() - analyst_start) * 1000)
        _record_tool_exec(
            ctx,
            agent_run_id=run.id,
            tool_name="repo_index_and_search",
            input_summary=f"commit={idx_row.commit_sha[:8]}, keywords={keywords}",
            output_summary=f"Indexed {len(file_paths)} files, {len(search_hits)} search matches.",
            duration_ms=analyst_ms,
        )

        relevant = list(dict.fromkeys([h["path"] for h in search_hits] + file_paths[:10]))[:12]
        summary_data = idx_row.summary_json or {}
        repo_map = RepoMap(
            commit_sha=idx_row.commit_sha,
            languages=summary_data.get("languages", {}),
            manifests=summary_data.get("manifests", []),
            entry_points=summary_data.get("entry_points", []),
            test_files=test_files[:20],
            architecture_summary=(
                f"Repository {ctx.repo.full_name} at {idx_row.commit_sha[:8]} with "
                f"{len(file_paths)} indexed files across {list(summary_data.get('languages', {}).keys())}."
            ),
            relevant_files=relevant,
        )
        _complete_agent_run(ctx, run, f"Pinned commit {idx_row.commit_sha[:8]} and mapped {len(file_paths)} files.")
        return {"repo_map": repo_map.model_dump(), "cancelled": False}

    async def planner_node(state: Phase1State) -> Phase1State:
        if state.get("cancelled") or _check_cancelled(ctx):
            return {"cancelled": True}
        _transition_stage(ctx, TaskStatus.PLANNING, "Generating grounded implementation plan.")
        run = _start_agent_run(
            ctx,
            "planner",
            "Drafting file-level implementation steps, test strategy, and risks.",
        )

        repo_map = RepoMap.model_validate(state["repo_map"])
        checkout_path, _ = resolve_local_checkout_path(ctx.db, ctx.repo)
        snippets = _gather_context_snippets(checkout_path, repo_map.relevant_files, max_files=5)

        user_prompt = (
            f"Task title: {ctx.task.title}\n"
            f"Task request:\n{wrap_untrusted_content('user_prompt', ctx.task.prompt)}\n\n"
            f"Pinned commit: {repo_map.commit_sha}\n"
            f"Files in repo (sample): {repo_map.relevant_files[:20]}\n"
            f"Test files (sample): {repo_map.test_files[:10]}\n\n"
            f"Context snippets:\n{snippets}"
        )
        plan, llm_resp = await ctx.llm.generate_structured(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=ImplementationPlan,
        )
        _record_tool_exec(
            ctx,
            agent_run_id=run.id,
            tool_name="llm_planner",
            input_summary=f"provider={llm_resp.provider}, model={llm_resp.model}",
            output_summary=f"Plan generated with {len(plan.impacted_files)} impacted files.",
            duration_ms=llm_resp.latency_ms,
        )

        existing_versions = list(ctx.db.scalars(select(Plan).where(Plan.task_id == ctx.task.id)))
        plan_row = Plan(
            task_id=ctx.task.id,
            version=len(existing_versions) + 1,
            structured_json=plan.model_dump(),
            approval_status="pending",
        )
        ctx.db.add(plan_row)
        ctx.task.checkpoint_json = {"phase": 1, "repo_map": repo_map.model_dump()}
        _complete_agent_run(
            ctx,
            run,
            f"Created plan v{plan_row.version} awaiting human approval.",
            usage={"latency_ms": llm_resp.latency_ms, **llm_resp.raw_usage},
        )
        _transition_stage(
            ctx,
            TaskStatus.AWAITING_PLAN_APPROVAL,
            "Plan ready. Human approval required before any workspace writes.",
        )
        emit_task_event(
            ctx.db,
            task_id=ctx.task.id,
            event_type="plan.ready",
            actor_type="agent",
            actor_id="planner",
            stage=TaskStatus.AWAITING_PLAN_APPROVAL,
            summary=plan.summary,
            data_ref=plan_row.id,
        )
        ctx.db.commit()
        return {"plan": plan.model_dump(), "cancelled": False}

    graph = StateGraph(Phase1State)
    graph.add_node("repository_analyst", repository_analyst_node)
    graph.add_node("planner", planner_node)
    graph.add_edge(START, "repository_analyst")
    graph.add_edge("repository_analyst", "planner")
    graph.add_edge("planner", END)
    return graph.compile()


def build_phase2_graph(ctx: GraphContext):
    """Build LangGraph for implementation, sandboxed testing, bounded debugging, security, and review."""

    async def researcher_and_coder_node(state: Phase2State) -> Phase2State:
        if _check_cancelled(ctx):
            return {"cancelled": True}

        # Enforce plan approval gate in code
        approved_plan = ctx.db.scalar(
            select(Plan)
            .where(Plan.task_id == ctx.task.id, Plan.approval_status == "approved")
            .order_by(Plan.version.desc())
        )
        if not approved_plan:
            raise AppError("plan_not_approved", "Cannot implement changes without approved plan.", 403)

        _transition_stage(ctx, TaskStatus.IMPLEMENTATION, "Creating isolated branch and applying code edits.")
        research_run = _start_agent_run(
            ctx,
            "researcher",
            "Reviewing local manifests and docs for implementation conventions.",
        )
        source_path, head_sha = resolve_local_checkout_path(ctx.db, ctx.repo)
        base_sha = ctx.task.base_sha or head_sha
        notes = ResearchNotes(
            notes=[f"Base commit pinned at {base_sha[:8]}", f"Default branch: {ctx.repo.default_branch}"],
            referenced_docs=["README.md"] if (source_path / "README.md").exists() else [],
        )
        _complete_agent_run(ctx, research_run, "Collected local repository conventions.")

        coder_run = _start_agent_run(
            ctx,
            "coder",
            "Creating task workspace branch and generating validated code edits.",
        )
        ws_dir, branch_name = ctx.workspace_manager.create_task_workspace(
            task_id=ctx.task.id,
            task_title=ctx.task.title,
            source_repo_path=source_path,
            base_sha=base_sha,
        )
        ws_row = Workspace(
            task_id=ctx.task.id,
            path_ref=str(ws_dir),
            branch=branch_name,
            base_sha=base_sha,
            status="active",
        )
        ctx.db.add(ws_row)
        ctx.task.working_branch = branch_name
        ctx.db.commit()

        plan_obj = ImplementationPlan.model_validate(approved_plan.structured_json)
        target_files = [f.path for f in plan_obj.impacted_files]
        snippets = _gather_context_snippets(ws_dir, target_files, max_files=8)
        user_prompt = (
            f"Task: {ctx.task.title}\n"
            f"Prompt:\n{wrap_untrusted_content('user_prompt', ctx.task.prompt)}\n\n"
            f"Approved Plan:\n{plan_obj.model_dump_json(indent=2)}\n\n"
            f"Current files:\n{snippets}"
        )
        proposal, llm_resp = await ctx.llm.generate_structured(
            system_prompt=CODER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=PatchProposal,
        )
        changed_files = ctx.workspace_manager.apply_edits(ws_dir, proposal.edits)
        diff_text, git_changed, diff_stat = ctx.workspace_manager.generate_diff(ws_dir, base_sha)

        patch_art = save_text_artifact(
            ctx.db,
            task_id=ctx.task.id,
            kind="patch",
            name=f"patch-{ctx.task.id[:8]}.diff",
            content=diff_text or "(no diff)",
        )
        ctx.db.add(
            Patch(
                task_id=ctx.task.id,
                workspace_id=ws_row.id,
                patch_ref=patch_art.id,
                diff_text=diff_text,
                changed_files_json=git_changed or changed_files,
                diff_stat_json=diff_stat,
            )
        )
        _record_tool_exec(
            ctx,
            agent_run_id=coder_run.id,
            tool_name="workspace_apply_patch",
            input_summary=f"branch={branch_name}, edits={len(proposal.edits)}",
            output_summary=f"Modified {len(git_changed)} files (+{diff_stat['additions']}/-{diff_stat['deletions']}).",
            duration_ms=llm_resp.latency_ms,
        )
        emit_task_event(
            ctx.db,
            task_id=ctx.task.id,
            event_type="diff.updated",
            actor_type="agent",
            actor_id="coder",
            stage=TaskStatus.IMPLEMENTATION,
            summary=proposal.summary,
            data_ref=patch_art.id,
            payload={"changed_files": git_changed, "diff_stat": diff_stat},
        )
        _complete_agent_run(
            ctx,
            coder_run,
            f"Applied edits on branch {branch_name}.",
            usage={"latency_ms": llm_resp.latency_ms, **llm_resp.raw_usage},
        )
        return {
            "workspace_id": ws_row.id,
            "workspace_dir": str(ws_dir),
            "branch_name": branch_name,
            "research_notes": notes.model_dump(),
            "changed_files": git_changed or changed_files,
            "diff_text": diff_text,
            "diff_stat": diff_stat,
            "debug_attempts": ctx.task.debug_attempts,
            "max_debug_retries": ctx.task.max_debug_retries,
            "cancelled": False,
        }

    async def tester_node(state: Phase2State) -> Phase2State:
        if state.get("cancelled") or _check_cancelled(ctx):
            return {"cancelled": True}
        _transition_stage(ctx, TaskStatus.TESTING, "Running test suite in configured sandbox.")
        run = _start_agent_run(
            ctx,
            "tester",
            f"Executing repository tests via {ctx.sandbox_provider_name} sandbox.",
        )

        sandbox = get_sandbox_provider(ctx.sandbox_provider_name)
        ws_dir = Path(state["workspace_dir"])
        report = execute_workspace_tests(
            ctx.db,
            task_id=ctx.task.id,
            workspace_dir=ws_dir,
            sandbox=sandbox,
            limits=ctx.limits,
            network_enabled=ctx.network_enabled,
        )
        ctx.db.add(
            TestRun(
                task_id=ctx.task.id,
                status=report.status,
                commands_json=report.commands,
                counts_json={
                    "passed": report.passed_count,
                    "failed": report.failed_count,
                    "skipped": report.skipped_count,
                },
                stdout_ref=report.stdout_ref,
                stderr_ref=report.stderr_ref,
                failure_summaries_json=report.failure_summaries,
                environment_json=report.environment_fingerprint,
                duration_ms=report.duration_ms,
            )
        )
        _record_tool_exec(
            ctx,
            agent_run_id=run.id,
            tool_name=f"sandbox:{sandbox.provider_name}",
            input_summary=", ".join(report.commands) or "test discovery",
            output_summary=f"status={report.status}, passed={report.passed_count}, failed={report.failed_count}",
            exit_code=0 if report.status == "passed" else 1,
            status="completed" if report.status in {"passed", "not_run"} else "failed",
            duration_ms=report.duration_ms,
        )
        emit_task_event(
            ctx.db,
            task_id=ctx.task.id,
            event_type="test.reported",
            actor_type="agent",
            actor_id="tester",
            stage=TaskStatus.TESTING,
            summary=f"Tests {report.status} (passed={report.passed_count}, failed={report.failed_count}).",
            payload=report.model_dump(),
        )
        _complete_agent_run(ctx, run, f"Test execution completed with status={report.status}.")
        return {"test_report": report.model_dump(), "cancelled": False}

    def route_after_tests(state: Phase2State) -> str:
        if state.get("cancelled"):
            return "end"
        report = TestReport.model_validate(state["test_report"])
        attempts = state.get("debug_attempts", 0)
        max_retries = state.get("max_debug_retries", 2)
        if report.status == "failed" and attempts < max_retries:
            return "debugger"
        return "security_reviewer"

    async def debugger_node(state: Phase2State) -> Phase2State:
        if _check_cancelled(ctx):
            return {"cancelled": True}
        attempts = state.get("debug_attempts", 0) + 1
        ctx.task.debug_attempts = attempts
        ctx.db.commit()

        _transition_stage(
            ctx,
            TaskStatus.DEBUGGING,
            f"Diagnosing test failures (repair attempt {attempts}/{ctx.task.max_debug_retries}).",
        )
        run = _start_agent_run(
            ctx,
            "debugger",
            f"Analyzing test failures for bounded repair attempt #{attempts}.",
        )

        ws_dir = Path(state["workspace_dir"])
        report = TestReport.model_validate(state["test_report"])
        snippets = _gather_context_snippets(ws_dir, state.get("changed_files", []), max_files=8)
        failures_text = "\n".join(report.failure_summaries)
        user_prompt = (
            f"Task: {ctx.task.title}\n"
            f"Repair Attempt: {attempts}\n"
            f"Test failure output:\n{wrap_untrusted_content('test_output', failures_text)}\n\n"
            f"Current files:\n{snippets}"
        )
        proposal, llm_resp = await ctx.llm.generate_structured(
            system_prompt=DEBUGGER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=PatchProposal,
        )
        ctx.workspace_manager.apply_edits(ws_dir, proposal.edits)
        base_sha = ctx.task.base_sha or "HEAD"
        diff_text, git_changed, diff_stat = ctx.workspace_manager.generate_diff(ws_dir, base_sha)
        patch_art = save_text_artifact(
            ctx.db,
            task_id=ctx.task.id,
            kind="patch",
            name=f"patch-repair-{attempts}.diff",
            content=diff_text or "(no diff)",
        )
        ctx.db.add(
            Patch(
                task_id=ctx.task.id,
                workspace_id=state["workspace_id"],
                patch_ref=patch_art.id,
                diff_text=diff_text,
                changed_files_json=git_changed,
                diff_stat_json=diff_stat,
            )
        )
        _record_tool_exec(
            ctx,
            agent_run_id=run.id,
            tool_name="debugger_apply_repair",
            input_summary=f"attempt={attempts}",
            output_summary=f"Applied repair patch to {len(git_changed)} files.",
            duration_ms=llm_resp.latency_ms,
        )
        _complete_agent_run(
            ctx,
            run,
            f"Completed repair attempt #{attempts}.",
            usage={"latency_ms": llm_resp.latency_ms, **llm_resp.raw_usage},
        )
        return {
            "changed_files": git_changed,
            "diff_text": diff_text,
            "diff_stat": diff_stat,
            "debug_attempts": attempts,
            "cancelled": False,
        }

    async def security_node(state: Phase2State) -> Phase2State:
        if state.get("cancelled") or _check_cancelled(ctx):
            return {"cancelled": True}
        _transition_stage(ctx, TaskStatus.SECURITY_REVIEW, "Running static security and secret scans.")
        run = _start_agent_run(
            ctx,
            "security_agent",
            "Scanning modified files for secrets, dangerous patterns, and Bandit issues.",
        )

        ws_dir = Path(state["workspace_dir"])
        sec_report: SecurityReport = run_security_scan(ws_dir, state.get("changed_files", []))
        for item in sec_report.findings:
            ctx.db.add(
                Finding(
                    task_id=ctx.task.id,
                    category="security",
                    rule_id=item.rule_id,
                    severity=item.severity,
                    file_path=item.file,
                    line_start=item.line,
                    line_end=item.line,
                    description=item.explanation,
                    remediation=item.remediation,
                    status="open",
                )
            )
            emit_task_event(
                ctx.db,
                task_id=ctx.task.id,
                event_type="security.finding",
                actor_type="agent",
                actor_id="security_agent",
                stage=TaskStatus.SECURITY_REVIEW,
                summary=f"[{item.severity.upper()}] {item.rule_id} in {item.file}:{item.line}",
            )

        _record_tool_exec(
            ctx,
            agent_run_id=run.id,
            tool_name="security_scanner",
            input_summary=f"files={len(state.get('changed_files', []))}",
            output_summary=(
                f"status={sec_report.status}, findings={len(sec_report.findings)}, "
                f"blocked={sec_report.blocked}"
            ),
            exit_code=1 if sec_report.blocked else 0,
            status="completed",
        )
        _complete_agent_run(ctx, run, f"Security scan finished: {sec_report.status}.")
        return {"security_report": sec_report.model_dump(), "cancelled": False}

    async def reviewer_node(state: Phase2State) -> Phase2State:
        if state.get("cancelled") or _check_cancelled(ctx):
            return {"cancelled": True}
        _transition_stage(ctx, TaskStatus.CODE_REVIEW, "Reviewing diff against acceptance criteria.")
        run = _start_agent_run(
            ctx,
            "code_reviewer",
            "Evaluating diff quality, acceptance criteria, and test/security evidence.",
        )

        plan_row = ctx.db.scalar(
            select(Plan).where(Plan.task_id == ctx.task.id).order_by(Plan.version.desc())
        )
        plan_json = plan_row.structured_json if plan_row else {}
        user_prompt = (
            f"Task: {ctx.task.title}\n"
            f"Plan:\n{plan_json}\n\n"
            f"Test Report:\n{state.get('test_report')}\n\n"
            f"Security Report:\n{state.get('security_report')}\n\n"
            f"Diff:\n{wrap_untrusted_content('git_diff', (state.get('diff_text') or '')[:12000])}"
        )
        review, llm_resp = await ctx.llm.generate_structured(
            system_prompt=REVIEWER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=ReviewReport,
        )
        for item in review.findings:
            ctx.db.add(
                Finding(
                    task_id=ctx.task.id,
                    category="review",
                    rule_id=item.rule_id,
                    severity=item.severity,
                    file_path=item.file,
                    line_start=item.line,
                    line_end=item.line,
                    description=item.explanation,
                    remediation=item.remediation,
                    status="open",
                )
            )
        review_art = save_text_artifact(
            ctx.db,
            task_id=ctx.task.id,
            kind="review_report",
            name=f"review-{ctx.task.id[:8]}.json",
            content=review.model_dump_json(indent=2),
        )
        _complete_agent_run(
            ctx,
            run,
            f"Review verdict: {review.verdict}",
            usage={"latency_ms": llm_resp.latency_ms, **llm_resp.raw_usage},
        )
        _transition_stage(
            ctx,
            TaskStatus.AWAITING_CHANGE_APPROVAL,
            "Implementation, tests, and reviews complete. Awaiting human diff approval before PR.",
        )
        emit_task_event(
            ctx.db,
            task_id=ctx.task.id,
            event_type="approval.requested",
            actor_type="agent",
            actor_id="code_reviewer",
            stage=TaskStatus.AWAITING_CHANGE_APPROVAL,
            summary=review.summary or "Review diff and test evidence before PR creation.",
            data_ref=review_art.id,
        )
        ctx.db.commit()
        return {"review_report": review.model_dump(), "cancelled": False}

    graph = StateGraph(Phase2State)
    graph.add_node("research_and_coder", researcher_and_coder_node)
    graph.add_node("tester", tester_node)
    graph.add_node("debugger", debugger_node)
    graph.add_node("security_reviewer", security_node)
    graph.add_node("code_reviewer", reviewer_node)
    graph.add_edge(START, "research_and_coder")
    graph.add_edge("research_and_coder", "tester")
    graph.add_conditional_edges(
        "tester",
        route_after_tests,
        {
            "debugger": "debugger",
            "security_reviewer": "security_reviewer",
            "end": END,
        },
    )
    graph.add_edge("debugger", "tester")
    graph.add_edge("security_reviewer", "code_reviewer")
    graph.add_edge("code_reviewer", END)
    return graph.compile()


def load_user_ai_and_execution_settings(db: Session, user_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    settings = get_settings()
    row = db.scalar(select(AppSetting).where(AppSetting.user_id == user_id))
    default_model = settings.gemini_model if settings.llm_provider == "gemini" else settings.ollama_model
    ai_cfg: dict[str, Any] = {
        "provider": settings.llm_provider,
        "ollama_base_url": settings.ollama_base_url,
        "openai_compat_base_url": settings.openai_compat_base_url,
        "model_name": default_model,
        "context_window": settings.llm_context_window,
        "request_timeout_seconds": settings.llm_request_timeout,
        "has_api_key": bool(settings.gemini_api_key or settings.openai_compat_api_key),
    }
    exec_cfg = {
        "sandbox_provider": settings.sandbox_provider,
        "cpu_limit": settings.sandbox_cpu_limit,
        "memory_limit": settings.sandbox_memory_limit,
        "timeout_seconds": settings.sandbox_timeout_seconds,
        "max_debug_retries": settings.max_debug_retries,
        "network_enabled": False,
        "artifact_retention_days": 30,
    }
    if row:
        saved_ai = dict(row.ai_settings_json or {})
        has_saved_key = bool(saved_ai.pop("encrypted_api_key", ""))
        saved_ai.pop("api_key", None)
        ai_cfg.update(saved_ai)
        ai_cfg["has_api_key"] = has_saved_key or bool(
            (ai_cfg.get("provider") == "gemini" and settings.gemini_api_key)
            or (ai_cfg.get("provider") == "openai_compatible" and settings.openai_compat_api_key)
        )
        exec_cfg.update(row.execution_settings_json or {})
    return ai_cfg, exec_cfg


def build_user_llm_provider(
    db: Session,
    user_id: str,
    *,
    timeout_override: int | None = None,
) -> LLMProvider:
    """Resolve the active LLM provider for a user, decrypting stored API credentials safely."""
    from app.agents.llm_provider import build_llm_provider
    from app.core.security import decrypt_secret

    settings = get_settings()
    ai_cfg, _ = load_user_ai_and_execution_settings(db, user_id)
    row = db.scalar(select(AppSetting).where(AppSetting.user_id == user_id))
    user_api_key = ""
    if row and isinstance(row.ai_settings_json, dict) and row.ai_settings_json.get("encrypted_api_key"):
        try:
            user_api_key = decrypt_secret(str(row.ai_settings_json["encrypted_api_key"]))
        except ValueError:
            user_api_key = ""

    provider_name = str(ai_cfg.get("provider", settings.llm_provider))
    timeout = timeout_override or int(ai_cfg.get("request_timeout_seconds", settings.llm_request_timeout))
    default_model_fallback = settings.gemini_model if provider_name == "gemini" else settings.ollama_model
    return build_llm_provider(
        provider=provider_name,
        ollama_base_url=str(ai_cfg.get("ollama_base_url", settings.ollama_base_url)),
        openai_compat_base_url=str(ai_cfg.get("openai_compat_base_url", settings.openai_compat_base_url)),
        model_name=str(ai_cfg.get("model_name", default_model_fallback)),
        timeout_seconds=timeout,
        context_window=int(ai_cfg.get("context_window", settings.llm_context_window)),
        openai_api_key=user_api_key or settings.openai_compat_api_key,
        gemini_api_key=user_api_key or settings.gemini_api_key,
        gemini_base_url=settings.gemini_base_url,
    )
