import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu, Github, Palette, ShieldAlert, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { UI_THEMES, useTheme } from "@/lib/theme";
import type { AISettings, ExecutionSettings } from "@/lib/types";
import { ConfirmActionDialog } from "@/components/ConfirmActionDialog";
import { LoadingState } from "@/components/EmptyAndErrorStates";
import { StatusBadge } from "@/components/StatusBadge";

export const SettingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { theme, setTheme } = useTheme();
  const aiQuery = useQuery({ queryKey: ["aiSettings"], queryFn: api.getAISettings });
  const execQuery = useQuery({ queryKey: ["execSettings"], queryFn: api.getExecutionSettings });
  const connectionsQuery = useQuery({ queryKey: ["githubConnections"], queryFn: api.listConnections });

  const [aiForm, setAiForm] = useState<AISettings | null>(null);
  const [execForm, setExecForm] = useState<ExecutionSettings | null>(null);
  const [aiTestMsg, setAiTestMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [discoveredModels, setDiscoveredModels] = useState<string[]>([]);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [revokeTargetId, setRevokeTargetId] = useState<string | null>(null);

  useEffect(() => {
    if (aiQuery.data) setAiForm(aiQuery.data);
  }, [aiQuery.data]);

  useEffect(() => {
    if (execQuery.data) setExecForm(execQuery.data);
  }, [execQuery.data]);

  const saveAiMutation = useMutation({
    mutationFn: (payload: AISettings) => api.updateAISettings(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["aiSettings"] });
      setSaveMsg("AI settings saved.");
    },
  });

  const testAiMutation = useMutation({
    mutationFn: () => api.testAISettings(aiForm ?? undefined),
    onSuccess: (res) => {
      setDiscoveredModels(res.available_models || []);
      setAiTestMsg({ ok: res.ok, text: `${res.message} (${res.latency_ms}ms)` });
    },
    onError: (err) => setAiTestMsg({ ok: false, text: err instanceof ApiError ? err.message : "Test failed" }),
  });

  const saveExecMutation = useMutation({
    mutationFn: (payload: ExecutionSettings) => api.updateExecutionSettings(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["execSettings"] });
      setSaveMsg("Execution limits saved.");
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: ({ id, purge }: { id: string; purge: boolean }) => api.deleteConnection(id, purge),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["githubConnections"] }),
  });

  if (aiQuery.isLoading || execQuery.isLoading || !aiForm || !execForm) {
    return <LoadingState label="Loading settings..." />;
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Workspace Settings</h1>
        <p className="text-xs text-slate-400">
          Configure local AI inference, GitHub connections, and sandbox execution policies.
        </p>
      </div>

      {saveMsg ? (
        <div className="rounded-xl border border-emerald-800 bg-emerald-950/30 p-3 text-xs text-emerald-200">
          {saveMsg}
        </div>
      ) : null}

      {/* Appearance & Themes */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Palette className="h-4 w-4 text-indigo-400" /> Appearance & UI Theme
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {UI_THEMES.map((item) => {
            const active = theme === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTheme(item.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  active
                    ? "border-indigo-500 bg-indigo-600/20"
                    : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-white">{item.name}</span>
                  <div className="flex gap-1">
                    {item.swatches.map((hex) => (
                      <span
                        key={hex}
                        className="h-3 w-3 rounded-full border border-slate-700"
                        style={{ backgroundColor: hex }}
                      />
                    ))}
                  </div>
                </div>
                <p className="mt-1.5 text-[11px] text-slate-400">{item.description}</p>
              </button>
            );
          })}
        </div>
      </section>

      {/* AI Settings */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Cpu className="h-4 w-4 text-indigo-400" /> AI Model Provider
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs text-slate-400">Provider</label>
            <select
              value={aiForm.provider}
              onChange={(e) => {
                const nextProvider = e.target.value as "ollama" | "gemini" | "openai_compatible";
                let nextModel = aiForm.model_name;
                if (nextProvider === "gemini" && (!nextModel || nextModel.includes("qwen") || nextModel.includes("codemind"))) {
                  nextModel = "gemini-2.5-flash";
                } else if (nextProvider === "ollama" && nextModel.startsWith("gemini-")) {
                  nextModel = "codemind-engineer:latest";
                }
                setAiForm({ ...aiForm, provider: nextProvider, model_name: nextModel });
              }}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            >
              <option value="ollama">Ollama — Local Free Primary (codemind-engineer)</option>
              <option value="gemini">Google Gemini AI (Optional Cloud)</option>
              <option value="openai_compatible">OpenAI-Compatible Endpoint (Optional)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Model Name</label>
            <input
              value={aiForm.model_name}
              onChange={(e) => setAiForm({ ...aiForm, model_name: e.target.value })}
              placeholder={aiForm.provider === "gemini" ? "gemini-2.5-flash" : "codemind-engineer:latest"}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
          {aiForm.provider === "ollama" ? (
            <div>
              <label className="block text-xs text-slate-400">Ollama Base URL</label>
              <input
                value={aiForm.ollama_base_url}
                onChange={(e) => setAiForm({ ...aiForm, ollama_base_url: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
          ) : (
            <div>
              <label className="block text-xs text-slate-400">
                API Key{" "}
                {aiForm.has_api_key ? (
                  <span className="ml-1 text-emerald-400">(Saved encrypted / .env ready)</span>
                ) : null}
              </label>
              <input
                type="password"
                value={aiForm.api_key || ""}
                onChange={(e) => setAiForm({ ...aiForm, api_key: e.target.value })}
                placeholder={
                  aiForm.has_api_key
                    ? "Leave blank to keep saved / .env key"
                    : "Paste API key (stored encrypted via Fernet)"
                }
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
          )}
          {aiForm.provider === "openai_compatible" ? (
            <div>
              <label className="block text-xs text-slate-400">OpenAI-Compatible Base URL</label>
              <input
                value={aiForm.openai_compat_base_url}
                onChange={(e) => setAiForm({ ...aiForm, openai_compat_base_url: e.target.value })}
                placeholder="https://api.groq.com/openai"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              />
            </div>
          ) : null}
          <div>
            <label className="block text-xs text-slate-400">Context Window</label>
            <input
              type="number"
              value={aiForm.context_window}
              onChange={(e) => setAiForm({ ...aiForm, context_window: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Request Timeout (seconds)</label>
            <input
              type="number"
              min={10}
              max={1800}
              value={aiForm.request_timeout_seconds}
              onChange={(e) =>
                setAiForm({ ...aiForm, request_timeout_seconds: Number(e.target.value) })
              }
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => saveAiMutation.mutate(aiForm)}
            className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            Save AI Settings
          </button>
          <button
            type="button"
            onClick={() => testAiMutation.mutate()}
            className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-700"
          >
            Test Model Connection
          </button>
        </div>
        {aiTestMsg ? (
          <p className={`text-xs ${aiTestMsg.ok ? "text-emerald-300" : "text-amber-300"}`}>
            {aiTestMsg.ok ? <CheckCircle2 className="mr-1 inline h-3.5 w-3.5" /> : null}
            {aiTestMsg.text}
          </p>
        ) : null}
        {discoveredModels.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-slate-400">Available models:</span>
            {discoveredModels.map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setAiForm({ ...aiForm, model_name: m })}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[11px] text-indigo-300 hover:bg-slate-800"
              >
                {m}
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {/* Execution & Sandbox Settings */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <ShieldAlert className="h-4 w-4 text-amber-400" /> Sandbox & Execution Limits
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs text-slate-400">Sandbox Provider</label>
            <select
              value={execForm.sandbox_provider}
              onChange={(e) =>
                setExecForm({
                  ...execForm,
                  sandbox_provider: e.target.value as "podman" | "docker" | "local_unsafe",
                })
              }
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            >
              <option value="podman">Podman Rootless (Recommended)</option>
              <option value="docker">Docker Isolated</option>
              <option value="local_unsafe">Local Unsafe Subprocess (Dev Only)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400">Timeout (seconds)</label>
            <input
              type="number"
              value={execForm.timeout_seconds}
              onChange={(e) => setExecForm({ ...execForm, timeout_seconds: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400">Max Debug Retries</label>
            <input
              type="number"
              min={0}
              max={5}
              value={execForm.max_debug_retries}
              onChange={(e) => setExecForm({ ...execForm, max_debug_retries: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
          </div>
        </div>
        <button
          type="button"
          onClick={() => saveExecMutation.mutate(execForm)}
          className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          Save Execution Policy
        </button>
      </section>

      {/* GitHub Connections */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Github className="h-4 w-4 text-indigo-400" /> GitHub Connections
        </div>
        {(connectionsQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No GitHub accounts connected.</p>
        ) : (
          <div className="space-y-2">
            {connectionsQuery.data?.map((conn) => (
              <div
                key={conn.id}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950 px-4 py-3 text-xs"
              >
                <div>
                  <span className="font-semibold text-white">@{conn.github_login}</span>{" "}
                  <StatusBadge status={conn.status} className="ml-2" />
                </div>
                <div className="flex items-center gap-2">
                  {conn.status === "connected" ? (
                    <button
                      type="button"
                      onClick={() => setRevokeTargetId(conn.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-800 px-2.5 py-1 text-rose-300 hover:bg-rose-950/60"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Revoke
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => disconnectMutation.mutate({ id: conn.id, purge: true })}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-800 px-2.5 py-1 text-rose-300 hover:bg-rose-950/60"
                    >
                      <Trash2 className="h-3.5 w-3.5" /> Delete
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <ConfirmActionDialog
        open={Boolean(revokeTargetId)}
        title="Revoke GitHub Connection?"
        description="This immediately wipes the encrypted GitHub token from CodeMind. Repositories using this connection will require re-authorizing."
        confirmLabel="Revoke Token"
        onCancel={() => setRevokeTargetId(null)}
        onConfirm={() => {
          if (revokeTargetId) disconnectMutation.mutate({ id: revokeTargetId, purge: false });
          setRevokeTargetId(null);
        }}
      />
    </div>
  );
};
