import React from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export const LoadingState: React.FC<{ label?: string }> = ({ label = "Loading..." }) => (
  <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-sm text-slate-400">
    <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
    <span>{label}</span>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-12 text-center">
    <Inbox className="mb-3 h-8 w-8 text-slate-500" />
    <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
    <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
    {action ? <div className="mt-4">{action}</div> : null}
  </div>
);

export const ErrorState: React.FC<{
  title?: string;
  message: string;
  onRetry?: () => void;
}> = ({ title = "Unable to load data", message, onRetry }) => (
  <div
    role="alert"
    className="flex flex-col gap-3 rounded-xl border border-rose-900/70 bg-rose-950/30 p-5 text-sm text-rose-200"
  >
    <div className="flex items-center gap-2 font-semibold">
      <AlertTriangle className="h-4 w-4 text-rose-400" />
      <span>{title}</span>
    </div>
    <p className="text-xs text-rose-300/90">{message}</p>
    {onRetry ? (
      <div>
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-rose-700 bg-rose-900/40 px-3 py-1.5 text-xs font-medium text-rose-100 hover:bg-rose-900/70"
        >
          Retry
        </button>
      </div>
    ) : null}
  </div>
);
