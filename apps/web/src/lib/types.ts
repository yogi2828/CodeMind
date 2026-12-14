export interface User {
  id: string;
  email: string;
  display_name: string;
  role: string;
  status: string;
  created_at: string;
}

export interface AuthMe {
  authenticated: boolean;
  user: User | null;
  csrf_token: string | null;
  demo_mode_enabled: boolean;
  github_oauth_configured: boolean;
}

export interface GitHubConnection {
  id: string;
  provider_user_id: string;
  github_login: string;
  installation_id: string | null;
  permissions: Record<string, unknown>;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface GitHubRemoteRepo {
  provider_repo_id: string;
  owner: string;
  name: string;
  full_name: string;
  description: string;
  primary_language: string | null;
  default_branch: string;
  visibility: string;
  clone_url: string;
  permissions: Record<string, boolean>;
}

export interface Repository {
  id: string;
  connection_id: string | null;
  provider_repo_id: string;
  owner: string;
  name: string;
  full_name: string;
  description: string;
  primary_language: string | null;
  default_branch: string;
  visibility: string;
  is_demo: boolean;
  last_indexed_sha: string | null;
  index_status: string;
  created_at: string;
}

export interface RepositoryIndexSummary {
  languages: Record<string, number>;
  manifests: string[];
  test_commands: string[];
  entry_points: string[];
  key_directories: string[];
  readme_excerpt: string;
  excluded_count: number;
}

export interface RepositoryIndex {
  id: string;
  repository_id: string;
  commit_sha: string;
  status: string;
  file_count: number;
  summary: RepositoryIndexSummary;
  indexed_at: string;
}

export interface IndexedFile {
  id: string;
  path: string;
  language: string;
  size_bytes: number;
  content_hash: string;
  symbols: Array<{ kind: string; name: string; line: number }>;
  excluded_reason: string | null;
}

export interface FilePreview {
  path: string;
  language: string;
  content_hash: string;
  size_bytes: number;
  content: string;
}

export interface IDEFileSaveResult {
  path: string;
  size_bytes: number;
  content_hash: string;
  status: string;
}

export interface IDERunResult {
  status: string;
  command: string[];
  exit_code: number | null;
  stdout: string;
  stderr: string;
  duration_ms: number;
  provider_name: string;
  unsafe: boolean;
}

export interface IDEAssistantResult {
  summary: string;
  explanation: string;
  target_file: string;
  proposed_content: string | null;
  automate_task_prompt: string;
  provider_name: string;
  model_name: string;
  latency_ms: number;
}

export interface RepoFlowNode {
  id: string;
  label: string;
  path: string;
  layer: string;
  language: string;
  symbol_count: number;
  symbols: string[];
  title?: string;
  description?: string;
  files?: string[];
  stage?: number;
  shape?: "triangle" | "diamond" | "rect" | "cylinder" | "hexagon";
}

export interface RepoFlowEdge {
  source: string;
  target: string;
  kind: string;
  label?: string;
}

export interface RepoFlowStage {
  index: number;
  key: string;
  title: string;
  subtitle?: string;
}

export interface RepositoryFlow {
  repository_id: string;
  full_name: string;
  commit_sha: string;
  title?: string;
  summary?: string;
  generation_mode?: "ai_synthesized" | "static_ast";
  ai_provider?: string | null;
  ai_model?: string | null;
  node_count: number;
  edge_count: number;
  layers: Record<string, string>;
  stages?: RepoFlowStage[];
  nodes: RepoFlowNode[];
  edges: RepoFlowEdge[];
  mermaid_diagram: string;
}

export interface Task {
  id: string;
  repository_id: string;
  repository_name: string | null;
  title: string;
  prompt: string;
  issue_url: string | null;
  base_branch: string;
  base_sha: string | null;
  working_branch: string | null;
  status: string;
  current_stage: string;
  debug_attempts: number;
  max_debug_retries: number;
  cancellation_requested: boolean;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskEvent {
  seq: number;
  event_id: string;
  task_id: string;
  type: string;
  actor: { type: string; id: string };
  stage: string;
  summary: string;
  data_ref: string | null;
  correlation_id: string;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface ImplementationPlan {
  summary: string;
  assumptions: string[];
  impacted_files: Array<{ path: string; reason: string; expected_change: string }>;
  steps: string[];
  acceptance_criteria: string[];
  test_strategy: string[];
  risks: string[];
  estimated_complexity: "low" | "medium" | "high";
  requires_human_input: string[];
}

export interface TaskPlan {
  id: string;
  task_id: string;
  version: number;
  plan: ImplementationPlan;
  approval_status: string;
  comment: string | null;
  created_at: string;
  approved_at: string | null;
}

export interface DiffData {
  task_id: string;
  branch: string | null;
  base_sha: string | null;
  changed_files: string[];
  diff_stat: Record<string, number>;
  diff_text: string;
}

export interface TestRun {
  id: string;
  status: "passed" | "failed" | "not_run" | "error";
  commands: string[];
  counts: { passed?: number; failed?: number; skipped?: number };
  failure_summaries: string[];
  environment: Record<string, unknown>;
  duration_ms: number;
  stdout_ref: string | null;
  stderr_ref: string | null;
  created_at: string;
}

export interface Finding {
  id: string;
  category: string;
  rule_id: string;
  severity: string;
  file_path: string;
  line_start: number;
  line_end: number;
  description: string;
  remediation: string;
  status: string;
  created_at: string;
}

export interface ArtifactItem {
  id: string;
  kind: string;
  name: string;
  checksum: string;
  size_bytes: number;
  created_at: string;
}

export interface PullRequestData {
  id: string;
  task_id: string;
  provider_pr_id: string;
  url: string;
  number: number;
  title: string;
  body: string;
  base_branch: string;
  head_branch: string;
  draft: boolean;
  status: string;
  created_at: string;
}

export interface AgentRun {
  id: string;
  agent_name: string;
  prompt_version: string;
  model_provider: string;
  model_name: string;
  status: string;
  rationale: string;
  usage: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
}

export interface ToolExecution {
  id: string;
  tool_name: string;
  input_summary: string;
  output_summary: string;
  exit_code: number | null;
  status: string;
  duration_ms: number;
  created_at: string;
}

export interface AuditEvent {
  id: string;
  task_id: string | null;
  user_id: string | null;
  actor_type: string;
  actor_id: string;
  action: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AISettings {
  provider: "ollama" | "gemini" | "openai_compatible";
  ollama_base_url: string;
  openai_compat_base_url: string;
  model_name: string;
  context_window: number;
  request_timeout_seconds: number;
  api_key?: string;
  has_api_key?: boolean;
}

export interface AITestResult {
  ok: boolean;
  provider: string;
  model_name: string;
  latency_ms: number;
  available_models: string[];
  message: string;
}

export interface ExecutionSettings {
  sandbox_provider: "podman" | "docker" | "local_unsafe";
  cpu_limit: number;
  memory_limit: string;
  timeout_seconds: number;
  max_debug_retries: number;
  network_enabled: boolean;
  artifact_retention_days: number;
}

export interface WorkerStatus {
  worker_mode: string;
  queue_depth: number;
  active_tasks: number;
  failed_tasks: number;
  sandbox_provider: string;
  sandbox_unsafe: boolean;
  container_runtime_available: boolean;
  ollama_reachable: boolean;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
