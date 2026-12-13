import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Github, Terminal } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "@/lib/api";

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [displayName, setDisplayName] = useState("Local Developer");
  const [email, setEmail] = useState("developer@codemind.local");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const authQuery = useQuery({ queryKey: ["authMe"], queryFn: api.authMe });

  const demoMutation = useMutation({
    mutationFn: () => api.demoLogin(displayName, email),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["authMe"] });
      navigate("/onboarding");
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiError ? err.message : "Demo login failed.");
    },
  });

  const handleGitHubLogin = async () => {
    setErrorMsg(null);
    try {
      const { authorize_url } = await api.githubStart();
      window.location.href = authorize_url;
    } catch (err) {
      setErrorMsg(
        err instanceof ApiError
          ? err.message
          : "GitHub OAuth is not configured in .env yet."
      );
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/80 p-7 shadow-xl">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 font-mono text-sm font-bold text-white">
            CM
          </div>
          <div>
            <h1 className="text-lg font-semibold text-white">Sign in to CodeMind</h1>
            <p className="text-xs text-slate-400">Encrypted sessions • No plaintext tokens in browser</p>
          </div>
        </div>

        {errorMsg ? (
          <div
            role="alert"
            className="mt-4 rounded-lg border border-rose-800/70 bg-rose-950/40 p-3 text-xs text-rose-200"
          >
            {errorMsg}
          </div>
        ) : null}

        <div className="mt-6 space-y-3">
          <button
            type="button"
            onClick={handleGitHubLogin}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-700 bg-slate-800 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-700"
          >
            <Github className="h-4 w-4" />
            Continue with GitHub OAuth
          </button>
          {!authQuery.data?.github_oauth_configured ? (
            <p className="text-[11px] text-slate-400">
              Set <code className="text-slate-300">GITHUB_CLIENT_ID</code> and{" "}
              <code className="text-slate-300">GITHUB_CLIENT_SECRET</code> in <code>.env</code> for
              live GitHub OAuth.
            </p>
          ) : null}
        </div>

        {authQuery.data?.demo_mode_enabled !== false ? (
          <div className="mt-6 border-t border-slate-800 pt-6">
            <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-300">
              <Terminal className="h-3.5 w-3.5" /> Local Development / Demo Mode
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-xs text-slate-400" htmlFor="demo-name">
                  Display name
                </label>
                <input
                  id="demo-name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400" htmlFor="demo-email">
                  Local email
                </label>
                <input
                  id="demo-email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <button
                type="button"
                disabled={demoMutation.isPending}
                onClick={() => demoMutation.mutate()}
                className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {demoMutation.isPending ? "Signing in..." : "Sign in to Local Workspace"}
              </button>
            </div>
          </div>
        ) : null}

        <div className="mt-5 text-center">
          <Link to="/" className="text-xs text-slate-400 hover:text-slate-200">
            Back to overview
          </Link>
        </div>
      </div>
    </div>
  );
};
