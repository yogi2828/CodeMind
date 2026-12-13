# CodeMind — Autonomous AI Software Engineer

> **Developed by Yogendra Karri**

CodeMind is an open-source-first, human-supervised autonomous software engineering platform. It connects to GitHub repositories (or a disposable local fixture repository in Demo Mode), builds a commit-pinned repository index, visualizes module architecture with interactive geometric SVG diagrams (exportable to **PDF**, **SVG**, and **Mermaid**), generates structured implementation plans for human approval, applies edits on isolated per-task Git branches, executes tests inside a sandboxed runner, performs static security and code reviews, and opens Draft Pull Requests only after explicit final approval.

---

## Key Capabilities & Features

- **Real GitHub Integration & Local Demo Mode**:
  - Least-privilege GitHub OAuth 2.0 flow with single-use `state`, `HttpOnly` cookies, CSRF protection, and Fernet-encrypted token storage at rest.
  - One-click **Import GitHub Issue** into tasks and live **Branch Picker**.
  - Full offline **Demo Mode** backed by a real local Git repository (`fixtures/sample-repo`).
- **Repository Intelligence & Interactive Visual Diagrams**:
  - Commit-SHA-pinned file indexing with `.env`/key/binary/oversized exclusions and symlink-escape protection.
  - Presentable **Markdown README & `.md` File Preview** (XSS-safe formatted rendering with raw-source toggle).
  - **Interactive Geometric SVG Architecture Diagram** (`Repository Detail -> Architecture`):
    - **Triangles** = Manifests & Config
    - **Diamonds** = Entry Points
    - **Rounded Rectangles** = UI / API / Core Modules
    - **Cylinders** = Data & Models
    - **Hexagons** = Test Suites
    - Directed curved dependency arrows from real Python AST & JS/TS import parsing, interactive node inspection, zoom controls, **Download PDF**, **Download SVG**, **Copy Mermaid**, and **Export `.mmd`**.
- **Deterministic Multi-Agent Workflow (LangGraph)**:
  - `queued → repository_analysis → planning → awaiting_plan_approval → implementation → testing → debugging (bounded) → security_review → code_review → awaiting_change_approval → ready_for_pr → pr_created → completed`
  - **Zero code writes before Plan Approval**; **zero PR creation before Final Change Approval**.
  - Never pushes to default branches or merges automatically.
  - Live SSE event timeline with `Last-Event-ID` backfill, agent token/latency telemetry, and **Delete** controls with confirmation dialogs across repositories, tasks, artifacts, and connections.
- **Local-First AI Without Mandatory Paid Keys**:
  - Streaming **Ollama** adapter (`keep_alive`, timeout controls, small-model schema coercion, and automatic JSON repair retry) + **OpenAI-compatible** endpoint adapter.
- **4 Persistent UI Themes**:
  - Switch seamlessly between **Midnight Slate**, **Obsidian Carbon**, **Nord Frost**, and **Daylight Paper** from the top bar or **Settings**.
- **Security & Isolation**:
  - `SandboxProvider` contract with hardened rootless **Podman/Docker** (`--network=none`, `--read-only`, `--cap-drop=ALL`, non-root UID, resource limits) and explicitly labeled `LocalUnsafeSandbox` for dev.
  - Bandit static analysis + hardcoded secret/unsafe-pattern scanner, SSRF & Git `ext::`/argument-injection validation, sliding-window rate limiting, and immutable audit logs.

---

## Complete Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite (chunk-split), Tailwind CSS, TanStack Query, React Router, Lucide Icons, Recharts, jsPDF (lazy-loaded PDF export) |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Uvicorn, HTTPX (streaming) |
| **Agent Orchestration** | LangGraph (`StateGraph`), deterministic typed state, versioned prompts with `<untrusted_repo_content>` boundaries |
| **AI Inference** | Ollama (default local streaming adapter) + OpenAI-compatible adapter (works with Groq, LM Studio, vLLM, Google AI Studio, OpenRouter) |
| **Repository Intelligence** | GitPython / Git CLI, `ripgrep` (`rg`) + safe Python fallback, Python AST + Tree-sitter (optional), custom SVG + Mermaid dependency graph generator |
| **Execution & Isolation** | `SandboxProvider`, Rootless Podman / Docker (`--network=none`, `--read-only`, `--cap-drop=ALL`), `LocalUnsafeSandbox` (dev-only) |
| **Security & Quality** | Bandit, Fernet encryption (`cryptography`), CSRF double-submit, HMAC-SHA256 webhooks, sliding-window rate limiting, Ruff, Mypy, Pytest, Vitest, Playwright |
| **Database** | SQLite (WAL mode) for local laptops; PostgreSQL 16 (`psycopg[binary]`) for cloud/shared hosting |

---

## Application Architecture

```mermaid
flowchart TB
  U[Developer Browser] --> WEB[React + TypeScript + Vite Web App]
  WEB -->|REST + HttpOnly Cookie + CSRF| API[FastAPI Backend /api/v1]
  WEB -->|SSE Last-Event-ID Stream| EVENTS[Task Event Stream]
  API --> EVENTS
  API --> AUTH[Auth, Rate Limiter & Fernet Token Store]
  API --> DB[(SQLite / PostgreSQL)]
  API --> ORCH[LangGraph Stateful Orchestrator / Worker]
  ORCH --> LLM[Streaming LLM Provider Adapter]
  LLM --> OLLAMA[Ollama / OpenAI-Compatible Endpoint]
  ORCH --> IDX[Repo Intelligence + AST/Import SVG Flow + ripgrep]
  ORCH --> WS[Task Git Branch & Workspace Manager]
  ORCH --> RUN[SandboxProvider Interface]
  RUN -->|Isolated Container| PODMAN[Rootless Podman / Docker Runner]
  RUN -->|Dev-only labeled unsafe| UNSAFE[LocalUnsafeSandbox]
  ORCH --> SEC[Bandit & Secret Scanner]
  ORCH --> GH[GitHub REST Client]
  ORCH --> ART[(Artifacts & Immutable Audit Log)]
```

### Multi-Agent Task Lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> repository_analysis
  repository_analysis --> planning
  planning --> awaiting_plan_approval
  awaiting_plan_approval --> implementation: Human Approves Plan
  awaiting_plan_approval --> rejected: Human Rejects Plan
  implementation --> testing
  testing --> debugging: Tests Failed & Retries Remain
  debugging --> testing
  testing --> security_review: Passed or Explicitly not_run
  security_review --> code_review
  code_review --> awaiting_change_approval
  awaiting_change_approval --> ready_for_pr: Human Approves Diff
  awaiting_change_approval --> rejected: Human Rejects Diff
  ready_for_pr --> pr_created
  pr_created --> completed
```

---

## Quick Local Setup

### Prerequisites
- **Python 3.11+**, **Node.js 20+ (LTS)**, **Git**, **Ollama** (or a Gemini / OpenAI-compatible API key), and optional **Podman / Docker** + **ripgrep**.

### 1. Configure `.env`
```powershell
Copy-Item .env.example .env
```
*(Linux/macOS: `cp .env.example .env`)*

Generate local random secrets for `APP_SECRET_KEY` and `TOKEN_ENCRYPTION_KEY`:
```powershell
python -c "import secrets; print('APP_SECRET_KEY=' + secrets.token_urlsafe(32))"
python -c "from cryptography.fernet import Fernet; print('TOKEN_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### 2. Backend Setup & Migrations
```powershell
cd apps\api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,treesitter]"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
*(Linux/macOS: use `.venv/bin/...`)*

### 3. Frontend Setup
```powershell
cd apps\web
npm.cmd install
npm.cmd run dev
```
Open **`http://localhost:5173`**.

### 4. Local Ollama Setup
```powershell
ollama serve
ollama pull qwen2.5-coder:1.5b   # Recommended for 8 GB RAM laptops (or qwen2.5-coder:7b for 16+ GB)
```
Then verify connectivity in **Settings -> Test Model Connection**.

### 5. GitHub OAuth Setup (Optional for Live Repos)
1. Create an OAuth App at https://github.com/settings/developers with callback URL `http://localhost:8000/api/v1/auth/github/callback`.
2. Add `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` to `.env`, restart the API, and click **Continue with GitHub OAuth** on `/login`.

---

## Running Tests & Quality Checks

**Backend (`apps/api`):**
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\bandit.exe -r app -ll
```

**Frontend (`apps/web`):**
```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run test
npm.cmd run build
npm.cmd run test:e2e
```

---

## Screenshots & Walkthrough Media

![CodeMind AI Architecture Flow](docs/screenshots/12-repository-architecture-flow.png)

![CodeMind Task Workspace](docs/screenshots/07-task-workspace.png)

- [All App Screenshots](docs/screenshots/)
- [Live Walkthrough Video](docs/media/codemind-walkthrough.webm)

---

*Developed by **Yogendra Karri**.*
