import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileText,
  GitBranch,
  GitPullRequest,
  Play,
  ShieldAlert,
  Terminal,
  Trash2,
  XCircle,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { API_BASE_URL, api, ApiError } from "@/lib/api";
import type { TaskEvent } from "@/lib/types";
import { ConfirmActionDialog } from "@/components/ConfirmActionDialog";
import { DiffViewer } from "@/components/DiffViewer";
import { ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { StageTimeline } from "@/components/StageTimeline";
import { StatusBadge } from "@/components/StatusBadge";
import { ToolTimeline } from "@/components/ToolTimeline";

type TabId = "overview" | "plan" | "changes" | "tests" | "security" | "logs" | "artifacts";

export const TaskWorkspacePage: React.FC = () => {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<TabId>("overview");
  const [liveEvents, setLiveEvents] = useState<TaskEvent[]>([]);
  const [actionError, setActionError] = useState<string | null>(null);
  const [approvalComment, setApprovalComment] = useState("");
  const [overrideSecurity, setOverrideSecurity] = useState(false);

  const [prTitle, setPrTitle] = useState("");
  const [prBody, setPrBody] = useState("");
  const [prDraft, setPrDraft] = useState(true);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [confirmCancelOpen, setConfirmCancelOpen] = useState(false);
  const [confirmDeleteTaskOpen, setConfirmDeleteTaskOpen] = useState(false);

  const taskQuery = useQuery({
    queryKey: ["task", id],
    queryFn: () => api.getTask(id),
    refetchInterval: 4000,
  });
  const eventsQuery = useQuery({
    queryKey: ["taskEvents", id],
    queryFn: () => api.getTaskEvents(id, 0),
    refetchInterval: 3000,
  });
  const planQuery = useQuery({
    queryKey: ["taskPlan", id],
    queryFn: () => api.getTaskPlan(id),
    refetchInterval: 4000,
  });
  const diffQuery = useQuery({
    queryKey: ["taskDiff", id],
    queryFn: () => api.getTaskDiff(id),
    refetchInterval: 5000,
  });
  const testsQuery = useQuery({
    queryKey: ["taskTests", id],
    queryFn: () => api.getTaskTests(id),
    refetchInterval: 5000,
  });
  const securityQuery = useQuery({
    queryKey: ["taskSecurity", id],
    queryFn: () => api.getTaskSecurity(id),
    refetchInterval: 5000,
  });
  const artifactsQuery = useQuery({
    queryKey: ["taskArtifacts", id],
    queryFn: () => api.getTaskArtifacts(id),
  });
  const artifactContentQuery = useQuery({
    queryKey: ["taskArtifactContent", id, selectedArtifactId],
    queryFn: () => api.getArtifactContent(id, selectedArtifactId!),
    enabled: Boolean(selectedArtifactId),
  });
  const agentsQuery = useQuery({
    queryKey: ["taskAgents", id],
    queryFn: () => api.getTaskAgents(id),
    refetchInterval: 5000,
  });
  const toolsQuery = useQuery({
    queryKey: ["taskTools", id],
    queryFn: () => api.getTaskTools(id),
    refetchInterval: 5000,
  });
  const prQuery = useQuery({
    queryKey: ["taskPR", id],
    queryFn: () => api.getPullRequest(id),
  });

  useEffect(() => {
    setLiveEvents([]);
  }, [id]);

  useEffect(() => {
    if (!eventsQuery.data) return;
    setLiveEvents((prev) => {
      const merged = new Map<number, TaskEvent>();
      for (const ev of prev) merged.set(ev.seq, ev);
      for (const ev of eventsQuery.data) merged.set(ev.seq, ev);
      return Array.from(merged.values()).sort((a, b) => a.seq - b.seq);
    });
  }, [eventsQuery.data]);

  // SSE event subscription with deterministic seq merge & query invalidation
  useEffect(() => {
    if (!id) return;
    const source = new EventSource(`${API_BASE_URL}/api/v1/tasks/${id}/events?stream=true&last_seq=0`, {
      withCredentials: true,
    });
    const onEvent = (ev: MessageEvent) => {
      try {
        const parsed = JSON.parse(ev.data) as TaskEvent;
        setLiveEvents((prev) => {
          const merged = new Map<number, TaskEvent>();
          for (const item of prev) merged.set(item.seq, item);
          merged.set(parsed.seq, parsed);
          return Array.from(merged.values()).sort((a, b) => a.seq - b.seq);
        });
        queryClient.invalidateQueries({ queryKey: ["task", id] });
        if (parsed.type.startsWith("tool.") || parsed.type.startsWith("agent.")) {
          queryClient.invalidateQueries({ queryKey: ["taskTools", id] });
          queryClient.invalidateQueries({ queryKey: ["taskAgents", id] });
        }
        if (parsed.type === "plan.ready") {
          queryClient.invalidateQueries({ queryKey: ["taskPlan", id] });
        } else if (parsed.type === "diff.updated") {
          queryClient.invalidateQueries({ queryKey: ["taskDiff", id] });
        } else if (parsed.type === "test.reported") {
          queryClient.invalidateQueries({ queryKey: ["taskTests", id] });
        } else if (parsed.type === "security.finding") {
          queryClient.invalidateQueries({ queryKey: ["taskSecurity", id] });
        } else if (parsed.type === "pr.created") {
          queryClient.invalidateQueries({ queryKey: ["taskPR", id] });
        }
      } catch {
        // ignore keepalive/non-JSON
      }
    };
    const eventNames = [
      "task.created",
      "task.stage_started",
      "agent.started",
      "agent.completed",
      "tool.completed",
      "tool.failed",
      "plan.ready",
      "approval.recorded",
      "approval.requested",
      "diff.updated",
      "test.reported",
      "security.finding",
      "pr.created",
      "task.failed",
      "task.cancelled",
    ];
    eventNames.forEach((name) => source.addEventListener(name, onEvent));
    source.addEventListener("stream.end", () => source.close());
    return () => source.close();
  }, [id, queryClient]);

  useEffect(() => {
    if (taskQuery.data && !prTitle) {
      setPrTitle(taskQuery.data.title);
      setPrBody(
        `### Summary\n${planQuery.data?.plan.summary || taskQuery.data.prompt}\n\n### Verification\n- Automated test & security review run via CodeMind.`
      );
    }
  }, [taskQuery.data, planQuery.data, prTitle]);

  const refreshAll = () => {
    queryClient.invalidateQueries({ queryKey: ["task", id] });
    queryClient.invalidateQueries({ queryKey: ["taskPlan", id] });
    queryClient.invalidateQueries({ queryKey: ["taskDiff", id] });
    queryClient.invalidateQueries({ queryKey: ["taskTests", id] });
    queryClient.invalidateQueries({ queryKey: ["taskSecurity", id] });
    queryClient.invalidateQueries({ queryKey: ["taskArtifacts", id] });
    queryClient.invalidateQueries({ queryKey: ["taskAgents", id] });
    queryClient.invalidateQueries({ queryKey: ["taskTools", id] });
    queryClient.invalidateQueries({ queryKey: ["taskPR", id] });
  };

  const planDecisionMutation = useMutation({
    mutationFn: (decision: "approved" | "rejected" | "changes_requested") =>
      api.approvePlan(id, decision, approvalComment || undefined),
    onSuccess: () => {
      setApprovalComment("");
      setActionError(null);
      refreshAll();
    },
    onError: (err) => setActionError(err instanceof ApiError ? err.message : "Plan action failed."),
  });

  const changeDecisionMutation = useMutation({
    mutationFn: (decision: "approved" | "rejected" | "changes_requested") =>
      api.approveChanges(id, decision, approvalComment || undefined, overrideSecurity),
    onSuccess: () => {
      setApprovalComment("");
      setActionError(null);
      refreshAll();
    },
    onError: (err) =>
      setActionError(err instanceof ApiError ? err.message : "Change approval failed."),
  });

  const createPrMutation = useMutation({
    mutationFn: () =>
      api.createPullRequest(id, {
        title: prTitle,
        body: prBody,
        draft: prDraft,
        idempotency_key: `codemind-pr-${id}`,
      }),
    onSuccess: () => {
      setActionError(null);
      refreshAll();
    },
    onError: (err) => setActionError(err instanceof ApiError ? err.message : "PR creation failed."),
  });

  const startMutation = useMutation({
    mutationFn: () => api.startTask(id),
    onSuccess: refreshAll,
    onError: (err) => setActionError(err instanceof ApiError ? err.message : "Failed to start/resume task."),
  });

  const cancelMutation = useMutation({
    mutationFn: () => api.cancelTask(id),
    onSuccess: refreshAll,
    onError: (err) => setActionError(err instanceof ApiError ? err.message : "Failed to cancel task."),
  });

  const deleteTaskMutation = useMutation({
    mutationFn: () => api.deleteTask(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["tasks"] });
      navigate("/tasks");
    },
    onError: (err) => setActionError(err instanceof ApiError ? err.message : "Failed to delete task."),
  });

  const deleteArtifactMutation = useMutation({
    mutationFn: (artifactId: string) => api.deleteArtifact(id, artifactId),
    onSuccess: (_res, deletedId) => {
      if (selectedArtifactId === deletedId) setSelectedArtifactId(null);
      queryClient.invalidateQueries({ queryKey: ["taskArtifacts", id] });
    },
  });

  if (taskQuery.isLoading) return <LoadingState label="Loading task workspace..." />;
  if (taskQuery.isError || !taskQuery.data) return <ErrorState message="Task not found." />;

  const task = taskQuery.data;
  const plan = planQuery.data?.plan;
  const diff = diffQuery.data;
  const testRuns = testsQuery.data ?? [];
  const findings = securityQuery.data ?? [];
  const hasBlockingSecurity = findings.some(
    (f) => f.category === "security" && ["critical", "high"].includes(f.severity) && f.status === "open"
  );
  const canCancel = !["completed", "failed", "cancelled", "rejected"].includes(task.status);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-lg font-semibold text-white">{task.title}</h1>
            <StatusBadge status={task.status} />
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-400">
            <span>{task.repository_name}</span>
            <span className="inline-flex items-center gap-1">
              <GitBranch className="h-3.5 w-3.5" /> base: <code>{task.base_branch}</code>
            </span>
            {task.working_branch ? (
              <span>
                branch: <code className="text-indigo-300">{task.working_branch}</code>
              </span>
            ) : null}
            {task.base_sha ? (
              <span>
                commit: <code className="text-slate-300">{task.base_sha.slice(0, 8)}</code>
              </span>
            ) : null}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {["queued", "failed"].includes(task.status) ? (
            <button
              type="button"
              onClick={() => startMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
            >
              <Play className="h-3.5 w-3.5" /> {task.status === "failed" ? "Resume Task" : "Start Task"}
            </button>
          ) : null}
          {canCancel ? (
            <button
              type="button"
              onClick={() => setConfirmCancelOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-800 bg-rose-950/40 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-900/50"
            >
              <XCircle className="h-3.5 w-3.5" /> Cancel Task
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => setConfirmDeleteTaskOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-800 bg-rose-950/40 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-900/50"
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
        </div>
      </div>

      <ConfirmActionDialog
        open={confirmCancelOpen}
        title="Cancel this task?"
        description="Running agent steps will halt at the next checkpoint and the task will move to cancelled status."
        confirmLabel="Confirm Cancel"
        onCancel={() => setConfirmCancelOpen(false)}
        onConfirm={() => {
          setConfirmCancelOpen(false);
          cancelMutation.mutate();
        }}
      />

      <ConfirmActionDialog
        open={confirmDeleteTaskOpen}
        title="Delete this task?"
        description="Permanently deletes this task, its isolated workspace branch, artifacts, and timeline history."
        confirmLabel="Delete Task"
        onCancel={() => setConfirmDeleteTaskOpen(false)}
        onConfirm={() => {
          setConfirmDeleteTaskOpen(false);
          deleteTaskMutation.mutate();
        }}
      />

      {task.error_message ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-800 bg-rose-950/40 p-4 text-xs text-rose-200">
          <div>
            <strong>Task error:</strong> {task.error_message}
          </div>
          {task.error_message.toLowerCase().includes("ollama") || task.error_message.toLowerCase().includes("model") ? (
            <Link
              to="/settings"
              className="rounded-lg border border-rose-700 bg-rose-900/40 px-3 py-1.5 text-xs font-medium text-rose-100 hover:bg-rose-900/70"
            >
              Configure Model in Settings
            </Link>
          ) : null}
        </div>
      ) : null}
      {actionError ? (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/40 p-3 text-xs text-rose-200">
          {actionError}
        </div>
      ) : null}

      {/* Approval / PR Action Banners */}
      {task.status === "awaiting_plan_approval" && plan ? (
        <div className="rounded-2xl border border-amber-700/70 bg-amber-950/30 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-amber-200">Plan Approval Required</h2>
            <span className="text-xs text-amber-300">No workspace edits occur until approved</span>
          </div>
          <p className="text-xs text-slate-200">{plan.summary}</p>
          <div className="flex flex-wrap gap-2">
            <input
              value={approvalComment}
              onChange={(e) => setApprovalComment(e.target.value)}
              placeholder="Optional approval or revision comment..."
              className="min-w-[240px] flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <button
              type="button"
              onClick={() => planDecisionMutation.mutate("approved")}
              disabled={planDecisionMutation.isPending}
              className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Approve Plan & Implement
            </button>
            <button
              type="button"
              onClick={() => planDecisionMutation.mutate("changes_requested")}
              className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            >
              Request Revisions
            </button>
            <button
              type="button"
              onClick={() => planDecisionMutation.mutate("rejected")}
              className="rounded-lg border border-rose-800 bg-rose-950/60 px-3 py-1.5 text-xs text-rose-200 hover:bg-rose-900/60"
            >
              Reject
            </button>
          </div>
        </div>
      ) : null}

      {task.status === "awaiting_change_approval" ? (
        <div className="rounded-2xl border border-amber-700/70 bg-amber-950/30 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-amber-200">Final Change Approval Required</h2>
          <p className="text-xs text-slate-300">
            Inspect the Git diff, test outputs, and security findings before approving PR preparation.
          </p>
          {hasBlockingSecurity ? (
            <label className="flex items-center gap-2 text-xs text-rose-300">
              <input
                type="checkbox"
                checked={overrideSecurity}
                onChange={(e) => setOverrideSecurity(e.target.checked)}
              />
              Explicitly override critical/high security findings block (audited)
            </label>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <input
              value={approvalComment}
              onChange={(e) => setApprovalComment(e.target.value)}
              placeholder="Review comment..."
              className="min-w-[240px] flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <button
              type="button"
              onClick={() => changeDecisionMutation.mutate("approved")}
              disabled={changeDecisionMutation.isPending}
              className="rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Approve Changes
            </button>
            <button
              type="button"
              onClick={() => changeDecisionMutation.mutate("rejected")}
              className="rounded-lg border border-rose-800 bg-rose-950/60 px-3 py-1.5 text-xs text-rose-200"
            >
              Reject Changes
            </button>
          </div>
        </div>
      ) : null}

      {task.status === "ready_for_pr" && !prQuery.data ? (
        <div className="rounded-2xl border border-emerald-700/70 bg-emerald-950/20 p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-emerald-200">
            <GitPullRequest className="h-4 w-4" /> PR Preview & Confirmation
          </div>
          <div className="grid gap-3">
            <input
              value={prTitle}
              onChange={(e) => setPrTitle(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              placeholder="Pull request title"
            />
            <textarea
              rows={4}
              value={prBody}
              onChange={(e) => setPrBody(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={prDraft}
                  onChange={(e) => setPrDraft(e.target.checked)}
                />
                Create as Draft PR (recommended)
              </label>
              <button
                type="button"
                onClick={() => createPrMutation.mutate()}
                disabled={createPrMutation.isPending}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                {createPrMutation.isPending ? "Creating PR..." : "Create Pull Request"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {prQuery.data ? (
        <div className="flex items-center justify-between rounded-2xl border border-emerald-800/70 bg-emerald-950/30 p-4 text-xs">
          <div>
            <p className="font-semibold text-emerald-200">
              Pull Request #{prQuery.data.number}: {prQuery.data.title}
            </p>
            <p className="text-emerald-300/80">
              {prQuery.data.head_branch} → {prQuery.data.base_branch} ({prQuery.data.status})
            </p>
          </div>
          <a
            href={prQuery.data.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 rounded-lg border border-emerald-700 px-3 py-1.5 font-medium text-emerald-200 hover:bg-emerald-900/40"
          >
            View PR <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      ) : null}

      {/* Three-column Desktop Workspace */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left: Stage Timeline */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-3">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
            Workflow Stages
          </h2>
          <StageTimeline
            currentStage={task.current_stage}
            status={task.status}
            debugAttempts={task.debug_attempts}
            events={liveEvents}
          />
        </div>

        {/* Center: Tabs & Live Activity */}
        <div className="space-y-4 lg:col-span-6">
          <div className="flex flex-wrap gap-1 border-b border-slate-800">
            {(["overview", "plan", "changes", "tests", "security", "logs", "artifacts"] as TabId[]).map(
              (t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTab(t)}
                  className={`border-b-2 px-3 py-2 text-xs font-medium capitalize ${
                    tab === t
                      ? "border-indigo-500 text-indigo-300"
                      : "border-transparent text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {t}
                </button>
              )
            )}
          </div>

          {tab === "overview" && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Request Prompt
                </h3>
                <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-slate-200">
                  {task.prompt}
                </p>
              </div>
              <ToolTimeline
                events={liveEvents}
                tools={toolsQuery.data}
                agents={agentsQuery.data}
                isRunning={
                  !["completed", "failed", "cancelled", "rejected", "awaiting_plan_approval", "awaiting_change_approval", "ready_for_pr"].includes(
                    task.status
                  )
                }
              />
            </div>
          )}

          {tab === "plan" && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4 text-xs">
              {!plan ? (
                <p className="text-slate-400">Plan has not been generated yet.</p>
              ) : (
                <>
                  <div>
                    <h3 className="font-semibold text-white">Summary</h3>
                    <p className="mt-1 text-slate-300">{plan.summary}</p>
                  </div>
                  <div>
                    <h3 className="font-semibold text-white">Impacted Files</h3>
                    <ul className="mt-2 space-y-1.5">
                      {plan.impacted_files.map((f, i) => (
                        <li key={i} className="rounded-lg bg-slate-950 p-2">
                          <code className="text-indigo-300">{f.path}</code> — {f.expected_change}
                          <p className="text-[11px] text-slate-400">{f.reason}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h3 className="font-semibold text-white">Implementation Steps</h3>
                    <ol className="mt-1 list-decimal space-y-1 pl-4 text-slate-300">
                      {plan.steps.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ol>
                  </div>
                  <div>
                    <h3 className="font-semibold text-white">Acceptance Criteria</h3>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-300">
                      {plan.acceptance_criteria.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                </>
              )}
            </div>
          )}

          {tab === "changes" && (
            <div className="space-y-3">
              {diff?.diff_text ? (
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => {
                      const blob = new Blob([diff.diff_text], { type: "text/plain;charset=utf-8" });
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement("a");
                      a.href = url;
                      a.download = `codemind-${task.id.slice(0, 8)}.diff`;
                      a.click();
                      URL.revokeObjectURL(url);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                  >
                    <Download className="h-3.5 w-3.5" /> Download .diff
                  </button>
                </div>
              ) : null}
              <DiffViewer
                diffText={diff?.diff_text || ""}
                changedFiles={diff?.changed_files || []}
              />
            </div>
          )}

          {tab === "tests" && (
            <div className="space-y-3">
              {testRuns.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-xs text-slate-400">
                  No test runs recorded yet.
                </div>
              ) : (
                testRuns.map((run) => (
                  <div
                    key={run.id}
                    className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-slate-200">
                        {run.commands.join(", ") || "no test command"}
                      </span>
                      <StatusBadge status={run.status} />
                    </div>
                    <p className="text-slate-400">
                      Passed: {run.counts.passed ?? 0} • Failed: {run.counts.failed ?? 0} • Duration:{" "}
                      {run.duration_ms}ms
                    </p>
                    {run.failure_summaries.length > 0 ? (
                      <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3 font-mono text-[11px] text-rose-300">
                        {run.failure_summaries.join("\n")}
                      </pre>
                    ) : null}
                  </div>
                ))
              )}
            </div>
          )}

          {tab === "security" && (
            <div className="space-y-3">
              {findings.length === 0 ? (
                <div className="flex items-center gap-2 rounded-xl border border-emerald-800/60 bg-emerald-950/20 p-5 text-xs text-emerald-200">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  No security or review findings recorded.
                </div>
              ) : (
                findings.map((f) => (
                  <div
                    key={f.id}
                    className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-white">
                        {f.rule_id} ({f.category})
                      </span>
                      <StatusBadge status={f.severity} />
                    </div>
                    <p className="font-mono text-[11px] text-indigo-300">
                      {f.file_path}:{f.line_start}
                    </p>
                    <p className="text-slate-300">{f.description}</p>
                    {f.remediation ? (
                      <p className="text-[11px] text-slate-400">Remediation: {f.remediation}</p>
                    ) : null}
                  </div>
                ))
              )}
            </div>
          )}

          {tab === "logs" && (
            <div className="space-y-3">
              <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="flex items-center gap-1.5 font-semibold text-white">
                    <Terminal className="h-4 w-4 text-indigo-400" /> Chronological Execution Trace
                  </h3>
                  <span className="text-[11px] text-slate-400">
                    {(agentsQuery.data ?? []).length} agent runs • {(toolsQuery.data ?? []).length} tool calls
                  </span>
                </div>
                <div className="space-y-2">
                  {[
                    ...(agentsQuery.data ?? []).map((a) => ({
                      kind: "agent" as const,
                      ts: new Date(a.started_at).getTime(),
                      key: `a-${a.id}`,
                      agent: a,
                    })),
                    ...(toolsQuery.data ?? []).map((t) => ({
                      kind: "tool" as const,
                      ts: new Date(t.created_at).getTime(),
                      key: `t-${t.id}`,
                      tool: t,
                    })),
                  ]
                    .sort((x, y) => x.ts - y.ts)
                    .map((entry) =>
                      entry.kind === "agent" ? (
                        <div key={entry.key} className="rounded-xl border border-indigo-900/50 bg-slate-950 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-slate-300">
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-indigo-300">
                                Agent
                              </span>
                              <span className="font-semibold text-white">{entry.agent.agent_name}</span>
                              <StatusBadge status={entry.agent.status} />
                            </div>
                            <span className="font-mono text-[11px] text-slate-400">
                              {entry.agent.model_provider}/{entry.agent.model_name || "none"} •{" "}
                              {new Date(entry.agent.started_at).toLocaleTimeString()}
                            </span>
                          </div>
                          <p className="mt-1.5 text-[11px] text-slate-400">{entry.agent.rationale}</p>
                        </div>
                      ) : (
                        <div key={entry.key} className="rounded-xl border border-cyan-900/50 bg-slate-950 p-3 space-y-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-cyan-300">
                                Tool
                              </span>
                              <span className="font-mono text-[11px] font-semibold text-cyan-200">
                                {entry.tool.tool_name}
                              </span>
                              <StatusBadge status={entry.tool.status} />
                            </div>
                            <span className="font-mono text-[11px] text-slate-400">
                              exit {entry.tool.exit_code ?? 0} • {entry.tool.duration_ms}ms •{" "}
                              {new Date(entry.tool.created_at).toLocaleTimeString()}
                            </span>
                          </div>
                          {entry.tool.input_summary ? (
                            <p className="font-mono text-[11px] text-slate-400">
                              IN: <span className="text-slate-300">{entry.tool.input_summary}</span>
                            </p>
                          ) : null}
                          <p className="font-mono text-[11px] text-emerald-300">
                            OUT: {entry.tool.output_summary}
                          </p>
                        </div>
                      )
                    )}
                </div>
              </div>
            </div>
          )}

          {tab === "artifacts" && (
            <div className="grid gap-3 md:grid-cols-2">
              <div className="space-y-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-xs">
                {(artifactsQuery.data ?? []).map((a) => (
                  <div
                    key={a.id}
                    className={`flex items-center justify-between gap-2 rounded-lg p-2.5 ${
                      selectedArtifactId === a.id
                        ? "bg-indigo-600/20 text-indigo-200"
                        : "bg-slate-950 text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedArtifactId(a.id)}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                    >
                      <FileText className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{a.name}</span>
                    </button>
                    <span className="text-[10px] text-slate-500">{a.size_bytes} B</span>
                    <button
                      type="button"
                      aria-label={`Delete artifact ${a.name}`}
                      onClick={() => deleteArtifactMutation.mutate(a.id)}
                      className="rounded p-1 text-slate-400 hover:bg-rose-950/60 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs">
                {artifactContentQuery.data ? (
                  <pre className="max-h-96 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-200">
                    {artifactContentQuery.data.content}
                  </pre>
                ) : (
                  <p className="text-slate-400">Select an artifact to inspect sanitized output.</p>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Right: Context Summary */}
        <div className="space-y-4 lg:col-span-3">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-xs space-y-3">
            <h2 className="font-semibold uppercase tracking-wider text-slate-400">Evidence Summary</h2>
            <div>
              <span className="text-slate-400">Files changed:</span>{" "}
              <strong className="text-white">{diff?.changed_files.length ?? 0}</strong>
            </div>
            <div>
              <span className="text-slate-400">Latest test run:</span>{" "}
              {testRuns[0] ? <StatusBadge status={testRuns[0].status} /> : <span className="text-slate-500">none</span>}
            </div>
            <div>
              <span className="text-slate-400">Debug attempts:</span>{" "}
              <strong className="text-white">
                {task.debug_attempts} / {task.max_debug_retries}
              </strong>
            </div>
            <div>
              <span className="text-slate-400">Security status:</span>{" "}
              {hasBlockingSecurity ? (
                <span className="inline-flex items-center gap-1 text-rose-300">
                  <ShieldAlert className="h-3.5 w-3.5" /> Blocked
                </span>
              ) : findings.length > 0 ? (
                <span className="inline-flex items-center gap-1 text-amber-300">
                  <AlertTriangle className="h-3.5 w-3.5" /> {findings.length} finding(s)
                </span>
              ) : (
                <span className="text-emerald-300">Clean</span>
              )}
            </div>
            <div className="border-t border-slate-800 pt-3 space-y-1.5">
              <div className="font-semibold uppercase tracking-wider text-slate-400">Model & Usage</div>
              <div>
                <span className="text-slate-400">Agent runs:</span>{" "}
                <strong className="text-white">{agentsQuery.data?.length ?? 0}</strong>
              </div>
              <div>
                <span className="text-slate-400">Prompt / Completion tokens:</span>{" "}
                <strong className="text-white">
                  {(agentsQuery.data ?? []).reduce((s, a) => s + Number(a.usage?.prompt_tokens ?? 0), 0)} /{" "}
                  {(agentsQuery.data ?? []).reduce((s, a) => s + Number(a.usage?.completion_tokens ?? 0), 0)}
                </strong>
              </div>
              <div>
                <span className="text-slate-400">LLM latency total:</span>{" "}
                <strong className="text-white">
                  {(agentsQuery.data ?? []).reduce((s, a) => s + Number(a.usage?.latency_ms ?? 0), 0)} ms
                </strong>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
