"""End-to-end multi-agent workflow tests (vertical slice, bounded debug loop, approval gates, cancellation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.db.session as db_session
from app.execution.sandbox import LocalUnsafeSandbox, SandboxLimits
from app.models.entities import AuditEvent, User
from app.schemas.common import TaskStatus
from app.schemas.task import ChangeApprovalRequest, PlanApprovalRequest, PullRequestCreateRequest
from app.services.task_service import (
    approve_changes,
    approve_plan,
    create_pull_request,
    run_task_phase1,
    run_task_phase2,
)
from app.services.testing_service import execute_workspace_tests
from tests.conftest import FakeLLMProvider


def _plan_json() -> str:
    return json.dumps(
        {
            "summary": "Add power(a, b) helper and unit test in sample_repo.",
            "assumptions": ["Python 3.11+"],
            "impacted_files": [
                {
                    "path": "src/sample_repo/__init__.py",
                    "reason": "Add power function",
                    "expected_change": "Define power(a, b)",
                },
                {
                    "path": "tests/test_sample_repo.py",
                    "reason": "Verify power function",
                    "expected_change": "Add test_power",
                },
            ],
            "steps": ["Implement power()", "Add pytest unit test", "Run pytest"],
            "acceptance_criteria": ["power(2, 3) returns 8", "All pytest tests pass"],
            "test_strategy": ["Run pytest -q"],
            "risks": ["None"],
            "estimated_complexity": "low",
            "requires_human_input": [],
        }
    )


def _coder_json(broken: bool = False) -> str:
    impl = "    return a + b\n" if broken else "    return a ** b\n"
    init_code = (
        '"""Core arithmetic and reporting helpers for sample-repo."""\n\n'
        "from __future__ import annotations\n\n"
        "def add(a: float, b: float) -> float:\n    return a + b\n\n"
        "def subtract(a: float, b: float) -> float:\n    return a - b\n\n"
        "def multiply(a: float, b: float) -> float:\n    return a * b\n\n"
        "def divide(a: float, b: float) -> float:\n"
        "    if b == 0:\n        raise ValueError('Cannot divide by zero')\n"
        "    return a / b\n\n"
        "def power(a: float, b: float) -> float:\n"
        f"{impl}\n"
        "def summarize_records(records: list[dict[str, float]]) -> dict[str, float]:\n"
        "    total = sum(float(item.get('amount', 0.0)) for item in records)\n"
        "    return {'count': float(len(records)), 'total': total}\n"
    )
    test_code = (
        "from sample_repo import add, divide, multiply, power, subtract, summarize_records\n\n"
        "def test_arithmetic() -> None:\n"
        "    assert add(2, 3) == 5\n"
        "    assert subtract(10, 4) == 6\n"
        "    assert multiply(3, 4) == 12\n"
        "    assert divide(8, 2) == 4\n"
        "    assert power(2, 3) == 8\n\n"
        "def test_divide_by_zero() -> None:\n"
        "    try:\n"
        "        divide(1, 0)\n"
        "    except ValueError:\n"
        "        pass\n"
        "    else:\n"
        "        raise AssertionError('Expected ValueError')\n\n"
        "def test_summarize_records() -> None:\n"
        "    assert summarize_records([{'amount': 10.0}]) == {'count': 1.0, 'total': 10.0}\n"
    )
    return json.dumps(
        {
            "summary": "Added power() and test_arithmetic assertion.",
            "edits": [
                {"path": "src/sample_repo/__init__.py", "action": "update", "content": init_code},
                {"path": "tests/test_sample_repo.py", "action": "update", "content": test_code},
            ],
            "warnings": [],
        }
    )


def _review_json() -> str:
    return json.dumps(
        {
            "verdict": "approve",
            "findings": [],
            "acceptance_criteria_results": [
                {"criterion": "power(2, 3) returns 8", "status": "met", "evidence": "pytest passed"}
            ],
            "test_evidence_refs": ["pytest -q"],
            "unresolved_questions": [],
            "summary": "Clean implementation with passing pytest evidence.",
        }
    )


@pytest.mark.asyncio
async def test_full_vertical_slice_with_debug_repair_and_gates(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"display_name": "E2E Dev", "email": "e2e@example.com"},
    )
    csrf = login.json()["csrf_token"]
    repo = client.post("/api/v1/repositories/demo", headers={"X-CSRF-Token": csrf}).json()

    task_res = client.post(
        "/api/v1/tasks",
        headers={"X-CSRF-Token": csrf},
        json={
            "repository_id": repo["id"],
            "title": "Add power helper",
            "prompt": "Implement power(a, b) and verify with pytest.",
            "auto_start": False,
        },
    )
    assert task_res.status_code == 200
    task_id = task_res.json()["id"]

    # PR creation must be rejected before approval
    early_pr = client.post(
        f"/api/v1/tasks/{task_id}/pull-request",
        headers={"X-CSRF-Token": csrf},
        json={
            "title": "Premature PR",
            "body": "Should fail",
            "draft": True,
            "idempotency_key": "idem-premature-1",
        },
    )
    assert early_pr.status_code == 403

    # Phase 1: Analyst + Planner
    fake_llm = FakeLLMProvider([_plan_json(), _coder_json(broken=True), _coder_json(broken=False), _review_json()])
    db = db_session.SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == "e2e@example.com"))
        assert user is not None
        task = await run_task_phase1(db, user, task_id, llm_override=fake_llm)
        assert task.status == TaskStatus.AWAITING_PLAN_APPROVAL
        assert task.working_branch is None  # No branch/write before approval!

        # Approve plan -> Phase 2 (broken coder -> failed pytest -> bounded repair -> passing pytest)
        approve_plan(db, user, task_id, PlanApprovalRequest(decision="approved"))
        task = await run_task_phase2(db, user, task_id, llm_override=fake_llm)
        assert task.status == TaskStatus.AWAITING_CHANGE_APPROVAL, f"Failed with: {task.error_message}"
        assert task.debug_attempts == 1
        assert task.working_branch is not None
        assert task.working_branch.startswith("codemind/task-")

        # Approve final changes -> Ready for PR
        task = approve_changes(db, user, task_id, ChangeApprovalRequest(decision="approved"))
        assert task.status == TaskStatus.READY_FOR_PR

        # Create PR (idempotent)
        pr1 = await create_pull_request(
            db,
            user,
            task_id,
            PullRequestCreateRequest(
                title="Add power helper",
                body="Implements power(a, b) with tests.",
                draft=True,
                idempotency_key="idem-e2e-123456",
            ),
        )
        pr2 = await create_pull_request(
            db,
            user,
            task_id,
            PullRequestCreateRequest(
                title="Add power helper",
                body="Implements power(a, b) with tests.",
                draft=True,
                idempotency_key="idem-e2e-123456",
            ),
        )
        assert pr1.id == pr2.id
        assert pr1.head_branch != "main"

        audits = list(db.scalars(select(AuditEvent).where(AuditEvent.task_id == task_id)))
        actions = {a.action for a in audits}
        assert "plan.approved" in actions
        assert "changes.approved" in actions
        assert "pr.created" in actions
    finally:
        db.close()

    # Check API endpoints reflect real diff, tests, events, artifacts
    diff_res = client.get(f"/api/v1/tasks/{task_id}/diff").json()
    assert "src/sample_repo/__init__.py" in diff_res["changed_files"]
    assert "def power" in diff_res["diff_text"]

    tests_res = client.get(f"/api/v1/tasks/{task_id}/tests").json()
    statuses = [t["status"] for t in tests_res]
    assert "failed" in statuses
    assert "passed" in statuses

    events_res = client.get(f"/api/v1/tasks/{task_id}/events?stream=false").json()
    assert len(events_res) >= 6


def test_not_run_status_never_fabricated_as_passed(isolated_env: Path, tmp_path: Path) -> None:
    empty_ws = tmp_path / "empty_repo"
    empty_ws.mkdir()
    (empty_ws / "notes.txt").write_text("hello\n", encoding="utf-8")

    db = db_session.SessionLocal()
    try:
        report = execute_workspace_tests(
            db,
            task_id="t-not-run",
            workspace_dir=empty_ws,
            sandbox=LocalUnsafeSandbox(),
            limits=SandboxLimits(timeout_seconds=10),
        )
        assert report.status == "not_run"
    finally:
        db.close()


def test_task_cancellation_flow(client: TestClient) -> None:
    login = client.post(
        "/api/v1/auth/demo-login",
        json={"display_name": "Cancel Dev", "email": "cancel@example.com"},
    )
    csrf = login.json()["csrf_token"]
    repo = client.post("/api/v1/repositories/demo", headers={"X-CSRF-Token": csrf}).json()

    task = client.post(
        "/api/v1/tasks",
        headers={"X-CSRF-Token": csrf},
        json={
            "repository_id": repo["id"],
            "title": "Cancelled work",
            "prompt": "This will be cancelled before running.",
            "auto_start": False,
        },
    ).json()

    cancelled = client.post(
        f"/api/v1/tasks/{task['id']}/cancel",
        headers={"X-CSRF-Token": csrf},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    deleted_task = client.delete(
        f"/api/v1/tasks/{task['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted_task.status_code == 200
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 404

    deleted_repo = client.delete(
        f"/api/v1/repositories/{repo['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert deleted_repo.status_code == 200
    assert client.get(f"/api/v1/repositories/{repo['id']}").status_code == 404
