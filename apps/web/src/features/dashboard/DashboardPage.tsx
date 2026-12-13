import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderGit2, GitPullRequest, ListTodo, Plus, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { StatusBadge } from "@/components/StatusBadge";

export const DashboardPage: React.FC = () => {
  const queryClient = useQueryClient();
  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: api.listRepos });
  const tasksQuery = useQuery({ queryKey: ["tasks"], queryFn: () => api.listTasks() });

  const demoRepoMutation = useMutation({
    mutationFn: api.connectDemoRepo,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["repositories"] }),
  });

  if (reposQuery.isLoading || tasksQuery.isLoading) {
    return <LoadingState label="Loading workspace overview..." />;
  }
  if (reposQuery.isError || tasksQuery.isError) {
    return (
      <ErrorState
        message="Could not fetch repositories or tasks from the API."
        onRetry={() => {
          reposQuery.refetch();
          tasksQuery.refetch();
        }}
      />
    );
  }

  const repos = reposQuery.data?.items ?? [];
  const tasks = tasksQuery.data?.items ?? [];

  const activeTasks = tasks.filter(
    (t) => !["completed", "failed", "cancelled", "rejected"].includes(t.status)
  );
  const reviewReady = tasks.filter((t) =>
    ["awaiting_plan_approval", "awaiting_change_approval", "ready_for_pr"].includes(t.status)
  );
  const completedTasks = tasks.filter((t) => t.status === "completed");

  const statusBuckets = tasks.reduce<Record<string, number>>((acc, t) => {
    const label = t.status.replace(/_/g, " ");
    acc[label] = (acc[label] || 0) + 1;
    return acc;
  }, {});
  const chartData = Object.entries(statusBuckets).map(([name, count]) => ({ name, count }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Engineering Overview</h1>
          <p className="text-xs text-slate-400">Live status calculated from persisted tasks and indexes.</p>
        </div>
        <Link
          to="/tasks/new"
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          <Plus className="h-4 w-4" /> New Task
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Connected Repositories", value: repos.length, icon: FolderGit2 },
          { label: "Active Tasks", value: activeTasks.length, icon: ListTodo },
          { label: "Awaiting Approval", value: reviewReady.length, icon: ShieldCheck },
          { label: "Completed / PRs", value: completedTasks.length, icon: GitPullRequest },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>{label}</span>
              <Icon className="h-4 w-4 text-indigo-400" />
            </div>
            <div className="mt-2 text-2xl font-bold text-white">{value}</div>
          </div>
        ))}
      </div>

      {repos.length === 0 ? (
        <EmptyState
          title="No repositories connected yet"
          description="Connect a GitHub repository in Onboarding or initialize the disposable local Python fixture repository."
          action={
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => demoRepoMutation.mutate()}
                disabled={demoRepoMutation.isPending}
                className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                {demoRepoMutation.isPending ? "Connecting..." : "Connect Local Demo Repo"}
              </button>
              <Link
                to="/onboarding"
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-white"
              >
                Open Onboarding
              </Link>
            </div>
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-2">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Recent Tasks</h2>
              <Link to="/tasks" className="text-xs text-indigo-400 hover:text-indigo-300">
                View all
              </Link>
            </div>
            {tasks.length === 0 ? (
              <EmptyState
                title="No tasks created yet"
                description="Start a task to analyze a repository, review a plan, and verify changes."
                action={
                  <Link
                    to="/tasks/new"
                    className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    Create First Task
                  </Link>
                }
              />
            ) : (
              <div className="divide-y divide-slate-800">
                {tasks.slice(0, 6).map((task) => (
                  <Link
                    key={task.id}
                    to={`/tasks/${task.id}`}
                    className="flex items-center justify-between gap-4 py-3 hover:bg-slate-800/30"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-100">{task.title}</p>
                      <p className="truncate text-[11px] text-slate-400">
                        {task.repository_name} • base: {task.base_branch}
                      </p>
                    </div>
                    <StatusBadge status={task.status} />
                  </Link>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <h2 className="mb-4 text-sm font-semibold text-white">Task Status Distribution</h2>
            {chartData.length === 0 ? (
              <p className="text-xs text-slate-500">Create tasks to populate status metrics.</p>
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <XAxis dataKey="name" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        border: "1px solid #334155",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
