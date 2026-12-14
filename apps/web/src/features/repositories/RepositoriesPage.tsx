import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Code2, FolderGit2, GitBranch, RefreshCw, Search, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { ConfirmActionDialog } from "@/components/ConfirmActionDialog";
import { EmptyState, ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { StatusBadge } from "@/components/StatusBadge";
import type { GitHubRemoteRepo } from "@/lib/types";

export const RepositoriesPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [showGitHubPicker, setShowGitHubPicker] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; name: string } | null>(null);

  const deleteRepoMutation = useMutation({
    mutationFn: (id: string) => api.deleteRepo(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["repositories"] }),
    onError: (err) => setBannerError(err instanceof ApiError ? err.message : "Failed to delete repository"),
  });

  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: api.listRepos });
  const connectionsQuery = useQuery({ queryKey: ["githubConnections"], queryFn: api.listConnections });
  const remoteReposQuery = useQuery({
    queryKey: ["githubRemoteRepos"],
    queryFn: api.listGitHubRepos,
    enabled: showGitHubPicker,
  });

  const demoMutation = useMutation({
    mutationFn: api.connectDemoRepo,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["repositories"] }),
    onError: (err) => setBannerError(err instanceof ApiError ? err.message : "Failed to add demo repo"),
  });

  const connectRemoteMutation = useMutation({
    mutationFn: (repo: GitHubRemoteRepo) => {
      const activeConn = connectionsQuery.data?.find((c) => c.status === "connected");
      return api.connectRepo(repo, activeConn?.id);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["repositories"] });
      setShowGitHubPicker(false);
    },
    onError: (err) => setBannerError(err instanceof ApiError ? err.message : "Failed to connect repo"),
  });

  if (reposQuery.isLoading) return <LoadingState label="Loading repositories..." />;
  if (reposQuery.isError) return <ErrorState message="Failed to load repositories." onRetry={() => reposQuery.refetch()} />;

  const repos = (reposQuery.data?.items ?? []).filter(
    (r) =>
      r.full_name.toLowerCase().includes(search.toLowerCase()) ||
      (r.primary_language || "").toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Repositories</h1>
          <p className="text-xs text-slate-400">
            Authorized repositories indexed with commit-pinned metadata and secret exclusions.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setShowGitHubPicker((v) => !v)}
            className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-white hover:bg-slate-700"
          >
            {showGitHubPicker ? "Hide GitHub Repos" : "Add from GitHub"}
          </button>
          <button
            type="button"
            onClick={() => demoMutation.mutate()}
            disabled={demoMutation.isPending}
            className="rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {demoMutation.isPending ? "Indexing..." : "Connect Local Demo Repo"}
          </button>
        </div>
      </div>

      {bannerError ? (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/40 p-3 text-xs text-rose-200">
          {bannerError}
        </div>
      ) : null}

      {showGitHubPicker ? (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Authorized GitHub Repositories</h2>
            <button
              type="button"
              onClick={() => remoteReposQuery.refetch()}
              className="inline-flex items-center gap-1 text-xs text-indigo-400"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </div>
          {remoteReposQuery.isLoading ? (
            <LoadingState label="Querying GitHub API..." />
          ) : remoteReposQuery.isError ? (
            <ErrorState
              title="GitHub not connected"
              message="Connect your GitHub account in Onboarding or Settings first."
            />
          ) : (
            <div className="grid gap-2 sm:grid-cols-2">
              {(remoteReposQuery.data ?? []).map((repo) => (
                <div
                  key={repo.provider_repo_id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-slate-100">{repo.full_name}</p>
                    <p className="truncate text-[11px] text-slate-400">
                      {repo.visibility} • {repo.default_branch}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => connectRemoteMutation.mutate(repo)}
                    className="shrink-0 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500"
                  >
                    Connect
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search repositories by name or language..."
          className="w-full rounded-xl border border-slate-800 bg-slate-900/70 py-2 pl-9 pr-4 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
        />
      </div>

      {repos.length === 0 ? (
        <EmptyState
          title="No connected repositories"
          description="Connect the local demo fixture repository or authorize a GitHub repository."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {repos.map((repo) => (
            <div
              key={repo.id}
              className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 transition hover:border-indigo-700/70"
            >
              <div className="flex items-start justify-between gap-3">
                <Link to={`/repositories/${repo.id}`} className="flex items-center gap-2 min-w-0">
                  <FolderGit2 className="h-4 w-4 shrink-0 text-indigo-400" />
                  <h2 className="truncate text-sm font-semibold text-white hover:text-indigo-300">{repo.full_name}</h2>
                </Link>
                <div className="flex items-center gap-2">
                  <StatusBadge status={repo.index_status} />
                  <button
                    type="button"
                    aria-label={`Delete ${repo.full_name}`}
                    onClick={() => setDeleteTarget({ id: repo.id, name: repo.full_name })}
                    className="rounded-md p-1 text-slate-400 hover:bg-rose-950/60 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <Link to={`/repositories/${repo.id}`} className="block">
                <p className="mt-2 line-clamp-2 text-xs text-slate-400">
                  {repo.description || "No repository description."}
                </p>
              </Link>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-[11px] text-slate-400">
                <div className="flex flex-wrap items-center gap-3">
                  <span>{repo.primary_language || "Unknown"}</span>
                  <span className="inline-flex items-center gap-1">
                    <GitBranch className="h-3 w-3" /> {repo.default_branch}
                  </span>
                  <span>{repo.visibility}</span>
                  {repo.last_indexed_sha ? (
                    <span className="font-mono text-slate-300">{repo.last_indexed_sha.slice(0, 8)}</span>
                  ) : null}
                </div>
                <Link
                  to={`/repositories/${repo.id}/ide`}
                  className="inline-flex items-center gap-1 rounded-md border border-indigo-500/40 bg-indigo-600/15 px-2 py-0.5 font-medium text-indigo-300 hover:bg-indigo-600/30"
                >
                  <Code2 className="h-3 w-3" /> Open IDE
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}

      <ConfirmActionDialog
        open={Boolean(deleteTarget)}
        title={`Delete ${deleteTarget?.name ?? "repository"}?`}
        description="Removes this repository connection, indexed files, and associated tasks from CodeMind."
        confirmLabel="Delete Repository"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteRepoMutation.mutate(deleteTarget.id);
          setDeleteTarget(null);
        }}
      />
    </div>
  );
};
