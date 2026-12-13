import React, { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Download, Play, ShieldCheck } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { LoadingState } from "@/components/EmptyAndErrorStates";

export const NewTaskPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: api.listRepos });
  const aiTestQuery = useQuery({ queryKey: ["aiTest"], queryFn: () => api.testAISettings() });

  const [repoId, setRepoId] = useState(searchParams.get("repo") || "");
  const [baseBranch, setBaseBranch] = useState("main");
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [issueUrl, setIssueUrl] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [issueStatus, setIssueStatus] = useState<string | null>(null);

  const branchesQuery = useQuery({
    queryKey: ["repoBranches", repoId],
    queryFn: () => api.listRepoBranches(repoId),
    enabled: Boolean(repoId),
  });

  const importIssueMutation = useMutation({
    mutationFn: () => api.lookupGitHubIssue(issueUrl),
    onSuccess: (issue) => {
      if (!title.trim()) setTitle(issue.title);
      if (!prompt.trim()) setPrompt(issue.body || issue.title);
      setIssueStatus(`Imported GitHub Issue #${issue.number} (${issue.state}).`);
      setErrorMsg(null);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not import GitHub issue."),
  });

  useEffect(() => {
    const repos = reposQuery.data?.items ?? [];
    if (!repoId && repos.length > 0) {
      setRepoId(repos[0].id);
      setBaseBranch(repos[0].default_branch);
    }
  }, [reposQuery.data, repoId]);

  const createMutation = useMutation({
    mutationFn: () =>
      api.createTask({
        repository_id: repoId,
        title,
        prompt,
        base_branch: baseBranch,
        issue_url: issueUrl || undefined,
        auto_start: true,
      }),
    onSuccess: (task) => navigate(`/tasks/${task.id}`),
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : "Could not create task."),
  });

  if (reposQuery.isLoading) return <LoadingState label="Loading repositories..." />;
  const repos = reposQuery.data?.items ?? [];

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">New Engineering Task</h1>
        <p className="mt-1 text-xs text-slate-400">
          CodeMind creates an isolated branch, proposes a plan for your approval, and asks again
          before opening any pull request.
        </p>
      </div>

      <div
        className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs ${
          aiTestQuery.data?.ok
            ? "border-emerald-800/70 bg-emerald-950/30 text-emerald-200"
            : "border-amber-800/70 bg-amber-950/30 text-amber-200"
        }`}
      >
        {aiTestQuery.data?.ok ? (
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
        ) : (
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        )}
        <div>
          <p className="font-semibold">
            Model readiness: {aiTestQuery.data?.ok ? "Ready" : "Not reachable"}
          </p>
          <p className="mt-0.5 text-[11px] opacity-90">
            {aiTestQuery.data?.message || "Checking local Ollama/OpenAI-compatible endpoint..."}
          </p>
        </div>
      </div>

      {errorMsg ? (
        <div role="alert" className="rounded-xl border border-rose-800 bg-rose-950/40 p-3 text-xs text-rose-200">
          {errorMsg}
        </div>
      ) : null}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setErrorMsg(null);
          createMutation.mutate();
        }}
        className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-6"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="task-repo" className="block text-xs font-medium text-slate-300">
              Repository
            </label>
            <select
              id="task-repo"
              value={repoId}
              onChange={(e) => {
                setRepoId(e.target.value);
                const found = repos.find((r) => r.id === e.target.value);
                if (found) setBaseBranch(found.default_branch);
              }}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            >
              {repos.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.full_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="task-branch" className="block text-xs font-medium text-slate-300">
              Base branch
            </label>
            <select
              id="task-branch"
              value={baseBranch}
              onChange={(e) => setBaseBranch(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            >
              {Array.from(new Set([baseBranch, ...(branchesQuery.data ?? [])]))
                .filter(Boolean)
                .map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="task-title" className="block text-xs font-medium text-slate-300">
            Task title
          </label>
          <input
            id="task-title"
            required
            minLength={3}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g., Add CSV export helper and unit tests"
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="task-prompt" className="block text-xs font-medium text-slate-300">
            Detailed engineering request
          </label>
          <textarea
            id="task-prompt"
            required
            minLength={5}
            rows={5}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Describe the feature or bug fix, expected behavior, edge cases, and tests..."
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="task-issue" className="block text-xs font-medium text-slate-300">
            Optional GitHub Issue URL
          </label>
          <div className="mt-1 flex gap-2">
            <input
              id="task-issue"
              value={issueUrl}
              onChange={(e) => setIssueUrl(e.target.value)}
              placeholder="https://github.com/owner/repo/issues/42"
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="button"
              disabled={!issueUrl.trim() || importIssueMutation.isPending}
              onClick={() => importIssueMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {importIssueMutation.isPending ? "Importing..." : "Import Issue"}
            </button>
          </div>
          {issueStatus ? <p className="mt-1 text-[11px] text-emerald-300">{issueStatus}</p> : null}
        </div>

        <div className="flex items-center justify-between border-t border-slate-800 pt-4">
          <span className="inline-flex items-center gap-1.5 text-[11px] text-slate-400">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            Human approval required before edits and before PR creation
          </span>
          <button
            type="submit"
            disabled={createMutation.isPending || repos.length === 0}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {createMutation.isPending ? "Creating..." : "Start Analysis & Plan"}
          </button>
        </div>
      </form>
    </div>
  );
};
