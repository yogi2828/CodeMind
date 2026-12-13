import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";

export const AdminOperationsPage: React.FC = () => {
  const statusQuery = useQuery({ queryKey: ["workerStatus"], queryFn: api.getWorkerStatus });
  const auditQuery = useQuery({ queryKey: ["adminAudit"], queryFn: api.getAdminAudit });

  if (statusQuery.isLoading || auditQuery.isLoading) {
    return <LoadingState label="Loading operations telemetry..." />;
  }
  if (statusQuery.isError) {
    return <ErrorState message="Operations view requires owner/admin authorization." />;
  }

  const ws = statusQuery.data!;
  const events = auditQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Operations & Audit</h1>
        <p className="text-xs text-slate-400">
          Worker health, queue depth, sandbox runtime status, and immutable audit events.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs text-slate-400">Worker Mode</span>
          <p className="mt-1 font-mono text-sm font-semibold text-white">{ws.worker_mode}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs text-slate-400">Queue Depth / Active</span>
          <p className="mt-1 text-xl font-bold text-white">
            {ws.queue_depth} / {ws.active_tasks}
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs text-slate-400">Failed Tasks</span>
          <p className="mt-1 text-xl font-bold text-rose-300">{ws.failed_tasks}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
          <span className="text-xs text-slate-400">Sandbox & Model</span>
          <p className="mt-1 text-xs font-medium text-slate-200">
            {ws.sandbox_provider} {ws.sandbox_unsafe ? "(UNSAFE)" : ""} • Ollama:{" "}
            {ws.ollama_reachable ? "Up" : "Unreachable"}
          </p>
        </div>
      </div>

      {ws.sandbox_unsafe ? (
        <div className="flex items-center gap-2 rounded-xl border border-amber-700/70 bg-amber-950/30 p-4 text-xs text-amber-200">
          <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            Active sandbox provider is <code>local_unsafe</code>. Do not execute untrusted external
            repositories without switching to rootless Podman or Docker isolation.
          </span>
        </div>
      ) : null}

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <Activity className="h-4 w-4 text-indigo-400" /> Audit Event Log ({events.length})
        </h2>
        <div className="max-h-96 divide-y divide-slate-800 overflow-y-auto text-xs">
          {events.map((ev) => (
            <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <div>
                <span className="font-mono font-semibold text-indigo-300">{ev.action}</span>
                <span className="ml-2 text-slate-400">
                  by {ev.actor_type}:{ev.actor_id.slice(0, 12)}
                </span>
              </div>
              <span className="text-[11px] text-slate-500">
                {new Date(ev.created_at).toLocaleString()}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
