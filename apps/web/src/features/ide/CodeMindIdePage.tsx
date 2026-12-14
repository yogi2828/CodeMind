import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  Check,
  FileCode2,
  FolderOpen,
  Play,
  Rocket,
  Save,
  Search,
  Send,
  Sparkles,
  Terminal,
  Wand2,
  X,
} from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError } from "@/lib/api";
import type { IDEAssistantResult, IDERunResult } from "@/lib/types";
import { ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { StatusBadge } from "@/components/StatusBadge";

const MonacoCodeEditor = React.lazy(() =>
  import("@/components/MonacoCodeEditor").then((m) => ({ default: m.MonacoCodeEditor }))
);

interface OpenTab {
  path: string;
  language: string;
  content: string;
  savedContent: string;
}

interface CopilotTurn {
  id: string;
  userPrompt: string;
  mode: "edit" | "explain" | "fix" | "tests";
  result?: IDEAssistantResult;
  error?: string;
  applied?: boolean;
}

export const CodeMindIdePage: React.FC = () => {
  const { id = "" } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const repoQuery = useQuery({ queryKey: ["repo", id], queryFn: () => api.getRepo(id) });
  const filesQuery = useQuery({ queryKey: ["repoFiles", id], queryFn: () => api.listRepoFiles(id) });
  const aiSettingsQuery = useQuery({ queryKey: ["aiSettings"], queryFn: api.getAISettings });

  const [fileFilter, setFileFilter] = useState("");
  const [openTabs, setOpenTabs] = useState<OpenTab[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [runResult, setRunResult] = useState<IDERunResult | null>(null);

  const [copilotOpen, setCopilotOpen] = useState(true);
  const [copilotMode, setCopilotMode] = useState<"edit" | "fix" | "tests" | "explain">("edit");
  const [copilotPrompt, setCopilotPrompt] = useState("");
  const [copilotHistory, setCopilotHistory] = useState<CopilotTurn[]>([]);

  const files = useMemo(() => filesQuery.data?.items ?? [], [filesQuery.data?.items]);
  const filteredFiles = useMemo(() => {
    const q = fileFilter.trim().toLowerCase();
    return q ? files.filter((f) => f.path.toLowerCase().includes(q)) : files;
  }, [files, fileFilter]);

  const activeTab = useMemo(
    () => openTabs.find((t) => t.path === activePath) ?? null,
    [openTabs, activePath]
  );

  const openFile = useCallback(
    async (path: string) => {
      setErrorBanner(null);
      const existing = openTabs.find((t) => t.path === path);
      if (existing) {
        setActivePath(path);
        return;
      }
      try {
        const preview = await api.previewFile(id, path);
        setOpenTabs((prev) => {
          if (prev.some((t) => t.path === path)) return prev;
          return [
            ...prev,
            {
              path: preview.path,
              language: preview.language,
              content: preview.content,
              savedContent: preview.content,
            },
          ];
        });
        setActivePath(preview.path);
      } catch (err) {
        setErrorBanner(err instanceof ApiError ? err.message : `Could not open ${path}`);
      }
    },
    [id, openTabs]
  );

  // Auto-open requested file or default entry source file once loaded
  useEffect(() => {
    if (files.length === 0 || openTabs.length > 0) return;
    const requested = searchParams.get("file");
    const preferred =
      (requested && files.find((f) => f.path === requested)?.path) ||
      files.find((f) => f.path.startsWith("src/") && f.language !== "markdown")?.path ||
      files.find((f) => f.language !== "markdown")?.path ||
      files[0]?.path;
    if (preferred) {
      void openFile(preferred);
    }
  }, [files, openTabs.length, searchParams, openFile]);

  const saveMutation = useMutation({
    mutationFn: ({ path, content }: { path: string; content: string }) =>
      api.saveIdeFile(id, { path, content }),
    onSuccess: (res) => {
      setOpenTabs((prev) =>
        prev.map((t) => (t.path === res.path ? { ...t, savedContent: t.content } : t))
      );
      setErrorBanner(null);
      setStatusBanner(`Saved ${res.path} (${res.size_bytes} bytes • sha256:${res.content_hash.slice(0, 8)})`);
      queryClient.invalidateQueries({ queryKey: ["repoFiles", id] });
      queryClient.invalidateQueries({ queryKey: ["repoIndex", id] });
    },
    onError: (err) => setErrorBanner(err instanceof ApiError ? err.message : "Failed to save file."),
  });

  const runMutation = useMutation({
    mutationFn: (payload: { mode: "test_suite" | "python_file"; file_path?: string }) =>
      api.runIdeCommand(id, payload),
    onSuccess: (res) => {
      setErrorBanner(null);
      setRunResult(res);
    },
    onError: (err) => setErrorBanner(err instanceof ApiError ? err.message : "Execution failed."),
  });

  const copilotMutation = useMutation({
    mutationFn: (payload: {
      prompt: string;
      mode: "edit" | "fix" | "tests" | "explain";
      active_file_path?: string;
      active_file_content?: string;
    }) => api.askIdeAssistant(id, payload),
  });

  const automateTaskMutation = useMutation({
    mutationFn: (payload: { title: string; prompt: string }) =>
      api.createTask({
        repository_id: id,
        title: payload.title,
        prompt: payload.prompt,
        base_branch: repoQuery.data?.default_branch || "main",
        auto_start: true,
      }),
    onSuccess: (task) => navigate(`/tasks/${task.id}`),
    onError: (err) => setErrorBanner(err instanceof ApiError ? err.message : "Could not launch task."),
  });

  // Ctrl+S / Cmd+S shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (activeTab && activeTab.content !== activeTab.savedContent) {
          saveMutation.mutate({ path: activeTab.path, content: activeTab.content });
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTab, saveMutation]);

  const handleCloseTab = (path: string) => {
    setOpenTabs((prev) => {
      const next = prev.filter((t) => t.path !== path);
      if (activePath === path) {
        setActivePath(next[next.length - 1]?.path ?? null);
      }
      return next;
    });
  };

  const handleAskCopilot = async (promptOverride?: string) => {
    const cleanPrompt = (promptOverride ?? copilotPrompt).trim();
    if (!cleanPrompt) return;
    const turnId = `turn-${Date.now()}`;
    setCopilotPrompt("");
    setCopilotHistory((prev) => [...prev, { id: turnId, userPrompt: cleanPrompt, mode: copilotMode }]);

    try {
      const result = await copilotMutation.mutateAsync({
        prompt: cleanPrompt,
        mode: copilotMode,
        active_file_path: activeTab?.path,
        active_file_content: activeTab?.content,
      });
      setCopilotHistory((prev) => prev.map((t) => (t.id === turnId ? { ...t, result } : t)));
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "AI Copilot request failed.";
      setCopilotHistory((prev) => prev.map((t) => (t.id === turnId ? { ...t, error: msg } : t)));
    }
  };

  const applyProposal = async (turnId: string, res: IDEAssistantResult, saveAndTest = false) => {
    if (!res.proposed_content) return;
    const targetPath = res.target_file || activeTab?.path;
    if (!targetPath) return;

    setOpenTabs((prev) => {
      const exists = prev.some((t) => t.path === targetPath);
      if (exists) {
        return prev.map((t) => (t.path === targetPath ? { ...t, content: res.proposed_content! } : t));
      }
      return [
        ...prev,
        {
          path: targetPath,
          language: targetPath.endsWith(".py") ? "python" : "plaintext",
          content: res.proposed_content!,
          savedContent: "",
        },
      ];
    });
    setActivePath(targetPath);
    setCopilotHistory((prev) => prev.map((t) => (t.id === turnId ? { ...t, applied: true } : t)));
    setStatusBanner(`Applied AI edit to ${targetPath} inside editor buffer.`);

    if (saveAndTest) {
      await saveMutation.mutateAsync({ path: targetPath, content: res.proposed_content });
      await runMutation.mutateAsync({ mode: "test_suite" });
    }
  };

  if (repoQuery.isLoading) return <LoadingState label="Loading CodeMind Studio IDE..." />;
  if (repoQuery.isError || !repoQuery.data) return <ErrorState message="Repository not found." />;

  const repo = repoQuery.data;
  const activeDirty = Boolean(activeTab && activeTab.content !== activeTab.savedContent);
  const canRunPython = Boolean(activeTab && activeTab.path.toLowerCase().endsWith(".py"));

  return (
    <div className="space-y-3">
      {/* Top VS Code Studio Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/80 px-4 py-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <Link
            to={`/repositories/${repo.id}`}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-slate-300 hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Repo Details
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-semibold text-white">CodeMind Studio IDE</span>
              <span className="font-mono text-indigo-300">{repo.full_name}</span>
              <span className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                {repo.default_branch}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!activeTab || !activeDirty || saveMutation.isPending}
            onClick={() => activeTab && saveMutation.mutate({ path: activeTab.path, content: activeTab.content })}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-45"
          >
            <Save className="h-3.5 w-3.5 text-indigo-400" />
            {saveMutation.isPending ? "Saving..." : activeDirty ? "Save (Ctrl+S)" : "Saved"}
          </button>
          <button
            type="button"
            disabled={!canRunPython || runMutation.isPending}
            onClick={() => activeTab && runMutation.mutate({ mode: "python_file", file_path: activeTab.path })}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-45"
          >
            <Play className="h-3.5 w-3.5 text-emerald-400" /> Run File
          </button>
          <button
            type="button"
            disabled={runMutation.isPending}
            onClick={() => runMutation.mutate({ mode: "test_suite" })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Terminal className="h-3.5 w-3.5" />
            {runMutation.isPending ? "Running..." : "Run Tests"}
          </button>
          <button
            type="button"
            onClick={() => setCopilotOpen((o) => !o)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-medium ${
              copilotOpen
                ? "border-indigo-500/60 bg-indigo-600/20 text-indigo-200"
                : "border-slate-700 bg-slate-950 text-slate-300"
            }`}
          >
            <Bot className="h-3.5 w-3.5" /> AI Bot
          </button>
        </div>
      </div>

      {statusBanner ? (
        <div className="flex items-center justify-between rounded-xl border border-emerald-800/60 bg-emerald-950/30 px-3.5 py-2 text-xs text-emerald-200">
          <span>{statusBanner}</span>
          <button type="button" onClick={() => setStatusBanner(null)} className="opacity-70 hover:opacity-100">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}
      {errorBanner ? (
        <div role="alert" className="flex items-center justify-between rounded-xl border border-rose-800 bg-rose-950/40 px-3.5 py-2 text-xs text-rose-200">
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner(null)} className="opacity-70 hover:opacity-100">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ) : null}

      {/* Main 3-Pane VS Code Workbench */}
      <div className="grid gap-3 lg:grid-cols-12">
        {/* Explorer Rail */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-3 text-xs lg:col-span-2 flex flex-col max-h-[640px]">
          <div className="mb-2 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-slate-400">
            <FolderOpen className="h-3.5 w-3.5 text-indigo-400" /> Explorer
          </div>
          <div className="relative mb-2">
            <Search className="pointer-events-none absolute left-2 top-2 h-3 w-3 text-slate-500" />
            <input
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
              placeholder="Filter files..."
              className="w-full rounded-lg border border-slate-800 bg-slate-950 py-1 pl-7 pr-2 text-[11px] text-slate-200 focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div className="flex-1 space-y-0.5 overflow-y-auto pr-1">
            {filteredFiles.map((f) => {
              const tabMatch = openTabs.find((t) => t.path === f.path);
              const dirty = Boolean(tabMatch && tabMatch.content !== tabMatch.savedContent);
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => void openFile(f.path)}
                  className={`flex w-full items-center justify-between gap-1.5 rounded-md px-2 py-1.5 text-left font-mono text-[11px] ${
                    activePath === f.path
                      ? "bg-indigo-600/20 font-semibold text-indigo-300"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-1.5">
                    <FileCode2 className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span className="truncate">{f.path}</span>
                  </span>
                  {dirty ? <span className="h-2 w-2 shrink-0 rounded-full bg-amber-400" title="Unsaved edits" /> : null}
                </button>
              );
            })}
          </div>
        </div>

        {/* Center Editor + Bottom Output Terminal */}
        <div className={`flex flex-col gap-3 ${copilotOpen ? "lg:col-span-6" : "lg:col-span-10"}`}>
          <div className="flex flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/70">
            {/* Multi-tab bar */}
            <div className="flex items-center gap-1 overflow-x-auto border-b border-slate-800 bg-slate-950/60 px-2 py-1.5">
              {openTabs.length === 0 ? (
                <span className="px-2 py-1 text-[11px] text-slate-400">Select a file from Explorer</span>
              ) : (
                openTabs.map((t) => {
                  const dirty = t.content !== t.savedContent;
                  const active = t.path === activePath;
                  return (
                    <div
                      key={t.path}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 font-mono text-[11px] ${
                        active
                          ? "border border-indigo-500/40 bg-indigo-600/20 text-indigo-200"
                          : "text-slate-400 hover:bg-slate-800 hover:text-slate-200"
                      }`}
                    >
                      <button type="button" onClick={() => setActivePath(t.path)} className="flex items-center gap-1">
                        <span>{t.path.split("/").pop()}</span>
                        {dirty ? <span className="text-amber-400">●</span> : null}
                      </button>
                      <button
                        type="button"
                        aria-label={`Close ${t.path}`}
                        onClick={() => handleCloseTab(t.path)}
                        className="opacity-65 hover:opacity-100"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>

            {/* Monaco Editor Container */}
            <div className="h-[400px] w-full">
              {activeTab ? (
                <React.Suspense fallback={<LoadingState label="Initializing VS Code Monaco Editor..." />}>
                  <MonacoCodeEditor
                    path={activeTab.path}
                    language={activeTab.language}
                    value={activeTab.content}
                    onChange={(next) =>
                      setOpenTabs((prev) =>
                        prev.map((t) => (t.path === activeTab.path ? { ...t, content: next } : t))
                      )
                    }
                  />
                </React.Suspense>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-slate-400">
                  Choose any file in the repository Explorer to edit in VS Code Monaco Editor.
                </div>
              )}
            </div>
          </div>

          {/* Integrated Sandbox Runner & Terminal */}
          <div className="rounded-2xl border border-slate-800 bg-slate-950 p-3.5 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-semibold text-slate-200">
                <Terminal className="h-3.5 w-3.5 text-emerald-400" /> Integrated Runner & Terminal
              </span>
              {runResult ? (
                <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                  <StatusBadge status={runResult.status === "completed" ? "passed" : runResult.status} />
                  {runResult.exit_code !== null ? (
                    <span className="text-slate-400">exit {runResult.exit_code}</span>
                  ) : null}
                  <span className="text-slate-400">{runResult.duration_ms}ms</span>
                  <span className="rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-300">
                    {runResult.unsafe ? `${runResult.provider_name} (local unsafe)` : runResult.provider_name}
                  </span>
                </div>
              ) : (
                <span className="text-[11px] text-slate-500">Click Run File or Run Tests to execute</span>
              )}
            </div>

            <pre className="max-h-44 overflow-auto whitespace-pre-wrap rounded-xl border border-slate-800 bg-slate-900/60 p-3 font-mono text-[11px] leading-5 text-slate-200">
              {runResult
                ? `$ ${runResult.command.join(" ") || "runner"}\n${runResult.stdout || ""}${
                    runResult.stderr ? `\n[stderr]\n${runResult.stderr}` : ""
                  }`
                : "$ Ready. Edits execute safely inside CodeMind's configured SandboxProvider."}
            </pre>
          </div>
        </div>

        {/* Antigravity-Style AI Copilot Panel */}
        {copilotOpen ? (
          <div className="flex max-h-[640px] flex-col rounded-2xl border border-slate-800 bg-slate-900/75 p-3.5 text-xs lg:col-span-4 space-y-3">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2.5">
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white">
                  <Sparkles className="h-4 w-4" />
                </span>
                <div>
                  <p className="font-semibold text-white">CodeMind AI Bot</p>
                  <p className="font-mono text-[10px] text-indigo-300">
                    {aiSettingsQuery.data?.provider || "ollama"} / {aiSettingsQuery.data?.model_name || "codemind-engineer"}
                  </p>
                </div>
              </div>
              <span className="rounded-full border border-indigo-500/40 bg-indigo-500/15 px-2 py-0.5 text-[10px] font-medium text-indigo-300">
                Own LLM
              </span>
            </div>

            {/* Mode Selector */}
            <div className="grid grid-cols-4 gap-1 rounded-xl border border-slate-800 bg-slate-950 p-1">
              {(
                [
                  { id: "edit", label: "Edit" },
                  { id: "fix", label: "Fix" },
                  { id: "tests", label: "Tests" },
                  { id: "explain", label: "Explain" },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setCopilotMode(m.id)}
                  className={`rounded-lg py-1 text-[11px] font-medium ${
                    copilotMode === m.id ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {/* Quick Prompt Chips */}
            <div className="flex flex-wrap gap-1.5">
              {[
                "Add unit tests for edge cases",
                "Refactor with type hints & docstrings",
                "Explain how this file works",
              ].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  disabled={copilotMutation.isPending}
                  onClick={() => void handleAskCopilot(preset)}
                  className="rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-[10px] text-slate-300 hover:border-indigo-500/50 hover:text-indigo-200"
                >
                  {preset}
                </button>
              ))}
            </div>

            {/* Copilot Conversation Stream */}
            <div className="flex-1 space-y-2.5 overflow-y-auto pr-1">
              {copilotHistory.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/60 p-4 text-center text-[11px] text-slate-400">
                  Ask CodeMind AI Bot to edit code, generate tests, fix bugs, or automate a full Pull Request
                  pipeline using your active file context.
                </div>
              ) : (
                copilotHistory.map((turn) => (
                  <div key={turn.id} className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/80 p-3">
                    <p className="font-medium text-indigo-200">You: {turn.userPrompt}</p>
                    {!turn.result && !turn.error ? (
                      <p className="text-[11px] text-slate-400">Thinking with local model...</p>
                    ) : null}
                    {turn.error ? <p className="text-[11px] text-rose-300">{turn.error}</p> : null}
                    {turn.result ? (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between text-[10px] text-slate-400">
                          <span className="font-semibold text-emerald-300">{turn.result.summary}</span>
                          <span>{turn.result.latency_ms}ms</span>
                        </div>
                        <p className="whitespace-pre-wrap text-[11px] leading-relaxed text-slate-300">
                          {turn.result.explanation}
                        </p>
                        {turn.result.proposed_content ? (
                          <div className="space-y-1.5 rounded-lg border border-slate-800 bg-slate-900/70 p-2">
                            <p className="font-mono text-[10px] text-indigo-300">
                              Proposed edit → {turn.result.target_file || activeTab?.path}
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              <button
                                type="button"
                                onClick={() => void applyProposal(turn.id, turn.result!, false)}
                                className="inline-flex items-center gap-1 rounded-md border border-indigo-500/50 bg-indigo-600/20 px-2 py-1 text-[11px] font-semibold text-indigo-200 hover:bg-indigo-600/35"
                              >
                                {turn.applied ? <Check className="h-3 w-3" /> : <Wand2 className="h-3 w-3" />}
                                {turn.applied ? "Applied" : "Apply to Editor"}
                              </button>
                              <button
                                type="button"
                                onClick={() => void applyProposal(turn.id, turn.result!, true)}
                                className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-emerald-500"
                              >
                                <Play className="h-3 w-3" /> Apply, Save & Run Tests
                              </button>
                            </div>
                          </div>
                        ) : null}
                        <button
                          type="button"
                          disabled={automateTaskMutation.isPending}
                          onClick={() =>
                            automateTaskMutation.mutate({
                              title: turn.result!.summary.slice(0, 80) || turn.userPrompt.slice(0, 80),
                              prompt: turn.result!.automate_task_prompt || turn.userPrompt,
                            })
                          }
                          className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] font-medium text-slate-200 hover:bg-slate-800"
                        >
                          <Rocket className="h-3.5 w-3.5 text-indigo-400" />
                          Automate Full Pipeline & PR →
                        </button>
                      </div>
                    ) : null}
                  </div>
                ))
              )}
            </div>

            {/* Prompt Composer */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void handleAskCopilot();
              }}
              className="flex gap-1.5 border-t border-slate-800 pt-2.5"
            >
              <input
                value={copilotPrompt}
                onChange={(e) => setCopilotPrompt(e.target.value)}
                placeholder="Ask CodeMind Bot to automate code..."
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={copilotMutation.isPending || !copilotPrompt.trim()}
                aria-label="Send to AI Bot"
                className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
          </div>
        ) : null}
      </div>
    </div>
  );
};
