"""Multi-agent structured output contracts (Pydantic v2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ImpactedFile(BaseModel):
    path: str
    reason: str
    expected_change: str


class RepoMap(BaseModel):
    commit_sha: str
    languages: dict[str, int] = Field(default_factory=dict)
    manifests: list[str] = Field(default_factory=list)
    entry_points: list[str] = Field(default_factory=list)
    test_files: list[str] = Field(default_factory=list)
    architecture_summary: str = ""
    relevant_files: list[str] = Field(default_factory=list)


class ImplementationPlan(BaseModel):
    summary: str
    assumptions: list[str] = Field(default_factory=list)
    impacted_files: list[ImpactedFile] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    test_strategy: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    estimated_complexity: Literal["low", "medium", "high"] = "low"
    requires_human_input: list[str] = Field(default_factory=list)

    @field_validator(
        "assumptions",
        "steps",
        "acceptance_criteria",
        "test_strategy",
        "risks",
        "requires_human_input",
        mode="before",
    )
    @classmethod
    def _coerce_str_list(cls, value: Any) -> list[str]:
        if value is None or value is False:
            return []
        if value is True:
            return ["Human confirmation requested"]
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, list):
            return [str(item) for item in value if item is not None]
        return [str(value)]

    @field_validator("estimated_complexity", mode="before")
    @classmethod
    def _coerce_complexity(cls, value: Any) -> str:
        s = str(value).strip().lower()
        mapping = {"1": "low", "low": "low", "2": "medium", "medium": "medium", "3": "high", "high": "high"}
        return mapping.get(s, "medium" if s in {"moderate", "med"} else "low")


class ResearchNotes(BaseModel):
    notes: list[str] = Field(default_factory=list)
    referenced_docs: list[str] = Field(default_factory=list)


class FileEdit(BaseModel):
    path: str
    action: Literal["create", "update", "delete"] = "update"
    content: str = ""
    rationale: str = ""


class PatchProposal(BaseModel):
    summary: str
    edits: list[FileEdit] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("warnings", mode="before")
    @classmethod
    def _coerce_warnings(cls, value: Any) -> list[str]:
        if value is None or value is False:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, list):
            return [str(v) for v in value if v is not None]
        return [str(value)]


class PatchResult(BaseModel):
    changed_files: list[str] = Field(default_factory=list)
    patch_ref: str = ""
    diff_stat: dict[str, int] = Field(default_factory=dict)
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)
    tool_execution_ids: list[str] = Field(default_factory=list)


class TestReport(BaseModel):
    status: Literal["passed", "failed", "not_run", "error"]
    commands: list[str] = Field(default_factory=list)
    passed_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    duration_ms: int = 0
    stdout_ref: str | None = None
    stderr_ref: str | None = None
    failure_summaries: list[str] = Field(default_factory=list)
    environment_fingerprint: dict[str, str] = Field(default_factory=dict)


class SecurityFindingItem(BaseModel):
    rule_id: str
    severity: Literal["critical", "high", "medium", "low", "info"]
    file: str
    line: int = 1
    explanation: str
    remediation: str = ""


class SecurityReport(BaseModel):
    status: Literal["passed", "blocked", "warning"]
    findings: list[SecurityFindingItem] = Field(default_factory=list)
    blocked: bool = False
    scanner_versions: dict[str, str] = Field(default_factory=dict)


class ReviewReport(BaseModel):
    verdict: Literal["approve", "request_changes", "needs_human"]
    findings: list[SecurityFindingItem] = Field(default_factory=list)
    acceptance_criteria_results: list[dict[str, str]] = Field(default_factory=list)
    test_evidence_refs: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    summary: str = ""

    @field_validator("verdict", mode="before")
    @classmethod
    def _coerce_verdict(cls, value: Any) -> str:
        s = str(value or "needs_human").strip().lower()
        if s in {"approve", "approved", "pass", "passed", "lgtm"}:
            return "approve"
        if s in {"request_changes", "reject", "rejected", "changes_requested", "fail", "failed"}:
            return "request_changes"
        return "needs_human"

    @field_validator("test_evidence_refs", "unresolved_questions", mode="before")
    @classmethod
    def _coerce_review_lists(cls, value: Any) -> list[str]:
        if value is None or value is False:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, list):
            return [str(v) for v in value if v is not None]
        return [str(value)]


class AIArchitectureStage(BaseModel):
    index: int = 0
    title: str
    subtitle: str = ""


class AIArchitectureNode(BaseModel):
    id: str
    title: str
    layer: Literal["manifests", "entrypoints", "ui", "api", "core", "data", "tests"] = "core"
    shape: Literal["triangle", "diamond", "rect", "cylinder", "hexagon"] = "rect"
    stage: int = 0
    description: str = ""
    files: list[str] = Field(default_factory=list)

    @field_validator("layer", mode="before")
    @classmethod
    def _coerce_layer(cls, value: Any) -> str:
        s = str(value or "core").strip().lower()
        aliases = {
            "manifest": "manifests",
            "config": "manifests",
            "setup": "manifests",
            "entry": "entrypoints",
            "entrypoint": "entrypoints",
            "cli": "entrypoints",
            "gateway": "entrypoints",
            "frontend": "ui",
            "web": "ui",
            "view": "ui",
            "route": "api",
            "routes": "api",
            "endpoint": "api",
            "service": "core",
            "domain": "core",
            "engine": "core",
            "db": "data",
            "database": "data",
            "model": "data",
            "models": "data",
            "storage": "data",
            "test": "tests",
            "qa": "tests",
        }
        if s in {"manifests", "entrypoints", "ui", "api", "core", "data", "tests"}:
            return s
        return aliases.get(s, "core")

    @field_validator("shape", mode="before")
    @classmethod
    def _coerce_shape(cls, value: Any) -> str:
        s = str(value or "rect").strip().lower()
        if s in {"triangle", "diamond", "rect", "cylinder", "hexagon"}:
            return s
        if "tri" in s or "pyr" in s:
            return "triangle"
        if "dia" in s or "rhom" in s:
            return "diamond"
        if "cyl" in s or "db" in s or "data" in s:
            return "cylinder"
        if "hex" in s:
            return "hexagon"
        return "rect"


class AIArchitectureEdge(BaseModel):
    source: str
    target: str
    label: str = "calls"
    kind: Literal["flow", "imports", "data", "tests"] = "flow"

    @field_validator("kind", mode="before")
    @classmethod
    def _coerce_kind(cls, value: Any) -> str:
        s = str(value or "flow").strip().lower()
        if s in {"flow", "imports", "data", "tests"}:
            return s
        if "test" in s:
            return "tests"
        if "data" in s or "db" in s or "store" in s:
            return "data"
        if "imp" in s:
            return "imports"
        return "flow"


class AIArchitectureFlow(BaseModel):
    title: str
    summary: str
    stages: list[AIArchitectureStage] = Field(default_factory=list)
    nodes: list[AIArchitectureNode] = Field(default_factory=list)
    edges: list[AIArchitectureEdge] = Field(default_factory=list)


class AIIDEAssistantOutput(BaseModel):
    summary: str
    explanation: str = ""
    target_file: str = ""
    proposed_content: str | None = None
    automate_task_prompt: str = ""

    @field_validator("proposed_content", mode="before")
    @classmethod
    def _coerce_content(cls, value: Any) -> str | None:
        if value is None or value is False:
            return None
        txt = str(value)
        return txt if txt.strip() else None
