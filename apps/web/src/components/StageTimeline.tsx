import React from "react";
import { CheckCircle2, Circle, Clock, Loader2, MinusCircle, XCircle } from "lucide-react";
import type { TaskEvent } from "@/lib/types";

const WORKFLOW_STAGES = [
  { id: "queued", label: "Queued", subtitle: "Task registered" },
  { id: "repository_analysis", label: "Repository Analysis", subtitle: "Index & symbol map" },
  { id: "planning", label: "Planning", subtitle: "AI implementation plan" },
  { id: "awaiting_plan_approval", label: "Plan Approval", subtitle: "Human gate" },
  { id: "implementation", label: "Implementation", subtitle: "Branch & workspace edits" },
  { id: "testing", label: "Sandboxed Testing", subtitle: "Isolated test suite" },
  { id: "debugging", label: "Bounded Repair", subtitle: "Optional debug loop" },
  { id: "security_review", label: "Security Scan", subtitle: "Bandit & secret checks" },
  { id: "code_review", label: "Code Review", subtitle: "Diff & criteria verification" },
  { id: "awaiting_change_approval", label: "Change Approval", subtitle: "Human gate" },
  { id: "ready_for_pr", label: "Ready for PR", subtitle: "Preview prepared" },
  { id: "completed", label: "PR Created / Done", subtitle: "Pull request opened" },
];

const ACTIVE_AGENT_STAGES = new Set([
  "repository_analysis",
  "planning",
  "implementation",
  "testing",
  "debugging",
  "security_review",
  "code_review",
]);

const GATE_STAGES = new Set(["awaiting_plan_approval", "awaiting_change_approval", "ready_for_pr"]);

function normalizeStageId(stage: string, status: string): string {
  if (status === "completed" || status === "pr_created") return "completed";
  return stage;
}

interface StageTimelineProps {
  currentStage: string;
  status: string;
  debugAttempts?: number;
  events?: TaskEvent[];
}

export const StageTimeline: React.FC<StageTimelineProps> = ({
  currentStage,
  status,
  debugAttempts = 0,
  events = [],
}) => {
  const normalizedStage = normalizeStageId(currentStage, status);
  const effectiveIdx = WORKFLOW_STAGES.findIndex((s) => s.id === normalizedStage);
  const isTerminalFail = status === "failed" || status === "cancelled" || status === "rejected";

  // Build quick timestamp lookup per stage from recorded timeline events
  const stageTimeMap = new Map<string, string>();
  for (const ev of events) {
    if (ev.stage && !stageTimeMap.has(ev.stage)) {
      stageTimeMap.set(
        ev.stage,
        new Date(ev.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
      );
    }
  }

  return (
    <ol className="relative space-y-1.5" aria-label="Task workflow stages">
      {WORKFLOW_STAGES.map((stage, idx) => {
        const isCurrent = stage.id === normalizedStage && !isTerminalFail && status !== "completed";
        const isSkippedDebug =
          stage.id === "debugging" &&
          debugAttempts === 0 &&
          effectiveIdx > idx;
        const isDone =
          !isSkippedDebug &&
          (effectiveIdx > idx || (status === "completed" && idx === WORKFLOW_STAGES.length - 1));
        const isFailedAtCurrent = isTerminalFail && stage.id === normalizedStage;
        const isWaitingGate = isCurrent && GATE_STAGES.has(stage.id);
        const isSpinning = isCurrent && ACTIVE_AGENT_STAGES.has(stage.id);
        const timestampLabel = stageTimeMap.get(stage.id);

        return (
          <li
            key={stage.id}
            className={`relative flex items-start gap-2.5 rounded-lg px-2 py-1.5 text-xs transition ${
              isCurrent
                ? isWaitingGate
                  ? "border border-amber-700/50 bg-amber-950/25"
                  : "border border-indigo-700/50 bg-indigo-950/30"
                : isFailedAtCurrent
                  ? "border border-rose-800/60 bg-rose-950/30"
                  : "border border-transparent"
            }`}
          >
            <div className="mt-0.5 shrink-0">
              {isFailedAtCurrent ? (
                <XCircle className="h-4 w-4 text-rose-400" />
              ) : isSkippedDebug ? (
                <MinusCircle className="h-4 w-4 text-slate-500" />
              ) : isDone ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              ) : isSpinning ? (
                <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
              ) : isCurrent ? (
                <Clock className="h-4 w-4 text-amber-400" />
              ) : (
                <Circle className="h-4 w-4 text-slate-600" />
              )}
            </div>

            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <span
                  className={
                    isFailedAtCurrent
                      ? "font-semibold text-rose-300"
                      : isSkippedDebug
                        ? "text-slate-500 line-through"
                        : isWaitingGate
                          ? "font-semibold text-amber-200"
                          : isCurrent
                            ? "font-semibold text-indigo-200"
                            : isDone
                              ? "font-medium text-slate-200"
                              : "text-slate-500"
                  }
                >
                  {stage.label}
                </span>
                {timestampLabel ? (
                  <span className="shrink-0 whitespace-nowrap font-mono text-[10px] tabular-nums text-slate-500">
                    {timestampLabel}
                  </span>
                ) : isSkippedDebug ? (
                  <span className="shrink-0 whitespace-nowrap text-[10px] text-slate-500">Skipped</span>
                ) : null}
              </div>
              {isCurrent || isFailedAtCurrent ? (
                <p className="mt-0.5 text-[10px] text-slate-400">
                  {isWaitingGate ? "Action required" : stage.subtitle}
                </p>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
};
