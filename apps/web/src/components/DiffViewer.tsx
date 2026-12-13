import React, { useMemo, useState } from "react";
import { Check, Columns2, Copy, FileCode2, Rows3 } from "lucide-react";

interface DiffViewerProps {
  diffText: string;
  changedFiles: string[];
}

interface ParsedFileDiff {
  filename: string;
  lines: string[];
}

function splitDiffByFile(diffText: string): ParsedFileDiff[] {
  if (!diffText.trim()) return [];
  const chunks = diffText.split(/^diff --git /m).filter(Boolean);
  return chunks.map((chunk) => {
    const lines = ("diff --git " + chunk).split("\n");
    const headerMatch = lines[0]?.match(/a\/(.+?)\s+b\/(.+)/);
    const filename = headerMatch ? headerMatch[2] : "patch";
    return { filename, lines };
  });
}

export const DiffViewer: React.FC<DiffViewerProps> = ({ diffText, changedFiles }) => {
  const [mode, setMode] = useState<"unified" | "split">("unified");
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const handleCopyDiff = async () => {
    try {
      await navigator.clipboard.writeText(diffText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard denial in non-HTTPS contexts
    }
  };

  const fileDiffs = useMemo(() => splitDiffByFile(diffText), [diffText]);
  const visibleDiffs = selectedFile
    ? fileDiffs.filter((f) => f.filename === selectedFile)
    : fileDiffs;

  if (!diffText.trim()) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
        No Git diff has been generated yet for this task.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSelectedFile(null)}
            className={`rounded-md px-2.5 py-1 text-xs font-medium ${
              selectedFile === null
                ? "bg-indigo-600 text-white"
                : "bg-slate-800 text-slate-300 hover:bg-slate-700"
            }`}
          >
            All files ({changedFiles.length})
          </button>
          {changedFiles.map((file) => (
            <button
              key={file}
              type="button"
              onClick={() => setSelectedFile(file)}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-mono text-xs ${
                selectedFile === file
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              <FileCode2 className="h-3.5 w-3.5" />
              {file}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopyDiff}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy Diff"}
          </button>
          <div className="inline-flex rounded-lg border border-slate-700 bg-slate-950 p-0.5">
          <button
            type="button"
            onClick={() => setMode("unified")}
            className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs ${
              mode === "unified" ? "bg-slate-800 text-slate-100" : "text-slate-400"
            }`}
          >
            <Rows3 className="h-3.5 w-3.5" /> Unified
          </button>
          <button
            type="button"
            onClick={() => setMode("split")}
            className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs ${
              mode === "split" ? "bg-slate-800 text-slate-100" : "text-slate-400"
            }`}
          >
            <Columns2 className="h-3.5 w-3.5" /> Split
          </button>
        </div>
        </div>
      </div>

      {visibleDiffs.map((fileDiff) => (
        <div
          key={fileDiff.filename}
          className="overflow-hidden rounded-xl border border-slate-800 bg-slate-950"
        >
          <div className="border-b border-slate-800 bg-slate-900/90 px-4 py-2 font-mono text-xs font-semibold text-slate-200">
            {fileDiff.filename}
          </div>
          {mode === "unified" ? (
            <pre className="overflow-x-auto p-3 font-mono text-xs leading-5">
              {fileDiff.lines.map((line, i) => {
                const cls = line.startsWith("+") && !line.startsWith("+++")
                  ? "bg-emerald-950/50 text-emerald-300"
                  : line.startsWith("-") && !line.startsWith("---")
                    ? "bg-rose-950/50 text-rose-300"
                    : line.startsWith("@@")
                      ? "text-indigo-300"
                      : "text-slate-400";
                return (
                  <div key={i} className={`px-2 ${cls}`}>
                    {line || " "}
                  </div>
                );
              })}
            </pre>
          ) : (
            <div className="grid grid-cols-1 divide-y divide-slate-800 overflow-x-auto font-mono text-xs md:grid-cols-2 md:divide-x md:divide-y-0">
              <pre className="p-3 leading-5">
                {fileDiff.lines
                  .filter((l) => !l.startsWith("+") || l.startsWith("+++"))
                  .map((line, i) => (
                    <div
                      key={i}
                      className={`px-2 ${
                        line.startsWith("-") && !line.startsWith("---")
                          ? "bg-rose-950/50 text-rose-300"
                          : "text-slate-400"
                      }`}
                    >
                      {line || " "}
                    </div>
                  ))}
              </pre>
              <pre className="p-3 leading-5">
                {fileDiff.lines
                  .filter((l) => !l.startsWith("-") || l.startsWith("---"))
                  .map((line, i) => (
                    <div
                      key={i}
                      className={`px-2 ${
                        line.startsWith("+") && !line.startsWith("+++")
                          ? "bg-emerald-950/50 text-emerald-300"
                          : "text-slate-400"
                      }`}
                    >
                      {line || " "}
                    </div>
                  ))}
              </pre>
            </div>
          )}
        </div>
      ))}
    </div>
  );
};
