# CodeMind — Autonomous AI Software Engineer & Web IDE

> **Developed by Yogendra Karri**

CodeMind is an open-source-first, human-supervised autonomous software engineering platform. It connects to GitHub repositories (or a disposable local fixture repository in Demo Mode), builds a commit-pinned repository index, visualizes module architecture with studio-grade geometric SVG diagrams (exportable to **PDF**, **PNG**, **SVG**, and **Mermaid**), provides a built-in **VS Code Monaco IDE** with an **Antigravity-style AI Copilot** and sandboxed test/code runner powered by our own locally aligned Ollama model (**`codemind-engineer`**), runs a full **LangGraph** multi-agent pipeline on isolated per-task Git branches, enforces static security & code reviews, and opens Draft Pull Requests only after explicit human approval.

---

## Key Capabilities & Features

- **Built-In VS Code Monaco IDE + Sandbox Runner + AI Bot (`/repositories/:id/ide`)**:
  - Offline-bundled VS Code **Monaco Editor** (`vs-dark` / `vs`) with Explorer file tree, multi-tab buffers, `Ctrl+S` safe workspace persistence (protected paths guarded), and syntax highlighting.
  - **Integrated Terminal & Runner**: Executes `pytest`/test suites or active `.py` files through `SandboxProvider` (never arbitrary raw shell strings).
  - **Antigravity-Style AI Copilot**: Powered by local **Ollama (`codemind-engineer:latest`)** — explains code, proposes structured edits, saves & runs tests in one click, or escalates straight into a full autonomous PR workflow.
- **Own Domain-Specialized Ollama LLM (`codemind-engineer`) + Optional Cloud**:
  - Built on `qwen2.5-coder:1.5b` via [Modelfile.codemind](scripts/Modelfile.codemind) + SFT dataset ([generate_training_dataset.py](scripts/generate_training_dataset.py)), optional GPU LoRA pipeline ([finetune_codemind.py](scripts/finetune_codemind.py)), and reproducible evaluation harness ([eval_codemind_model.py](scripts/eval_codemind_model.py)).
  - **Google Gemini AI** and **OpenAI-compatible** servers remain 100% optional fallbacks.
- **Google Sites Material 3 UI + System Auto Dark/Light Theme**:
  - Automatically tracks your OS theme preference (**System Auto (Google)**) across **Google Sites Light** (`#f8f9fa` / `#1a73e8`) and **Google Dark Carbon** (`#131314` / `#8ab4f8`), plus **Nord Frost**.
- **Repository Intelligence & Studio SVG Architecture Flowcharts**:
  - Commit-SHA-pinned file indexing with `.env`/key/binary/oversized exclusions, XSS-safe Markdown README rendering, and AI-synthesized / AST vector flowcharts (**Triangles**, **Diamonds**, **Cards**, **Cylinders**, **Hexagons** with glowing socket ports and **PDF/PNG/SVG/Mermaid** exports).
- **Deterministic Multi-Agent Workflow & Visual Tool Timeline (LangGraph)**:
  - `queued → repository_analysis → planning → awaiting_plan_approval → implementation → testing → debugging (bounded) → security_review → code_review → awaiting_change_approval → ready_for_pr → pr_created → completed`
  - **Zero code writes before Plan Approval**; **zero PR creation before Final Change Approval**. Never pushes to `main` or merges automatically.
  - Visual Agent & Tool Execution Timeline with filter tabs (`All`, `Tools`, `Agents`, `Gates`), duration & exit-code chips, and expandable I/O payloads.
- **Real GitHub Integration & Security Hardening**:
  - Least-privilege GitHub OAuth 2.0, single-use `state`, `HttpOnly` cookies, CSRF double-submit, Fernet-encrypted token store, Bandit static scanning, secret redaction, SSRF/Git-RCE guards, rate limiting, and immutable audit logs.

---

## Complete Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite (chunk-split), Tailwind CSS, Monaco Editor (`@monaco-editor/react`, offline workers), TanStack Query, React Router, Lucide Icons, Recharts, jsPDF |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Uvicorn, HTTPX (streaming) |
| **Agent Orchestration** | LangGraph (`StateGraph`), deterministic typed state, versioned prompts with `<untrusted_repo_content>` boundaries |
| **AI & Model Specialization** | Ollama (`codemind-engineer:latest` custom Modelfile, primary local inference) + optional SFT/LoRA pipeline + optional Gemini & OpenAI-compatible adapters |
| **Repository Intelligence** | GitPython / Git CLI, `ripgrep` (`rg`) + safe Python fallback, Python AST + Tree-sitter (optional), custom vector SVG + Mermaid dependency graph generator |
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
