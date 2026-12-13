import React from "react";

const STATUS_STYLES: Record<string, string> = {
  queued: "bg-slate-800 text-slate-300 border-slate-700",
  repository_analysis: "bg-indigo-950/70 text-indigo-300 border-indigo-700/60",
  planning: "bg-indigo-950/70 text-indigo-300 border-indigo-700/60",
  awaiting_plan_approval: "bg-amber-950/70 text-amber-300 border-amber-700/60",
  implementation: "bg-blue-950/70 text-blue-300 border-blue-700/60",
  testing: "bg-cyan-950/70 text-cyan-300 border-cyan-700/60",
  debugging: "bg-orange-950/70 text-orange-300 border-orange-700/60",
  security_review: "bg-purple-950/70 text-purple-300 border-purple-700/60",
  code_review: "bg-violet-950/70 text-violet-300 border-violet-700/60",
  awaiting_change_approval: "bg-amber-950/70 text-amber-300 border-amber-700/60",
  ready_for_pr: "bg-emerald-950/70 text-emerald-300 border-emerald-700/60",
  pr_created: "bg-emerald-950/70 text-emerald-300 border-emerald-700/60",
  completed: "bg-emerald-950/80 text-emerald-300 border-emerald-700/70",
  passed: "bg-emerald-950/80 text-emerald-300 border-emerald-700/70",
  connected: "bg-emerald-950/80 text-emerald-300 border-emerald-700/70",
  failed: "bg-rose-950/80 text-rose-300 border-rose-700/70",
  blocked: "bg-rose-950/80 text-rose-300 border-rose-700/70",
  critical: "bg-rose-950/80 text-rose-300 border-rose-700/70",
  high: "bg-rose-950/70 text-rose-300 border-rose-700/60",
  medium: "bg-amber-950/70 text-amber-300 border-amber-700/60",
  low: "bg-slate-800 text-slate-300 border-slate-700",
  not_run: "bg-slate-800 text-slate-300 border-slate-700",
  cancelled: "bg-slate-800 text-slate-400 border-slate-700",
  rejected: "bg-rose-950/60 text-rose-300 border-rose-800/60",
};

export const StatusBadge: React.FC<{ status: string; className?: string }> = ({ status, className = "" }) => {
  const style = STATUS_STYLES[status] || "bg-slate-800 text-slate-300 border-slate-700";
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium capitalize ${style} ${className}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
};
