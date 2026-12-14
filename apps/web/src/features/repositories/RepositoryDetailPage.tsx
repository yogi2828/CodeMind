import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Code2, FileCode2, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { ConfirmActionDialog } from "@/components/ConfirmActionDialog";
import { ErrorState, LoadingState } from "@/components/EmptyAndErrorStates";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { RepositoryFlowDiagram } from "@/components/RepositoryFlowDiagram";
import { StatusBadge } from "@/components/StatusBadge";

export const RepositoryDetailPage: React.FC = () => {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"overview" | "files" | "architecture" | "index">("overview");
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [rawPreview, setRawPreview] = useState(false);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);

  const repoQuery = useQuery({ queryKey: ["repo", id], queryFn: () => api.getRepo(id) });
  const indexQuery = useQuery({ queryKey: ["repoIndex", id], queryFn: () => api.getIndexStatus(id) });
  const filesQuery = useQuery({ queryKey: ["repoFiles", id], queryFn: () => api.listRepoFiles(id) });
  const flowQuery = useQuery({
    queryKey: ["repoArchitecture", id],
    queryFn: () => api.getRepoArchitecture(id),
    enabled: tab === "architecture",
  });
  const generateFlowMutation = useMutation({
    mutationFn: () => api.generateRepoArchitecture(id),
    onSuccess: (updated) => {
      queryClient.setQueryData(["repoArchitecture", id], updated);
    },
  });
  const previewQuery = useQuery({
    queryKey: ["repoPreview", id, selectedPath],
    queryFn: () => api.previewFile(id, selectedPath!),
    enabled: Boolean(selectedPath),
  });
  const searchQuery = useQuery({
    queryKey: ["repoSearch", id, searchTerm],
    queryFn: () => api.searchRepo(id, searchTerm),
    enabled: searchTerm.trim().length >= 2,
  });

  const reindexMutation = useMutation({
    mutationFn: () => api.indexRepo(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["repo", id] });
      queryClient.invalidateQueries({ queryKey: ["repoIndex", id] });
      queryClient.invalidateQueries({ queryKey: ["repoFiles", id] });
    },
  });

  const deleteRepoMutation = useMutation({
    mutationFn: () => api.deleteRepo(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["repositories"] });
      navigate("/repositories");
    },
  });

  if (repoQuery.isLoading) return <LoadingState label="Loading repository details..." />;
  if (repoQuery.isError || !repoQuery.data) return <ErrorState message="Repository not found." />;

  const repo = repoQuery.data;
  const idx = indexQuery.data;
  const files = filesQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-semibold text-white">{repo.full_name}</h1>
            <StatusBadge status={repo.index_status} />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Default branch: <code className="text-slate-300">{repo.default_branch}</code> • Pinned
            SHA: <code className="text-slate-300">{idx?.commit_sha.slice(0, 10) || "unindexed"}</code>
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => reindexMutation.mutate()}
            disabled={reindexMutation.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-white hover:bg-slate-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${reindexMutation.isPending ? "animate-spin" : ""}`} />
            Re-index
          </button>
          <Link
            to={`/repositories/${repo.id}/ide`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-500/50 bg-indigo-600/20 px-3.5 py-2 text-xs font-semibold text-indigo-200 hover:bg-indigo-600/35"
          >
            <Code2 className="h-4 w-4" /> Open in VS Code IDE
          </Link>
          <Link
            to={`/tasks/new?repo=${repo.id}`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" /> New Task
          </Link>
          <button
            type="button"
            onClick={() => setConfirmDeleteOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-800 bg-rose-950/40 px-3 py-2 text-xs font-medium text-rose-200 hover:bg-rose-900/50"
          >
            <Trash2 className="h-3.5 w-3.5" /> Delete
          </button>
        </div>
      </div>

      <ConfirmActionDialog
        open={confirmDeleteOpen}
        title={`Delete ${repo.full_name}?`}
        description="Removes this repository connection, its indexed metadata, local cache, and associated tasks from CodeMind."
        confirmLabel="Delete Repository"
        onCancel={() => setConfirmDeleteOpen(false)}
        onConfirm={() => {
          setConfirmDeleteOpen(false);
          deleteRepoMutation.mutate();
        }}
      />

      <div className="flex gap-1 border-b border-slate-800">
        {(["overview", "files", "architecture", "index"] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`border-b-2 px-4 py-2 text-xs font-medium capitalize ${
              tab === t
                ? "border-indigo-500 text-indigo-300"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <h2 className="text-sm font-semibold text-white">Languages & Manifests</h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {Object.entries(idx?.summary.languages ?? {}).map(([lang, count]) => (
                <span
                  key={lang}
                  className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200"
                >
                  {lang}: {count}
                </span>
              ))}
            </div>
            <p className="mt-4 text-xs text-slate-400">
              Manifests:{" "}
              <span className="font-mono text-slate-200">
                {(idx?.summary.manifests ?? []).join(", ") || "None detected"}
              </span>
            </p>
            <p className="mt-2 text-xs text-slate-400">
              Detected test commands:{" "}
              <span className="font-mono text-emerald-300">
                {(idx?.summary.test_commands ?? []).join(", ") || "None detected"}
              </span>
            </p>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <h2 className="mb-3 text-sm font-semibold text-white">Repository README</h2>
            {idx?.summary.readme_excerpt ? (
              <div className="max-h-72 overflow-y-auto pr-1">
                <MarkdownRenderer content={idx.summary.readme_excerpt} />
              </div>
            ) : (
              <p className="text-xs text-slate-400">No README found.</p>
            )}
          </div>
        </div>
      )}

      {tab === "files" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search code..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-white focus:border-indigo-500 focus:outline-none"
              />
            </div>
            {searchTerm.trim().length >= 2 && searchQuery.data ? (
              <div className="space-y-1">
                <p className="text-[11px] font-semibold text-slate-400">
                  Search hits ({searchQuery.data.length})
                </p>
                {searchQuery.data.map((hit, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setSelectedPath(hit.path)}
                    className="block w-full rounded-md bg-slate-950/70 p-2 text-left text-[11px] hover:bg-slate-800"
                  >
                    <span className="font-mono text-indigo-300">
                      {hit.path}:{hit.line}
                    </span>
                    <p className="truncate font-mono text-slate-400">{hit.text}</p>
                  </button>
                ))}
              </div>
            ) : null}
            <div className="max-h-96 space-y-1 overflow-y-auto">
              {files.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setSelectedPath(f.path)}
                  className={`flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left font-mono text-xs ${
                    selectedPath === f.path
                      ? "bg-indigo-600/20 text-indigo-300"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <span className="flex items-center gap-1.5 truncate">
                    <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                    {f.path}
                  </span>
                  <span className="text-[10px] text-slate-500">{f.symbols.length} sym</span>
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 lg:col-span-2">
            {!selectedPath ? (
              <p className="text-xs text-slate-400">Select a file on the left to inspect its contents safely.</p>
            ) : previewQuery.isLoading ? (
              <LoadingState label="Loading file preview..." />
            ) : previewQuery.data ? (
              <div>
                <div className="mb-3 flex items-center justify-between border-b border-slate-800 pb-2 text-xs">
                  <span className="font-mono font-semibold text-white">{previewQuery.data.path}</span>
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/repositories/${repo.id}/ide?file=${encodeURIComponent(previewQuery.data.path)}`}
                      className="inline-flex items-center gap-1 rounded border border-indigo-500/50 bg-indigo-600/20 px-2 py-0.5 text-[11px] font-medium text-indigo-200 hover:bg-indigo-600/35"
                    >
                      <Code2 className="h-3 w-3" /> Edit in IDE
                    </Link>
                    {previewQuery.data.path.toLowerCase().endsWith(".md") ? (
                      <button
                        type="button"
                        onClick={() => setRawPreview((r) => !r)}
                        className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-800"
                      >
                        {rawPreview ? "Formatted View" : "Raw Source"}
                      </button>
                    ) : null}
                    <span className="font-mono text-[11px] text-slate-400">
                      sha256: {previewQuery.data.content_hash.slice(0, 12)}
                    </span>
                  </div>
                </div>
                {previewQuery.data.path.toLowerCase().endsWith(".md") && !rawPreview ? (
                  <div className="max-h-[28rem] overflow-auto pr-1">
                    <MarkdownRenderer content={previewQuery.data.content} />
                  </div>
                ) : (
                  <pre className="max-h-[28rem] overflow-auto font-mono text-xs leading-5 text-slate-200">
                    {previewQuery.data.content}
                  </pre>
                )}
              </div>
            ) : (
              <ErrorState message="Could not preview this file." />
            )}
          </div>
        </div>
      )}

      {tab === "architecture" && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 text-xs flex flex-wrap gap-6">
            <div>
              <span className="text-slate-400">Top directories:</span>{" "}
              <span className="font-mono text-slate-200">
                {(idx?.summary.key_directories ?? []).join(", ") || "Root only"}
              </span>
            </div>
            <div>
              <span className="text-slate-400">Entry points:</span>{" "}
              <span className="font-mono text-slate-200">
                {(idx?.summary.entry_points ?? []).join(", ") || "None detected"}
              </span>
            </div>
          </div>
          {flowQuery.isLoading ? (
            <LoadingState label="Generating AST & import flow diagram..." />
          ) : flowQuery.isError || !flowQuery.data ? (
            <ErrorState
              message="Could not generate repository flow diagram."
              onRetry={() => flowQuery.refetch()}
            />
          ) : (
            <RepositoryFlowDiagram
              flow={flowQuery.data}
              onGenerateAi={() => generateFlowMutation.mutate()}
              isGeneratingAi={generateFlowMutation.isPending}
              aiError={
                generateFlowMutation.isError
                  ? (generateFlowMutation.error as Error)?.message || "AI flow generation failed."
                  : null
              }
              onInspectFile={(path) => {
                setSelectedPath(path);
                setTab("files");
              }}
            />
          )}
        </div>
      )}

      {tab === "index" && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 text-xs space-y-2">
          <p>
            Indexed files: <strong className="text-white">{idx?.file_count ?? 0}</strong>
          </p>
          <p>
            Excluded files (secrets, binaries, oversized, ignores):{" "}
            <strong className="text-amber-300">{idx?.summary.excluded_count ?? 0}</strong>
          </p>
          <p>
            Commit SHA: <code className="text-slate-200">{idx?.commit_sha ?? "N/A"}</code>
          </p>
        </div>
      )}
    </div>
  );
};
