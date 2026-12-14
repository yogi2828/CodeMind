"""Connected repositories, indexing, file tree, preview, and search endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.deps import require_csrf, require_user
from app.db.session import get_db
from app.models.entities import IndexedFile, Repository, RepositoryIndex, User
from app.repository_intelligence.indexer import search_repository
from app.schemas.common import PaginatedResponse
from app.schemas.repository import (
    FilePreviewResponse,
    IDEAssistantRequest,
    IDEAssistantResponse,
    IDEFileSaveRequest,
    IDEFileSaveResponse,
    IDERunRequest,
    IDERunResponse,
    IndexedFileResponse,
    RepositoryCreateRequest,
    RepositoryFlowResponse,
    RepositoryIndexResponse,
    RepositoryIndexSummary,
    RepositoryResponse,
)
from app.services.architecture_flow_service import (
    generate_repository_architecture_with_ai,
    get_repository_architecture,
)
from app.services.ide_service import ask_ide_assistant, run_ide_command, save_ide_file
from app.services.repository_service import (
    connect_repository,
    delete_owned_repository,
    ensure_demo_fixture_repository,
    get_owned_repository,
    index_repository,
    read_repository_file_preview,
    resolve_local_checkout_path,
)

router = APIRouter(prefix="/repositories", tags=["repositories"])


def _to_repo_response(r: Repository) -> RepositoryResponse:
    return RepositoryResponse(
        id=r.id,
        connection_id=r.connection_id,
        provider_repo_id=r.provider_repo_id,
        owner=r.owner,
        name=r.name,
        full_name=r.full_name,
        description=r.description,
        primary_language=r.primary_language,
        default_branch=r.default_branch,
        visibility=r.visibility,
        is_demo=r.is_demo,
        last_indexed_sha=r.last_indexed_sha,
        index_status=r.index_status,
        created_at=r.created_at,
    )


def _to_index_response(idx: RepositoryIndex) -> RepositoryIndexResponse:
    return RepositoryIndexResponse(
        id=idx.id,
        repository_id=idx.repository_id,
        commit_sha=idx.commit_sha,
        status=idx.status,
        file_count=idx.file_count,
        summary=RepositoryIndexSummary.model_validate(idx.summary_json or {}),
        indexed_at=idx.indexed_at,
    )


@router.post("/demo", response_model=RepositoryResponse)
def connect_demo_repository(
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    repo = ensure_demo_fixture_repository(db, user)
    index_repository(db, user, repo.id)
    db.refresh(repo)
    return _to_repo_response(repo)


@router.post("", response_model=RepositoryResponse)
def create_repository(
    payload: RepositoryCreateRequest,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    repo = connect_repository(db, user, payload)
    return _to_repo_response(repo)


@router.get("", response_model=PaginatedResponse[RepositoryResponse])
def list_repositories(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RepositoryResponse]:
    total = db.scalar(select(func.count(Repository.id)).where(Repository.user_id == user.id)) or 0
    rows = list(
        db.scalars(
            select(Repository)
            .where(Repository.user_id == user.id)
            .order_by(Repository.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return PaginatedResponse(
        items=[_to_repo_response(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/{repository_id}", response_model=RepositoryResponse)
def get_repository(
    repository_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    return _to_repo_response(get_owned_repository(db, user, repository_id))


@router.delete("/{repository_id}")
def delete_repository_endpoint(
    repository_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    delete_owned_repository(db, user, repository_id)
    return {"status": "deleted"}


@router.post("/{repository_id}/index", response_model=RepositoryIndexResponse)
def trigger_index(
    repository_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RepositoryIndexResponse:
    idx = index_repository(db, user, repository_id)
    return _to_index_response(idx)


@router.get("/{repository_id}/index-status", response_model=RepositoryIndexResponse | None)
def get_index_status(
    repository_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> RepositoryIndexResponse | None:
    repo = get_owned_repository(db, user, repository_id)
    idx = db.scalar(
        select(RepositoryIndex)
        .where(RepositoryIndex.repository_id == repo.id)
        .order_by(RepositoryIndex.indexed_at.desc())
    )
    return _to_index_response(idx) if idx else None


@router.get("/{repository_id}/files", response_model=PaginatedResponse[IndexedFileResponse])
def list_repository_files(
    repository_id: str,
    include_excluded: bool = False,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[IndexedFileResponse]:
    repo = get_owned_repository(db, user, repository_id)
    idx = db.scalar(
        select(RepositoryIndex)
        .where(RepositoryIndex.repository_id == repo.id)
        .order_by(RepositoryIndex.indexed_at.desc())
    )
    if not idx:
        return PaginatedResponse(items=[], total=0, limit=limit, offset=offset)

    stmt = select(IndexedFile).where(IndexedFile.index_id == idx.id)
    count_stmt = select(func.count(IndexedFile.id)).where(IndexedFile.index_id == idx.id)
    if not include_excluded:
        stmt = stmt.where(IndexedFile.excluded_reason.is_(None))
        count_stmt = count_stmt.where(IndexedFile.excluded_reason.is_(None))

    total = db.scalar(count_stmt) or 0
    rows = list(db.scalars(stmt.order_by(IndexedFile.path.asc()).limit(limit).offset(offset)))
    return PaginatedResponse(
        items=[
            IndexedFileResponse(
                id=f.id,
                path=f.path,
                language=f.language,
                size_bytes=f.size_bytes,
                content_hash=f.content_hash,
                symbols=f.symbol_metadata_json or [],
                excluded_reason=f.excluded_reason,
            )
            for f in rows
        ],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get("/{repository_id}/file-preview", response_model=FilePreviewResponse)
def preview_file(
    repository_id: str,
    path: str = Query(min_length=1),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> FilePreviewResponse:
    data = read_repository_file_preview(db, user, repository_id, path)
    return FilePreviewResponse.model_validate(data)


@router.get("/{repository_id}/branches")
async def list_repository_branches(
    repository_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[str]:
    """Return available branch names for a connected repository."""
    repo = get_owned_repository(db, user, repository_id)
    if repo.is_demo or not repo.connection_id:
        return [repo.default_branch]

    from app.core.errors import AppError
    from app.integrations.github.client import GitHubClient
    from app.models.entities import GitHubConnection
    from app.services.auth_service import get_decrypted_github_token

    conn = db.get(GitHubConnection, repo.connection_id)
    if not conn or conn.status != "connected":
        return [repo.default_branch]
    try:
        token = get_decrypted_github_token(conn)
        branches = await GitHubClient(access_token=token).list_branches(repo.owner, repo.name)
        names = [str(b["name"]) for b in branches if b.get("name")]
        return names or [repo.default_branch]
    except AppError:
        return [repo.default_branch]


@router.get("/{repository_id}/architecture", response_model=RepositoryFlowResponse)
async def get_repository_architecture_flow(
    repository_id: str,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> RepositoryFlowResponse:
    """Return AI-synthesized (if cached/auto) or static AST architecture flow diagram."""
    return await get_repository_architecture(db, user, repository_id)


@router.post("/{repository_id}/architecture/generate", response_model=RepositoryFlowResponse)
async def generate_repository_architecture_flow(
    repository_id: str,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RepositoryFlowResponse:
    """Explicitly synthesize and cache a fresh AI architecture flow diagram."""
    return await generate_repository_architecture_with_ai(db, user, repository_id)


@router.get("/{repository_id}/search")
def search_repo_endpoint(
    repository_id: str,
    q: str = Query(min_length=1, max_length=200),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    repo = get_owned_repository(db, user, repository_id)
    checkout_path, _ = resolve_local_checkout_path(db, repo)
    return search_repository(checkout_path, q)


@router.put("/{repository_id}/ide/file", response_model=IDEFileSaveResponse)
def save_ide_file_endpoint(
    repository_id: str,
    payload: IDEFileSaveRequest,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> IDEFileSaveResponse:
    """Save file edits from the built-in VS Code Monaco IDE (enforces protected path & symlink checks)."""
    return save_ide_file(db, user, repository_id, rel_path=payload.path, content=payload.content)


@router.post("/{repository_id}/ide/run", response_model=IDERunResponse)
def run_ide_command_endpoint(
    repository_id: str,
    payload: IDERunRequest,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> IDERunResponse:
    """Run repository test suite or active Python file through the configured SandboxProvider."""
    return run_ide_command(db, user, repository_id, mode=payload.mode, file_path=payload.file_path)


@router.post("/{repository_id}/ide/assistant", response_model=IDEAssistantResponse)
async def ask_ide_assistant_endpoint(
    repository_id: str,
    payload: IDEAssistantRequest,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> IDEAssistantResponse:
    """Invoke Antigravity-style AI Copilot inside the IDE powered by the configured LLM."""
    return await ask_ide_assistant(db, user, repository_id, payload)
