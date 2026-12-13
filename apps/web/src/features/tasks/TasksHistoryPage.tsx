import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { ConfirmActionDialog } from "@/components/ConfirmActionDialog";
import { EmptyState, ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { StatusBadge } from "@/components/StatusBadge";

export const TasksHistoryPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null);

  const deleteTaskMutation = useMutation({
    mutationFn: (id: string) => api.deleteTask(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tasks"] }),
  });

  const tasksQuery = useQuery({
    queryKey: ["tasks", statusFilter, query],
    queryFn: () =>
      api.listTasks({
        status: statusFilter || undefined,
        q: query || undefined,
      }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Task History</h1>
          <p className="text-xs text-slate-400">Filter by status or search across tasks.</p>
        </div>
        <Link
          to="/tasks/new"
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" /> New Task
        </Link>
      </div>

      <div className="flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search tasks..."
            className="w-full rounded-xl border border-slate-800 bg-slate-900/70 py-2 pl-9 pr-3 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
        >
          <option value="">All statuses</option>
          <option value="awaiting_plan_approval">Awaiting plan approval</option>
          <option value="awaiting_change_approval">Awaiting change approval</option>
          <option value="ready_for_pr">Ready for PR</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {tasksQuery.isLoading ? (
        <LoadingState label="Loading task history..." />
      ) : tasksQuery.isError ? (
        <ErrorState message="Failed to load tasks." onRetry={() => tasksQuery.refetch()} />
      ) : (tasksQuery.data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No matching tasks"
          description="Create a new engineering task or adjust your status filter."
        />
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
          <div className="divide-y divide-slate-800">
            {tasksQuery.data?.items.map((task) => (
              <div
                key={task.id}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 hover:bg-slate-800/40"
              >
                <Link to={`/tasks/${task.id}`} className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-white hover:text-indigo-300">{task.title}</p>
                  <p className="mt-0.5 text-xs text-slate-400">
                    {task.repository_name} • base: <code>{task.base_branch}</code>
                    {task.working_branch ? (
                      <>
                        {" "}
                        • head: <code>{task.working_branch}</code>
                      </>
                    ) : null}
                  </p>
                </Link>
                <div className="flex items-center gap-2.5">
                  <StatusBadge status={task.status} />
                  <button
                    type="button"
                    aria-label={`Delete task ${task.title}`}
                    onClick={() => setDeleteTarget({ id: task.id, title: task.title })}
                    className="rounded-md p-1.5 text-slate-400 hover:bg-rose-950/60 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <ConfirmActionDialog
        open={Boolean(deleteTarget)}
        title={`Delete "${deleteTarget?.title ?? "task"}"?`}
        description="Permanently deletes this task, its isolated workspace branch, artifacts, and timeline history."
        confirmLabel="Delete Task"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteTaskMutation.mutate(deleteTarget.id);
          setDeleteTarget(null);
        }}
      />
    </div>
  );
};
