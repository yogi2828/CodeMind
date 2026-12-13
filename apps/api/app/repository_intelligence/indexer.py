"""Safe repository indexing, secret/binary exclusions, manifest/test discovery, and symbol extraction."""

from __future__ import annotations

import ast
import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.errors import AppError

EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    ".next",
    ".turbo",
    "coverage",
}

SECRET_FILENAME_PATTERNS = [
    re.compile(r"^\.env(\..+)?$", re.IGNORECASE),
    re.compile(r".*\.(pem|key|p12|pfx|jks|keystore)$", re.IGNORECASE),
    re.compile(r"^(id_rsa|id_ed25519|id_dsa)(\.pub)?$", re.IGNORECASE),
    re.compile(r"^(\.npmrc|\.pypirc|\.netrc|credentials\.json|secrets?\.(json|ya?ml|toml))$", re.IGNORECASE),
]

LANGUAGE_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".json": "json",
    ".md": "markdown",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".css": "css",
    ".html": "html",
    ".sql": "sql",
    ".sh": "shell",
    ".ps1": "powershell",
}

MANIFEST_NAMES = {
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "Makefile",
    "README.md",
}

MAX_FILE_BYTES = 512 * 1024  # 512 KB
MAX_INDEX_FILES = 5000


@dataclass
class IndexedFileRecord:
    path: str
    language: str
    size_bytes: int
    content_hash: str
    symbols: list[dict[str, Any]] = field(default_factory=list)
    excluded_reason: str | None = None


@dataclass
class RepoIndexResult:
    commit_sha: str
    files: list[IndexedFileRecord]
    languages: dict[str, int]
    manifests: list[str]
    test_commands: list[str]
    entry_points: list[str]
    key_directories: list[str]
    readme_excerpt: str
    excluded_count: int


def resolve_safe_repo_path(repo_root: Path, rel_path: str) -> Path:
    """Canonicalize a relative path and reject traversal or symlink escape."""
    if not rel_path or rel_path.startswith(("/", "\\")) or ".." in Path(rel_path).parts:
        raise AppError("invalid_path", f"Path '{rel_path}' is outside repository boundaries.", 400)
    if ":" in rel_path.split("/")[0]:
        raise AppError("invalid_path", f"Absolute drive path '{rel_path}' is rejected.", 400)

    root_resolved = repo_root.resolve()
    candidate = (root_resolved / rel_path).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise AppError("path_escape", f"Symlink or path '{rel_path}' escapes repository root.", 400) from exc

    if candidate.parts and ".git" in candidate.relative_to(root_resolved).parts:
        raise AppError("protected_path", "Access to .git metadata is prohibited.", 403)
    return candidate


def _is_secret_filename(name: str) -> bool:
    return any(pattern.match(name) for pattern in SECRET_FILENAME_PATTERNS)


def _is_binary_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def _extract_python_symbols(content: str) -> list[dict[str, Any]]:
    symbols: list[dict[str, Any]] = []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return symbols
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append({"kind": "function", "name": node.name, "line": node.lineno})
        elif isinstance(node, ast.ClassDef):
            symbols.append({"kind": "class", "name": node.name, "line": node.lineno})
    return sorted(symbols, key=lambda item: int(item["line"]))[:100]


def _extract_js_ts_symbols(content: str) -> list[dict[str, Any]]:
    symbols: list[dict[str, Any]] = []
    pattern = re.compile(
        r"^(?:export\s+)?(?:async\s+)?(?:function|class|interface|type)\s+([A-Za-z_][A-Za-z0-9_]*)",
        re.MULTILINE,
    )
    for match in pattern.finditer(content):
        line_no = content[: match.start()].count("\n") + 1
        symbols.append({"kind": "symbol", "name": match.group(1), "line": line_no})
    return symbols[:100]


def extract_symbols(language: str, content: str) -> list[dict[str, Any]]:
    if language == "python":
        return _extract_python_symbols(content)
    if language in {"typescript", "javascript"}:
        return _extract_js_ts_symbols(content)
    return []


def _discover_test_commands(repo_root: Path, manifests: list[str]) -> list[str]:
    commands: list[str] = []
    if any(m in manifests for m in ("pyproject.toml", "setup.py", "requirements.txt")):
        if (repo_root / "tests").exists() or list(repo_root.glob("**/test_*.py")):
            commands.append("pytest")
    if "package.json" in manifests:
        pkg_path = repo_root / "package.json"
        try:
            import json

            pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
            scripts = pkg.get("scripts", {})
            if isinstance(scripts, dict) and "test" in scripts:
                commands.append("npm test")
        except (OSError, ValueError):
            pass  # noqa: S110
    if "Cargo.toml" in manifests:
        commands.append("cargo test")
    if "go.mod" in manifests:
        commands.append("go test ./...")
    return commands


def index_repository_directory(repo_root: Path, commit_sha: str) -> RepoIndexResult:
    """Safely walk and index a repository directory without following escaping symlinks."""
    root_resolved = repo_root.resolve()
    files: list[IndexedFileRecord] = []
    languages: dict[str, int] = {}
    manifests: list[str] = []
    entry_points: list[str] = []
    top_dirs: set[str] = set()
    readme_excerpt = ""
    excluded_count = 0

    for current_dir, dirnames, filenames in os.walk(root_resolved, followlinks=False):
        current_path = Path(current_dir)
        # Prune excluded or symlinked directories
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            dir_candidate = current_path / d
            if d in EXCLUDED_DIRS or d.startswith(".") and d not in {".github"}:
                excluded_count += 1
                continue
            if dir_candidate.is_symlink():
                excluded_count += 1
                continue
            if current_path == root_resolved:
                top_dirs.add(d)
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            if len(files) >= MAX_INDEX_FILES:
                break
            file_path = current_path / fname
            rel_posix = file_path.relative_to(root_resolved).as_posix()

            if file_path.is_symlink():
                try:
                    resolved_target = file_path.resolve()
                    resolved_target.relative_to(root_resolved)
                except ValueError:
                    files.append(
                        IndexedFileRecord(
                            path=rel_posix,
                            language="unknown",
                            size_bytes=0,
                            content_hash="",
                            excluded_reason="symlink_escape",
                        )
                    )
                    excluded_count += 1
                    continue

            if _is_secret_filename(fname):
                files.append(
                    IndexedFileRecord(
                        path=rel_posix,
                        language="secret",
                        size_bytes=0,
                        content_hash="",
                        excluded_reason="secret_pattern",
                    )
                )
                excluded_count += 1
                continue

            try:
                size_bytes = file_path.stat().st_size
            except OSError:
                excluded_count += 1
                continue

            if size_bytes > MAX_FILE_BYTES:
                files.append(
                    IndexedFileRecord(
                        path=rel_posix,
                        language="unknown",
                        size_bytes=size_bytes,
                        content_hash="",
                        excluded_reason="oversized_file",
                    )
                )
                excluded_count += 1
                continue

            raw_bytes = file_path.read_bytes()
            if _is_binary_bytes(raw_bytes[:4096]):
                files.append(
                    IndexedFileRecord(
                        path=rel_posix,
                        language="binary",
                        size_bytes=size_bytes,
                        content_hash="",
                        excluded_reason="binary_file",
                    )
                )
                excluded_count += 1
                continue

            content_hash = hashlib.sha256(raw_bytes).hexdigest()
            ext = file_path.suffix.lower()
            language = LANGUAGE_BY_EXT.get(ext, "text")
            if language != "text":
                languages[language] = languages.get(language, 0) + 1

            text = raw_bytes.decode("utf-8", errors="replace")
            symbols = extract_symbols(language, text)

            if fname in MANIFEST_NAMES and "/" not in rel_posix:
                manifests.append(rel_posix)
            if fname in {"main.py", "app.py", "index.ts", "index.tsx", "main.ts", "server.py"}:
                entry_points.append(rel_posix)
            if fname.lower() == "readme.md" and not readme_excerpt:
                readme_excerpt = text[:1500]

            files.append(
                IndexedFileRecord(
                    path=rel_posix,
                    language=language,
                    size_bytes=size_bytes,
                    content_hash=content_hash,
                    symbols=symbols,
                )
            )

    test_commands = _discover_test_commands(root_resolved, manifests)
    return RepoIndexResult(
        commit_sha=commit_sha,
        files=files,
        languages=languages,
        manifests=manifests,
        test_commands=test_commands,
        entry_points=entry_points,
        key_directories=sorted(top_dirs),
        readme_excerpt=readme_excerpt,
        excluded_count=excluded_count,
    )


def search_repository(repo_root: Path, query: str, max_matches: int = 30) -> list[dict[str, Any]]:
    """Search repository text safely using ripgrep if installed or Python fallback."""
    if not query.strip():
        return []

    root_resolved = repo_root.resolve()
    rg_exe = "rg"
    try:
        proc = subprocess.run(  # noqa: S603,S607
            [rg_exe, "--line-number", "--no-heading", "--max-count", "5", "--", query, "."],
            cwd=root_resolved,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode in (0, 1):
            matches: list[dict[str, Any]] = []
            for line in proc.stdout.splitlines():
                parts = line.split(":", 2)
                if len(parts) == 3:
                    rel_path = parts[0].replace("\\", "/")
                    while rel_path.startswith("./"):
                        rel_path = rel_path[2:]
                    if ".git/" in rel_path or _is_secret_filename(Path(rel_path).name):
                        continue
                    matches.append({"path": rel_path, "line": int(parts[1]), "text": parts[2][:200]})
                    if len(matches) >= max_matches:
                        break
            return matches
    except (FileNotFoundError, subprocess.SubprocessError):
        pass

    # Pure Python safe fallback
    results: list[dict[str, Any]] = []
    q_lower = query.lower()
    for path in root_resolved.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root_resolved)
        if any(part in EXCLUDED_DIRS for part in rel.parts) or _is_secret_filename(path.name):
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            continue
        raw = path.read_bytes()
        if _is_binary_bytes(raw[:1024]):
            continue
        for idx, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1):
            if q_lower in line.lower():
                results.append({"path": rel.as_posix(), "line": idx, "text": line[:200]})
                if len(results) >= max_matches:
                    return results
    return results


def _classify_repo_layer(rel_path: str) -> str:
    low = rel_path.lower()
    name = Path(low).name
    if "test" in low or name.startswith("test_") or name.endswith((".test.ts", ".test.tsx", ".spec.ts")):
        return "tests"
    if name in MANIFEST_NAMES or low.startswith(".github/"):
        return "manifests"
    if any(k in low for k in ("/api/", "/routes/", "/views", "urls.py", "router", "controllers/")):
        return "api"
    if any(k in low for k in ("/models/", "models.py", "/db/", "/schemas/", "migrations/", "alembic/")):
        return "data"
    if any(k in low for k in ("/components/", "/features/", "/pages/", "/screens/", "/ui/", ".tsx", ".jsx")):
        return "ui"
    if any(k in name for k in ("main.py", "app.py", "manage.py", "server.py", "index.ts", "index.tsx", "main.ts")):
        return "entrypoints"
    return "core"


def _extract_python_imports(content: str) -> list[str]:
    imports: list[str] = []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return imports
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def _extract_js_imports(content: str) -> list[str]:
    pattern = re.compile(r"""(?:import\s+[^'"]*from\s+|require\s*\(\s*)['"]([^'"]+)['"]""")
    return pattern.findall(content)


def build_repository_flow_graph(repo_root: Path, commit_sha: str) -> dict[str, Any]:
    """Build a real dependency & architectural flow graph for an indexed repository."""
    index_res = index_repository_directory(repo_root, commit_sha)
    all_active = [f for f in index_res.files if not f.excluded_reason]
    # Filter out documentation markdown/text from runtime architecture nodes when code exists
    code_and_config = [f for f in all_active if f.language not in {"markdown", "text"}]
    active_files = code_and_config if code_and_config else all_active

    shape_by_layer = {
        "manifests": "triangle",
        "entrypoints": "diamond",
        "ui": "rect",
        "api": "rect",
        "core": "rect",
        "data": "cylinder",
        "tests": "hexagon",
    }
    stage_order = ["manifests", "entrypoints", "ui", "api", "core", "data", "tests"]
    layer_titles = {
        "manifests": "Manifests & Config",
        "entrypoints": "Entry Points",
        "ui": "UI / Frontend",
        "api": "API / Routes",
        "core": "Core Modules",
        "data": "Data / Models",
        "tests": "Tests & Verification",
    }

    # Build lookup map from module-like tokens to file path
    token_to_path: dict[str, str] = {}
    for f in active_files:
        stem_no_ext = f.path.rsplit(".", 1)[0]
        dotted = stem_no_ext.replace("/", ".")
        token_to_path[dotted] = f.path
        if dotted.endswith(".__init__"):
            token_to_path[dotted.removesuffix(".__init__")] = f.path
        if dotted.startswith("src."):
            short_dot = dotted[4:]
            token_to_path[short_dot] = f.path
            if short_dot.endswith(".__init__"):
                token_to_path[short_dot.removesuffix(".__init__")] = f.path
        token_to_path[Path(f.path).stem] = token_to_path.get(Path(f.path).stem, f.path)

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    root_resolved = repo_root.resolve()

    for f in active_files[:120]:
        layer = _classify_repo_layer(f.path)
        sym_names = [s["name"] for s in f.symbols[:6]]
        human_title = Path(f.path).stem.replace("_", " ").replace("-", " ").title()
        if Path(f.path).name == "__init__.py":
            human_title = f"{Path(f.path).parent.name or 'Package'} Module".title()
        elif Path(f.path).name == "pyproject.toml":
            human_title = "Project Config & Deps"
        elif Path(f.path).name == "package.json":
            human_title = "Node Package Manifest"

        role_desc = (
            f"{layer_titles.get(layer, 'Core')} ({f.language})"
            + (f" exposing {', '.join(sym_names[:3])}" if sym_names else "")
        )
        nodes.append(
            {
                "id": f.path,
                "label": Path(f.path).name,
                "title": human_title,
                "description": role_desc,
                "path": f.path,
                "files": [f.path],
                "layer": layer,
                "shape": shape_by_layer.get(layer, "rect"),
                "stage": stage_order.index(layer) if layer in stage_order else 4,
                "language": f.language,
                "symbol_count": len(f.symbols),
                "symbols": sym_names,
            }
        )
        try:
            file_abs = resolve_safe_repo_path(root_resolved, f.path)
            raw_text = file_abs.read_text(encoding="utf-8", errors="replace")
        except (AppError, OSError):
            continue

        raw_imports: list[str] = []
        if f.language == "python":
            raw_imports = _extract_python_imports(raw_text)
        elif f.language in {"typescript", "javascript"}:
            raw_imports = _extract_js_imports(raw_text)

        for imp in raw_imports:
            target: str | None = None
            norm_imp = imp.removeprefix("./").removeprefix("../").replace("/", ".")
            if imp in token_to_path:
                target = token_to_path[imp]
            elif norm_imp in token_to_path:
                target = token_to_path[norm_imp]
            else:
                last_seg = imp.replace("/", ".").split(".")[-1]
                if last_seg in token_to_path:
                    target = token_to_path[last_seg]
            if target and target != f.path:
                rel_kind = "tests" if layer == "tests" else "imports"
                key = (f.path, target, rel_kind)
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append(
                        {
                            "source": f.path,
                            "target": target,
                            "kind": rel_kind,
                            "label": "Verifies" if rel_kind == "tests" else "Imports",
                        }
                    )

    # Connect isolated manifest nodes to entrypoints/core so pipeline shows config flow
    manifest_ids = [n["id"] for n in nodes if n["layer"] == "manifests"]
    entry_or_core_ids = [n["id"] for n in nodes if n["layer"] in {"entrypoints", "api", "core"}]
    if manifest_ids and entry_or_core_ids:
        for mid in manifest_ids[:2]:
            has_edge = any(e["source"] == mid or e["target"] == mid for e in edges)
            if not has_edge:
                tgt = entry_or_core_ids[0]
                edges.append(
                    {
                        "source": mid,
                        "target": tgt,
                        "kind": "flow",
                        "label": "Configures",
                    }
                )

    # Compact stage indices cleanly across active layers
    present_layers = [k for k in stage_order if any(n["layer"] == k for n in nodes)]
    stage_idx_map = {k: idx for idx, k in enumerate(present_layers)}
    for n in nodes:
        n["stage"] = stage_idx_map.get(n["layer"], 0)
    stages = [
        {
            "index": idx,
            "key": layer_key,
            "title": layer_titles[layer_key],
            "subtitle": f"Stage {idx + 1}",
        }
        for idx, layer_key in enumerate(present_layers)
    ]

    # Build Mermaid flowchart
    mermaid_lines = ["flowchart LR"]
    node_id_map = {n["id"]: f"N{idx}" for idx, n in enumerate(nodes)}
    for layer_key in present_layers:
        title = layer_titles[layer_key]
        layer_nodes = [n for n in nodes if n["layer"] == layer_key]
        mermaid_lines.append(f'  subgraph {layer_key}["{title}"]')
        for n in layer_nodes[:12]:
            nid = node_id_map[n["id"]]
            safe_label = (n["title"] or n["path"]).replace('"', "'")
            mermaid_lines.append(f'    {nid}["{safe_label}"]')
        mermaid_lines.append("  end")

    for e in edges[:60]:
        if e["source"] in node_id_map and e["target"] in node_id_map:
            lbl = e.get("label") or e["kind"]
            mermaid_lines.append(
                f"  {node_id_map[e['source']]} -->|{lbl}| {node_id_map[e['target']]}"
            )

    return {
        "commit_sha": commit_sha,
        "title": "Repository Module Dependency Flow",
        "summary": (
            f"Static AST & import analysis across {len(nodes)} source/config files and "
            f"{len(edges)} dependency connections."
        ),
        "generation_mode": "static_ast",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "layers": layer_titles,
        "stages": stages,
        "nodes": nodes,
        "edges": edges,
        "mermaid_diagram": "\n".join(mermaid_lines),
    }
