import type {
  AISettings,
  AITestResult,
  AgentRun,
  ArtifactItem,
  AuditEvent,
  AuthMe,
  DiffData,
  ExecutionSettings,
  FilePreview,
  Finding,
  GitHubConnection,
  GitHubRemoteRepo,
  IDEAssistantResult,
  IDEFileSaveResult,
  IDERunResult,
  IndexedFile,
  Paginated,
  PullRequestData,
  Repository,
  RepositoryFlow,
  RepositoryIndex,
  Task,
  TaskEvent,
  TaskPlan,
  TestRun,
  ToolExecution,
  WorkerStatus,
} from "./types";

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export class ApiError extends Error {
  code: string;
  status: number;
  requestId?: string;

  constructor(code: string, message: string, status: number, requestId?: string) {
    super(message);
    this.code = code;
    this.status = status;
    this.requestId = requestId;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD" && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  const resp = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers,
  });

  if (!resp.ok) {
    let code = `http_${resp.status}`;
    let message = `Request failed (${resp.status})`;
    let requestId: string | undefined;
    try {
      const data = await resp.json();
      if (data?.error) {
        code = data.error.code || code;
        message = data.error.message || message;
        requestId = data.error.request_id;
      }
    } catch {
      // non-JSON response
    }
    throw new ApiError(code, message, resp.status, requestId);
  }
  if (resp.status === 204) {
    return undefined as T;
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; environment: string }>("/health"),
  ready: () =>
    request<{
      status: string;
      database: string;
      worker_mode: string;
      sandbox_provider: string;
      sandbox_unsafe: boolean;
      demo_mode: boolean;
    }>("/ready"),

  authMe: async () => {
    const me = await request<AuthMe>("/auth/me");
    setCsrfToken(me.csrf_token);
    return me;
  },
  demoLogin: async (display_name = "Local Developer", email = "developer@codemind.local") => {
    const me = await request<AuthMe>("/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ display_name, email }),
    });
    setCsrfToken(me.csrf_token);
    return me;
  },
  githubStart: () => request<{ authorize_url: string; state: string }>("/auth/github/start"),
  logout: async () => {
    await request<{ status: string }>("/auth/logout", { method: "POST" });
    setCsrfToken(null);
  },

  listConnections: () => request<GitHubConnection[]>("/github/connections"),
  deleteConnection: (id: string, purge = false) =>
    request<{ status: string }>(`/github/connections/${id}?purge=${purge}`, { method: "DELETE" }),
  listGitHubRepos: () => request<GitHubRemoteRepo[]>("/github/repositories"),
  lookupGitHubIssue: (url: string) =>
    request<{ number: number; title: string; body: string; state: string; html_url: string }>(
      `/github/issue-lookup?url=${encodeURIComponent(url)}`
    ),

  connectDemoRepo: () => request<Repository>("/repositories/demo", { method: "POST" }),
  connectRepo: (repo: GitHubRemoteRepo, connectionId?: string) =>
    request<Repository>("/repositories", {
      method: "POST",
      body: JSON.stringify({ ...repo, connection_id: connectionId }),
    }),
  listRepos: () => request<Paginated<Repository>>("/repositories"),
  getRepo: (id: string) => request<Repository>(`/repositories/${id}`),
  deleteRepo: (id: string) => request<{ status: string }>(`/repositories/${id}`, { method: "DELETE" }),
  listRepoBranches: (id: string) => request<string[]>(`/repositories/${id}/branches`),
  getRepoArchitecture: (id: string) => request<RepositoryFlow>(`/repositories/${id}/architecture`),
  generateRepoArchitecture: (id: string) =>
    request<RepositoryFlow>(`/repositories/${id}/architecture/generate`, { method: "POST" }),
  indexRepo: (id: string) => request<RepositoryIndex>(`/repositories/${id}/index`, { method: "POST" }),
  getIndexStatus: (id: string) => request<RepositoryIndex | null>(`/repositories/${id}/index-status`),
  listRepoFiles: (id: string) => request<Paginated<IndexedFile>>(`/repositories/${id}/files`),
  previewFile: (id: string, path: string) =>
    request<FilePreview>(`/repositories/${id}/file-preview?path=${encodeURIComponent(path)}`),
  searchRepo: (id: string, q: string) =>
    request<Array<{ path: string; line: number; text: string }>>(
      `/repositories/${id}/search?q=${encodeURIComponent(q)}`
    ),
  saveIdeFile: (id: string, payload: { path: string; content: string }) =>
    request<IDEFileSaveResult>(`/repositories/${id}/ide/file`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  runIdeCommand: (id: string, payload: { mode: "test_suite" | "python_file"; file_path?: string }) =>
    request<IDERunResult>(`/repositories/${id}/ide/run`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  askIdeAssistant: (
    id: string,
    payload: {
      prompt: string;
      active_file_path?: string;
      active_file_content?: string;
      mode: "edit" | "explain" | "fix" | "tests";
    }
  ) =>
    request<IDEAssistantResult>(`/repositories/${id}/ide/assistant`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  createTask: (payload: {
    repository_id: string;
    title: string;
    prompt: string;
    base_branch?: string;
    issue_url?: string;
    auto_start?: boolean;
  }) => request<Task>("/tasks", { method: "POST", body: JSON.stringify(payload) }),
  listTasks: (params?: { status?: string; repository_id?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.repository_id) qs.set("repository_id", params.repository_id);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<Paginated<Task>>(`/tasks${suffix}`);
  },
  getTask: (id: string) => request<Task>(`/tasks/${id}`),
  deleteTask: (id: string) => request<{ status: string }>(`/tasks/${id}`, { method: "DELETE" }),
  startTask: (id: string) => request<Task>(`/tasks/${id}/start`, { method: "POST" }),
  cancelTask: (id: string) => request<Task>(`/tasks/${id}/cancel`, { method: "POST" }),
  getTaskEvents: (id: string, lastSeq = 0) =>
    request<TaskEvent[]>(`/tasks/${id}/events?stream=false&last_seq=${lastSeq}`),
  getTaskPlan: (id: string) => request<TaskPlan | null>(`/tasks/${id}/plan`),
  approvePlan: (id: string, decision: "approved" | "rejected" | "changes_requested", comment?: string) =>
    request<Task>(`/tasks/${id}/plan/approval`, {
      method: "POST",
      body: JSON.stringify({ decision, comment }),
    }),
  getTaskDiff: (id: string) => request<DiffData>(`/tasks/${id}/diff`),
  getTaskTests: (id: string) => request<TestRun[]>(`/tasks/${id}/tests`),
  getTaskSecurity: (id: string) => request<Finding[]>(`/tasks/${id}/security`),
  getTaskArtifacts: (id: string) => request<ArtifactItem[]>(`/tasks/${id}/artifacts`),
  getArtifactContent: (taskId: string, artifactId: string) =>
    request<{ id: string; kind: string; name: string; checksum: string; content: string }>(
      `/tasks/${taskId}/artifacts/${artifactId}`
    ),
  deleteArtifact: (taskId: string, artifactId: string) =>
    request<{ status: string }>(`/tasks/${taskId}/artifacts/${artifactId}`, { method: "DELETE" }),
  getTaskAgents: (id: string) => request<AgentRun[]>(`/tasks/${id}/agents`),
  getTaskTools: (id: string) => request<ToolExecution[]>(`/tasks/${id}/tools`),
  getTaskAudit: (id: string) => request<AuditEvent[]>(`/tasks/${id}/audit`),
  approveChanges: (
    id: string,
    decision: "approved" | "rejected" | "changes_requested",
    comment?: string,
    override_security_block = false
  ) =>
    request<Task>(`/tasks/${id}/changes/approval`, {
      method: "POST",
      body: JSON.stringify({ decision, comment, override_security_block }),
    }),
  createPullRequest: (
    id: string,
    payload: { title: string; body: string; draft: boolean; idempotency_key: string }
  ) =>
    request<PullRequestData>(`/tasks/${id}/pull-request`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPullRequest: (id: string) => request<PullRequestData | null>(`/tasks/${id}/pull-request`),

  getAISettings: () => request<AISettings>("/settings/ai"),
  updateAISettings: (payload: AISettings) =>
    request<AISettings>("/settings/ai", { method: "PUT", body: JSON.stringify(payload) }),
  testAISettings: (payload?: AISettings) =>
    request<AITestResult>("/settings/ai/test", {
      method: "POST",
      body: payload ? JSON.stringify(payload) : undefined,
    }),
  getExecutionSettings: () => request<ExecutionSettings>("/settings/execution"),
  updateExecutionSettings: (payload: ExecutionSettings) =>
    request<ExecutionSettings>("/settings/execution", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getWorkerStatus: () => request<WorkerStatus>("/admin/worker-status"),
  getAdminAudit: () => request<Paginated<AuditEvent>>("/admin/audit-events"),
};
