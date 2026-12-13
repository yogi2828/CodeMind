import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FolderGit2, Github, ShieldCheck, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

export const OnboardingPage: React.FC = () => {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState<string | null>(null);
  const [aiStatusMsg, setAiStatusMsg] = useState<string | null>(null);
  const [aiOk, setAiOk] = useState<boolean | null>(null);

  const connectionsQuery = useQuery({
    queryKey: ["githubConnections"],
    queryFn: api.listConnections,
  });
  const reposQuery = useQuery({
    queryKey: ["repositories"],
    queryFn: api.listRepos,
  });
  const aiQuery = useQuery({
    queryKey: ["aiSettings"],
    queryFn: api.getAISettings,
  });

  const demoRepoMutation = useMutation({
    mutationFn: api.connectDemoRepo,
    onSuccess: async (repo) => {
      await queryClient.invalidateQueries({ queryKey: ["repositories"] });
      setFeedback(`Connected and indexed local fixture repository: ${repo.full_name}`);
    },
    onError: (err) => {
      setFeedback(err instanceof ApiError ? err.message : "Failed to connect demo repository.");
    },
  });

  const testAiMutation = useMutation({
    mutationFn: () => api.testAISettings(),
    onSuccess: (res) => {
      setAiOk(res.ok);
      setAiStatusMsg(res.message);
    },
    onError: (err) => {
      setAiOk(false);
      setAiStatusMsg(err instanceof ApiError ? err.message : "Model check failed.");
    },
  });

  const handleGitHubConnect = async () => {
    try {
      const { authorize_url } = await api.githubStart();
      window.location.href = authorize_url;
    } catch (err) {
      setFeedback(err instanceof ApiError ? err.message : "GitHub OAuth is not configured.");
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Workspace Onboarding</h1>
        <p className="mt-1 text-xs text-slate-400">
          Connect a repository and verify your local AI model before launching tasks.
        </p>
      </div>

      {feedback ? (
        <div className="rounded-xl border border-indigo-700/60 bg-indigo-950/40 p-3 text-xs text-indigo-200">
          {feedback}
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            1. Least-Privilege Permissions
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-400">
            CodeMind encrypts GitHub tokens at rest using Fernet symmetric encryption, never exposes
            tokens to the browser or model prompts, and never pushes to your default branch or merges
            pull requests automatically.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Github className="h-4 w-4 text-indigo-400" />
              2. GitHub Connection
            </div>
            {connectionsQuery.data?.some((c) => c.status === "connected") ? (
              <StatusBadge status="connected" />
            ) : null}
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Connect GitHub via OAuth to authorize repositories, or use the local fixture repository
            for offline development.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleGitHubConnect}
              className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
            >
              Connect GitHub OAuth
            </button>
            <button
              type="button"
              onClick={() => demoRepoMutation.mutate()}
              disabled={demoRepoMutation.isPending}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {demoRepoMutation.isPending ? "Indexing..." : "Connect Local Demo Repo"}
            </button>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <FolderGit2 className="h-4 w-4 text-indigo-400" />
            3. Connected Repositories ({reposQuery.data?.total ?? 0})
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Select authorized repositories and inspect their commit-pinned index before starting work.
          </p>
          <div className="mt-4">
            <Link
              to="/repositories"
              className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
            >
              Manage Repositories
            </Link>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Sparkles className="h-4 w-4 text-indigo-400" />
            4. Local Model Readiness
          </div>
          <p className="mt-2 text-xs text-slate-400">
            Provider: <span className="text-slate-200">{aiQuery.data?.provider ?? "ollama"}</span> •
            Model:{" "}
            <code className="text-slate-200">{aiQuery.data?.model_name || "(not configured)"}</code>
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => testAiMutation.mutate()}
              disabled={testAiMutation.isPending}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-700"
            >
              {testAiMutation.isPending ? "Checking..." : "Test Model Endpoint"}
            </button>
            <Link
              to="/settings"
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              Configure AI Settings
            </Link>
          </div>
          {aiStatusMsg ? (
            <p className={`mt-3 text-xs ${aiOk ? "text-emerald-300" : "text-amber-300"}`}>
              {aiOk ? <CheckCircle2 className="mr-1 inline h-3.5 w-3.5" /> : null}
              {aiStatusMsg}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
};
