"""AI-synthesized and static AST repository architecture flow generation with caching."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agents.graph import build_user_llm_provider
from app.agents.llm_provider import GeminiProvider, LLMProvider
from app.agents.prompts import UNTRUSTED_DATA_NOTICE, wrap_untrusted_content
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.entities import Repository, User
from app.repository_intelligence.indexer import (
    build_repository_flow_graph,
    index_repository_directory,
    resolve_safe_repo_path,
)
from app.schemas.agents import AIArchitectureFlow
from app.schemas.repository import (
    RepoFlowEdge,
    RepoFlowNode,
    RepoFlowStage,
    RepositoryFlowResponse,
)
from app.services.repository_service import get_owned_repository, resolve_local_checkout_path

logger = logging.getLogger(__name__)

ARCHITECT_FLOW_SYSTEM_PROMPT = f"""You are a Principal Software Architect designing a clear,
executive-grade system architecture & execution flow diagram for a repository.
{UNTRUSTED_DATA_NOTICE}

Design a clean LEFT-TO-RIGHT operational system flowchart showing how the software works end-to-end:
- Organize the architecture into 3 or 4 progressive stages (stage index 0, 1, 2, 3), strictly left-to-right:
  Stage 0: Configuration & Inputs (manifests, schemas, settings)
  Stage 1: Entry Points / Public Interface / Gateways (CLI, routers, UI, public API exports)
  Stage 2: Core Processing & Data Flow (domain logic, validators, serializers, data stores)
  Stage 3: Automated Quality & Verification (test suites, linters, assertions)
- Produce 5 to 10 distinct functional component nodes:
  - If the repository has few files, decompose exported modules/functions into their logical subsystems
    (for example: Config Manifest, Entry API/Gateway, Core Engine, Validation Guard / Data Aggregator,
    and Test Verification Gate) rather than emitting only 3 generic file boxes.
  - NEVER include README.md or markdown docs in `files` when source/config files exist.
  - Every node MUST reference at least one exact real file path from the Indexed Files list.
- Choose varied geometric `shape` values:
  - "triangle": manifests, build config, schemas, environment setup
  - "diamond": entry points, API routers, CLI dispatchers, validation/decision guards
  - "rect": core domain engines, UI views, processing workers, services
  - "cylinder": databases, state stores, data aggregators, serializers, caches
  - "hexagon": test suites, linters, QA verification gates
- Edges MUST flow cleanly LEFT-TO-RIGHT (`source.stage <= target.stage`) with 1 to 3 action words:
  e.g., "Configures", "Routes to", "Validates", "Transforms", "Aggregates", "Verified by".
  (Connect Core/Data components forward -> "Verified by" -> QA Hexagon rather than backward loops.)

Return ONLY valid JSON matching this schema:
{{
  "title": "Concise System Architecture Title",
  "summary": "1-2 sentence architectural overview explaining how data and execution flow.",
  "stages": [
    {{"index": 0, "title": "Configuration & Setup", "subtitle": "Runtime & dependencies"}}
  ],
  "nodes": [
    {{
      "id": "kebab-case-id",
      "title": "Readable Component Name",
      "layer": "manifests|entrypoints|ui|api|core|data|tests",
      "shape": "triangle|diamond|rect|cylinder|hexagon",
      "stage": 0,
      "description": "Concise 1-line explanation of this component's role.",
      "files": ["exact/path/from/index.py"]
    }}
  ],
  "edges": [
    {{"source": "node-id-a", "target": "node-id-b", "label": "Short verb", "kind": "flow|imports|data|tests"}}
  ]
}}"""


def _cache_file_path(repo_id: str, commit_sha: str) -> Path:
    settings = get_settings()
    root = settings.resolve_storage_path(settings.repo_cache_path)
    safe_sha = "".join(c for c in commit_sha[:12] if c.isalnum()) or "head"
    return root / f"arch_flow_{repo_id}_{safe_sha}.json"


def _read_cached_flow(repo_id: str, commit_sha: str) -> RepositoryFlowResponse | None:
    path = _cache_file_path(repo_id, commit_sha)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return RepositoryFlowResponse.model_validate(raw)
    except Exception:
        return None


def _write_cached_flow(flow: RepositoryFlowResponse) -> None:
    path = _cache_file_path(flow.repository_id, flow.commit_sha)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(flow.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(path)


def _static_dict_to_response(repo: Repository, raw: dict[str, Any]) -> RepositoryFlowResponse:
    return RepositoryFlowResponse.model_validate(
        {
            "repository_id": repo.id,
            "full_name": repo.full_name,
            **raw,
        }
    )


def _validate_and_ground_ai_flow(
    *,
    repo: Repository,
    commit_sha: str,
    ai_flow: AIArchitectureFlow,
    indexed_files_map: dict[str, Any],
    provider_name: str,
    model_name: str,
    static_raw: dict[str, Any],
) -> RepositoryFlowResponse:
    """Ground AI architectural nodes strictly against real indexed repository files."""
    if not ai_flow.nodes:
        raise AppError("empty_ai_flow", "AI returned zero architecture nodes.", 502)

    valid_paths = set(indexed_files_map.keys())
    shape_defaults = {
        "manifests": "triangle",
        "entrypoints": "diamond",
        "ui": "rect",
        "api": "rect",
        "core": "rect",
        "data": "cylinder",
        "tests": "hexagon",
    }
    layer_titles = dict(static_raw.get("layers") or {})

    nodes: list[RepoFlowNode] = []
    seen_ids: set[str] = set()
    for idx, n in enumerate(ai_flow.nodes[:16]):
        nid = n.id.strip() or f"node-{idx}"
        if nid in seen_ids:
            nid = f"{nid}-{idx}"
        seen_ids.add(nid)

        grounded_files = [p for p in n.files if p in valid_paths]
        if not grounded_files and valid_paths:
            # Fuzzy suffix match for small models dropping prefixes
            for fp in n.files:
                matched = [vp for vp in valid_paths if vp.endswith(fp.lstrip("./"))]
                if matched:
                    grounded_files.append(matched[0])
        if not grounded_files:
            # Fallback to same-layer static file if available
            same_layer = [
                sn["path"]
                for sn in static_raw.get("nodes", [])
                if sn.get("layer") == n.layer and sn.get("path") in valid_paths
            ]
            if same_layer:
                grounded_files = [same_layer[0]]

        primary_path = grounded_files[0] if grounded_files else (next(iter(valid_paths), repo.name))
        primary_meta = indexed_files_map.get(primary_path)

        symbols: list[str] = []
        total_syms = 0
        for gp in grounded_files:
            meta = indexed_files_map.get(gp)
            if meta:
                total_syms += len(meta.symbols)
                for s in meta.symbols:
                    if s["name"] not in symbols:
                        symbols.append(s["name"])

        nodes.append(
            RepoFlowNode(
                id=nid,
                label=Path(primary_path).name if primary_path else n.title,
                path=primary_path,
                layer=n.layer,
                language=primary_meta.language if primary_meta else "mixed",
                symbol_count=total_syms,
                symbols=symbols[:8],
                title=n.title.strip()[:48],
                description=n.description.strip()[:160],
                files=grounded_files,
                stage=max(0, min(6, n.stage)),
                shape=n.shape or shape_defaults.get(n.layer, "rect"),
            )
        )

    # Compact stage numbers cleanly (0..K)
    used_stages = sorted({rnode.stage for rnode in nodes})
    stage_remap = {old: new for new, old in enumerate(used_stages)}
    for rnode in nodes:
        rnode.stage = stage_remap[rnode.stage]

    stage_lookup = {s.index: s for s in ai_flow.stages}
    stages: list[RepoFlowStage] = []
    for idx, old_idx in enumerate(used_stages):
        ai_st = stage_lookup.get(old_idx)
        stages.append(
            RepoFlowStage(
                index=idx,
                key=f"stage-{idx}",
                title=(ai_st.title if ai_st else f"Stage {idx + 1}")[:40],
                subtitle=(ai_st.subtitle if ai_st else "")[:60],
            )
        )

    node_id_set = {rnode.id for rnode in nodes}
    edges: list[RepoFlowEdge] = []
    seen_edges: set[tuple[str, str]] = set()
    for e in ai_flow.edges[:40]:
        if e.source in node_id_set and e.target in node_id_set and e.source != e.target:
            key = (e.source, e.target)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append(
                    RepoFlowEdge(
                        source=e.source,
                        target=e.target,
                        kind=e.kind,
                        label=(e.label.strip()[:28] or e.kind.title()),
                    )
                )

    # Build Mermaid source for export parity
    mermaid_lines = ["flowchart LR"]
    m_ids = {rnode.id: f"N{i}" for i, rnode in enumerate(nodes)}
    for rstage in stages:
        st_nodes = [rnode for rnode in nodes if rnode.stage == rstage.index]
        if not st_nodes:
            continue
        safe_st = rstage.title.replace('"', "'")
        mermaid_lines.append(f'  subgraph {rstage.key}["{safe_st}"]')
        for rnode in st_nodes:
            safe_title = (rnode.title or rnode.label).replace('"', "'")
            mermaid_lines.append(f'    {m_ids[rnode.id]}["{safe_title}"]')
        mermaid_lines.append("  end")
    for edge in edges:
        lbl = (edge.label or edge.kind).replace("|", "/")
        mermaid_lines.append(f"  {m_ids[edge.source]} -->|{lbl}| {m_ids[edge.target]}")

    return RepositoryFlowResponse(
        repository_id=repo.id,
        full_name=repo.full_name,
        commit_sha=commit_sha,
        title=ai_flow.title.strip()[:80],
        summary=ai_flow.summary.strip()[:300],
        generation_mode="ai_synthesized",
        ai_provider=provider_name,
        ai_model=model_name,
        node_count=len(nodes),
        edge_count=len(edges),
        layers=layer_titles,
        stages=stages,
        nodes=nodes,
        edges=edges,
        mermaid_diagram="\n".join(mermaid_lines),
    )


def _build_ai_flow_prompt_context(
    repo: Repository,
    checkout_path: Path,
    commit_sha: str,
    static_raw: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    index_res = index_repository_directory(checkout_path, commit_sha)
    indexed_files_map = {f.path: f for f in index_res.files if not f.excluded_reason}

    code_files_map = {
        p: f for p, f in indexed_files_map.items() if f.language not in {"markdown", "text"}
    }
    preferred_map = code_files_map if code_files_map else indexed_files_map

    file_summaries: list[str] = []
    for f in list(preferred_map.values())[:60]:
        syms = ", ".join(s["name"] for s in f.symbols[:8])
        file_summaries.append(f"- {f.path} [{f.language}]" + (f" (symbols: {syms})" if syms else ""))

    edge_summaries = [
        f"- {e['source']} --({e['kind']})--> {e['target']}" for e in static_raw.get("edges", [])[:40]
    ]

    key_snippets: list[str] = []
    root_resolved = checkout_path.resolve()
    code_candidates = [
        f.path
        for f in preferred_map.values()
        if f.language in {"python", "typescript", "javascript"}
    ][:4]
    snippet_paths = list(dict.fromkeys(index_res.entry_points + index_res.manifests + code_candidates))[:6]
    for cand in snippet_paths:
        if cand in preferred_map and not cand.lower().endswith(".md"):
            try:
                txt = resolve_safe_repo_path(root_resolved, cand).read_text(encoding="utf-8", errors="replace")[:1100]
                key_snippets.append(f"### {cand}\n{txt}")
            except (AppError, OSError):
                continue

    context_blob = (
        f"Repository: {repo.full_name}\n"
        f"Description: {repo.description or 'N/A'}\n"
        f"Languages: {index_res.languages}\n"
        f"Manifests: {[m for m in index_res.manifests if not m.lower().endswith('.md')]}\n"
        f"Entry points: {index_res.entry_points}\n"
        f"Test commands: {index_res.test_commands}\n\n"
        "Indexed Files:\n" + "\n".join(file_summaries) + "\n\n"
        "Static Import Edges:\n" + ("\n".join(edge_summaries) or "(none detected)") + "\n\n"
        f"README Excerpt:\n{index_res.readme_excerpt[:1000]}\n\n"
        + ("\n\n".join(key_snippets) if key_snippets else "")
    )
    user_prompt = (
        "Analyze the repository below and generate a clean, executive architectural flow diagram.\n\n"
        + wrap_untrusted_content("repository_architecture_context", context_blob)
    )
    return user_prompt, preferred_map


async def generate_repository_architecture_with_ai(
    db: Session,
    user: User,
    repository_id: str,
    *,
    llm_override: LLMProvider | None = None,
) -> RepositoryFlowResponse:
    """Explicitly synthesize and cache a structured AI architecture flow diagram."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, commit_sha = resolve_local_checkout_path(db, repo)
    static_raw = build_repository_flow_graph(checkout_path, commit_sha)
    user_prompt, indexed_files_map = _build_ai_flow_prompt_context(
        repo, checkout_path, commit_sha, static_raw
    )
    llm = llm_override or build_user_llm_provider(db, user.id)
    ai_flow, _resp = await llm.generate_structured(
        system_prompt=ARCHITECT_FLOW_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=AIArchitectureFlow,
    )
    result = _validate_and_ground_ai_flow(
        repo=repo,
        commit_sha=commit_sha,
        ai_flow=ai_flow,
        indexed_files_map=indexed_files_map,
        provider_name=llm.provider_name,
        model_name=llm.model_name,
        static_raw=static_raw,
    )
    _write_cached_flow(result)
    return result


async def get_repository_architecture(
    db: Session,
    user: User,
    repository_id: str,
) -> RepositoryFlowResponse:
    """Return cached AI architecture flow if available, auto-synthesize when fast cloud AI is ready, else static AST."""
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, commit_sha = resolve_local_checkout_path(db, repo)

    cached = _read_cached_flow(repo.id, commit_sha)
    if cached is not None:
        return cached

    llm = build_user_llm_provider(db, user.id, timeout_override=25)
    # Auto-synthesize seamlessly when fast keyed API (Gemini) is ready; keep local/CI snappy otherwise.
    if isinstance(llm, GeminiProvider) and llm.api_key:
        try:
            return await generate_repository_architecture_with_ai(
                db, user, repository_id, llm_override=llm
            )
        except Exception as exc:
            logger.warning("Auto AI architecture synthesis fell back to static AST: %s", exc)

    static_raw = build_repository_flow_graph(checkout_path, commit_sha)
    return _static_dict_to_response(repo, static_raw)
