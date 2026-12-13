import React from "react";
import { CheckCircle2, Circle, Clock, XCircle } from "lucide-react";

const WORKFLOW_STAGES = [
  { id: "queued", label: "Queued" },
  { id: "repository_analysis", label: "Repository Analysis" },
  { id: "planning", label: "Planning" },
  { id: "awaiting_plan_approval", label: "Plan Approval" },
  { id: "implementation", label: "Implementation" },
  { id: "testing", label: "Sandboxed Testing" },
  { id: "debugging", label: "Bounded Repair" },
  { id: "security_review", label: "Security Scan" },
  { id: "code_review", label: "Code Review" },
  { id: "awaiting_change_approval", label: "Change Approval" },
  { id: "ready_for_pr", label: "Ready for PR" },
  { id: "completed", label: "PR Created / Done" },
];

export const StageTimeline: React.FC<{ currentStage: string; status: string }> = ({
  currentStage,
  status,
}) => {
  const effectiveIdx = WORKFLOW_STAGES.findIndex((s) => s.id === (status === "completed" ? "completed" : currentStage));
  const isTerminalFail = status === "failed" || status === "cancelled" || status === "rejected";

  return (
    <ol className="space-y-2" aria-label="Task workflow stages">
      {WORKFLOW_STAGES.map((stage, idx) => {
        const isCurrent = stage.id === currentStage && !isTerminalFail;
        const isDone = effectiveIdx > idx || (status === "completed" && idx === WORKFLOW_STAGES.length - 1);
        const isFailedAtCurrent = isTerminalFail && stage.id === currentStage;

        return (
          <li key={stage.id} className="flex items-center gap-2.5 text-xs">
            {isFailedAtCurrent ? (
              <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
            ) : isDone ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
            ) : isCurrent ? (
              <Clock className="h-4 w-4 shrink-0 text-indigo-400" />
            ) : (
              <Circle className="h-4 w-4 shrink-0 text-slate-600" />
            )}
            <span
              className={
                isFailedAtCurrent
                  ? "font-medium text-rose-300"
                  : isCurrent
                    ? "font-semibold text-indigo-300"
                    : isDone
                      ? "text-slate-300"
                      : "text-slate-500"
              }
            >
              {stage.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
};
