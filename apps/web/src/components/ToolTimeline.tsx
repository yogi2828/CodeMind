import React, { useMemo, useState } from "react";
import {
  AlertOctagon,
  ArrowDownUp,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  FlaskConical,
  GitPullRequest,
  Layers,
  ShieldAlert,
  Sparkles,
  Terminal,
  Wrench,
} from "lucide-react";
import type { AgentRun, TaskEvent, ToolExecution } from "@/lib/types";

interface ToolTimelineProps {
  events: TaskEvent[];
  tools?: ToolExecution[];
  agents?: AgentRun[];
  isRunning?: boolean;
}

type TimelineFilter = "all" | "tools" | "agents" | "milestones";

const ACTOR_LABELS: Record<string, string> = {
  orchestrator: "Orchestrator",
  repository_analyst: "Repository Analyst",
  planner: "Planner Agent",
  researcher: "Research Agent",
  coder: "Coding Agent",
  tester: "Testing Agent",
  debugger: "Debugging Agent",
  security: "Security Agent",
  reviewer: "Code Review Agent",
  pr_agent: "PR Agent",
  repo_index_and_search: "Repo Index & Search",
  llm_planner: "LLM Planner",
  workspace_branch: "Workspace Git Branch",
  workspace_apply_patch: "Patch Applier",
  sandbox_test_runner: "Sandbox Test Runner",
  bandit_security_scan: "Security Scanner",
};

const STAGE_LABELS: Record<string, string> = {
  queued: "Queued",
  repository_analysis: "Analysis",
  planning: "Planning",
  awaiting_plan_approval: "Plan Gate",
  implementation: "Implement",
  testing: "Testing",
  debugging: "Repair",
  security_review: "Security",
  code_review: "Review",
  awaiting_change_approval: "Diff Gate",
  ready_for_pr: "PR Ready",
  pr_created: "PR Created",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
  rejected: "Rejected",
};

function formatActor(ev: TaskEvent): string {
  if (ev.actor.type === "user") return "Developer";
  if (ACTOR_LABELS[ev.actor.id]) return ACTOR_LABELS[ev.actor.id];
  return ev.actor.id.replaceAll("_", " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

function classifyEvent(ev: TaskEvent): "tools" | "agents" | "milestones" {
  if (ev.type.startsWith("tool.") || ev.actor.type === "tool") return "tools";
  if (ev.type.startsWith("agent.")) return "agents";
  return "milestones";
}

function formatEventTitle(ev: TaskEvent): string {
  switch (ev.type) {
    case "task.created":
      return "Task Created";
    case "task.stage_started":
      return `Entered ${STAGE_LABELS[ev.stage] || ev.stage}`;
    case "agent.started":
      return `${formatActor(ev)} Started`;
    case "agent.completed":
      return `${formatActor(ev)} Completed`;
    case "tool.completed":
      return `${formatActor(ev)} Executed`;
    case "tool.failed":
      return `${formatActor(ev)} Failed`;
    case "plan.ready":
      return "Implementation Plan Ready";
    case "approval.recorded":
      return "Human Approval Decision Recorded";
    case "diff.updated":
      return "Workspace Git Diff Updated";
    case "test.reported":
      return "Test Run Reported";
    case "security.finding":
      return "Security Scan Findings";
    case "pr.created":
      return "Pull Request Created";
    case "task.failed":
      return "Task Execution Failed";
    case "task.cancelled":
      return "Task Cancelled";
    default:
      return ev.type;
  }
}

export const ToolTimeline: React.FC<ToolTimelineProps> = ({
  events,
  tools = [],
  agents = [],
  isRunning = false,
}) => {
  const [filter, setFilter] = useState<TimelineFilter>("all");
  const [newestFirst, setNewestFirst] = useState(false);
  const [expandedSeqs, setExpandedSeqs] = useState<Record<number, boolean>>({});

  const toolById = useMemo(() => {
    const map = new Map<string, ToolExecution>();
    for (const t of tools) map.set(t.id, t);
    return map;
  }, [tools]);

  const sortedEvents = useMemo(() => {
    const dedup = new Map<number, TaskEvent>();
    for (const ev of events) dedup.set(ev.seq, ev);
    const ordered = Array.from(dedup.values()).sort((a, b) => a.seq - b.seq);
    return newestFirst ? [...ordered].reverse() : ordered;
  }, [events, newestFirst]);

  const counts = useMemo(() => {
    let toolCount = 0;
    let agentCount = 0;
    let milestoneCount = 0;
    for (const ev of sortedEvents) {
      const cat = classifyEvent(ev);
      if (cat === "tools") toolCount += 1;
      else if (cat === "agents") agentCount += 1;
      else milestoneCount += 1;
    }
    return { total: sortedEvents.length, tools: toolCount, agents: agentCount, milestones: milestoneCount };
  }, [sortedEvents]);

  const visibleEvents = useMemo(() => {
    if (filter === "all") return sortedEvents;
    return sortedEvents.filter((ev) => classifyEvent(ev) === filter);
  }, [sortedEvents, filter]);

  const toggleExpand = (seq: number) => {
    setExpandedSeqs((prev) => ({ ...prev, [seq]: !prev[seq] }));
  };

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
      {/* Header + Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Agent & Tool Execution Timeline
          </h3>
          {isRunning ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-medium text-indigo-300">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-indigo-400" /> Live
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { key: "all", label: `All (${counts.total})` },
              { key: "tools", label: `Tools (${counts.tools})` },
              { key: "agents", label: `Agents (${counts.agents})` },
              { key: "milestones", label: `Gates (${counts.milestones})` },
            ] as const
          ).map((f) => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilter(f.key)}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                filter === f.key
                  ? "bg-indigo-600 text-white"
                  : "border border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              {f.label}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setNewestFirst((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
            title="Toggle chronological order"
          >
            <ArrowDownUp className="h-3 w-3" />
            {newestFirst ? "Newest" : "Chronological"}
          </button>
        </div>
      </div>

      {/* Empty State */}
      {visibleEvents.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/60 p-5 text-center text-xs text-slate-400">
          {events.length === 0
            ? "Waiting for workflow events to begin..."
            : `No ${filter} events recorded yet.`}
        </div>
      ) : (
        <div className="max-h-[28rem] overflow-y-auto pr-1">
          <ol className="relative ml-3 space-y-3 border-l border-slate-800 pl-6">
            {visibleEvents.map((ev) => {
            const category = classifyEvent(ev);
            const payload = (ev.payload || {}) as Record<string, unknown>;
            const linkedTool =
              typeof payload.tool_execution_id === "string"
                ? toolById.get(payload.tool_execution_id)
                : undefined;

            const durationMs =
              typeof payload.duration_ms === "number"
                ? payload.duration_ms
                : linkedTool?.duration_ms;
            const exitCode =
              typeof payload.exit_code === "number"
                ? payload.exit_code
                : linkedTool?.exit_code;
            const inputSummary =
              typeof payload.input_summary === "string"
                ? payload.input_summary
                : linkedTool?.input_summary;
            const outputSummary =
              typeof payload.output_summary === "string"
                ? payload.output_summary
                : linkedTool?.output_summary;
            const usage = (payload.usage || {}) as Record<string, unknown>;
            const isFailed =
              ev.type === "tool.failed" || ev.type === "task.failed" || ev.type === "task.cancelled";

            const isTool = category === "tools";
            const isExpanded = Boolean(expandedSeqs[ev.seq]);
            const hasDetails = Boolean(inputSummary || outputSummary || Object.keys(usage).length > 0);

            const IconComponent = isFailed
              ? AlertOctagon
              : ev.actor.id === "sandbox_test_runner" || ev.type === "test.reported"
                ? FlaskConical
                : ev.actor.id === "bandit_security_scan" || ev.type === "security.finding"
                  ? ShieldAlert
                  : ev.type === "pr.created"
                    ? GitPullRequest
                    : isTool
                      ? Wrench
                      : category === "agents"
                        ? Bot
                        : ev.type === "plan.ready" || ev.type === "approval.recorded"
                          ? CheckCircle2
                          : ev.type === "task.stage_started"
                            ? Layers
                            : Sparkles;

            const nodeRingClass = isFailed
              ? "border-rose-500/70 bg-rose-950 text-rose-300"
              : isTool
                ? "border-cyan-500/60 bg-cyan-950 text-cyan-300"
                : category === "agents"
                  ? "border-indigo-500/60 bg-indigo-950 text-indigo-300"
                  : "border-emerald-500/60 bg-emerald-950 text-emerald-300";

            return (
              <li key={ev.event_id || ev.seq} className="relative">
                {/* Timeline Spine Node */}
                <span
                  className={`absolute -left-[34px] top-2.5 flex h-5 w-5 items-center justify-center rounded-full border ${nodeRingClass}`}
                >
                  <IconComponent className="h-2.5 w-2.5" />
                </span>

                <div
                  className={`rounded-xl border p-3 text-xs transition ${
                    isFailed
                      ? "border-rose-800/70 bg-rose-950/20"
                      : isTool
                        ? "border-cyan-900/50 bg-slate-950/90"
                        : "border-slate-800/90 bg-slate-950/65"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-[10px] text-slate-500">#{ev.seq}</span>
                      <span
                        className={`font-semibold ${
                          isFailed ? "text-rose-200" : isTool ? "text-cyan-200" : "text-slate-100"
                        }`}
                      >
                        {formatEventTitle(ev)}
                      </span>
                      <span className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {STAGE_LABELS[ev.stage] || ev.stage}
                      </span>
                      {typeof durationMs === "number" && durationMs > 0 ? (
                        <span className="inline-flex items-center gap-0.5 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300">
                          <Clock className="h-2.5 w-2.5" />
                          {durationMs}ms
                        </span>
                      ) : null}
                      {typeof exitCode === "number" && isTool ? (
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                            exitCode === 0
                              ? "border border-emerald-700/50 bg-emerald-950/50 text-emerald-300"
                              : "border border-rose-700/60 bg-rose-950/60 text-rose-300"
                          }`}
                        >
                          exit {exitCode}
                        </span>
                      ) : null}
                      {typeof usage.latency_ms === "number" ? (
                        <span className="rounded border border-indigo-700/50 bg-indigo-950/40 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300">
                          LLM {usage.latency_ms}ms
                        </span>
                      ) : null}
                    </div>

                    <div className="flex items-center gap-2 text-[10px] text-slate-400">
                      <span>{new Date(ev.timestamp).toLocaleTimeString()}</span>
                      {hasDetails ? (
                        <button
                          type="button"
                          onClick={() => toggleExpand(ev.seq)}
                          aria-label={isExpanded ? "Hide details" : "Inspect details"}
                          className="inline-flex items-center gap-0.5 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-slate-300 hover:bg-slate-800"
                        >
                          {isExpanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                          Details
                        </button>
                      ) : null}
                    </div>
                  </div>

                  <p className="mt-1.5 leading-relaxed text-slate-300">{ev.summary}</p>

                  {hasDetails && isExpanded ? (
                    <div className="mt-2.5 space-y-1.5 rounded-lg border border-slate-800 bg-slate-900/80 p-2.5 font-mono text-[11px]">
                      {inputSummary ? (
                        <div>
                          <span className="text-slate-400">INPUT: </span>
                          <span className="text-indigo-200 break-all">{inputSummary}</span>
                        </div>
                      ) : null}
                      {outputSummary ? (
                        <div>
                          <span className="text-slate-400">OUTPUT: </span>
                          <span className="text-emerald-200 break-all">{outputSummary}</span>
                        </div>
                      ) : null}
                      {Object.keys(usage).length > 0 ? (
                        <div>
                          <span className="text-slate-400">TELEMETRY: </span>
                          <span className="text-slate-300">{JSON.stringify(usage)}</span>
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </li>
            );
          })}
          </ol>
        </div>
      )}

      {/* Quick Tool Execution Summary Footer */}
      {tools.length > 0 || agents.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-2.5 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <Terminal className="h-3.5 w-3.5 text-cyan-400" />
            <span>
              Tool calls recorded: <strong className="text-slate-200">{tools.length}</strong> • Agent runs:{" "}
              <strong className="text-slate-200">{agents.length}</strong>
            </span>
          </span>
          <span className="text-[10px] text-slate-500">Click Details on any step for tool I/O</span>
        </div>
      ) : null}
    </div>
  );
};
