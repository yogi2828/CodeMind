import React from "react";
import Editor, { loader } from "@monaco-editor/react";
import * as monaco from "monaco-editor";
import editorWorker from "monaco-editor/editor/editor.worker.js?worker";
import jsonWorker from "monaco-editor/language/json/json.worker.js?worker";
import cssWorker from "monaco-editor/language/css/css.worker.js?worker";
import htmlWorker from "monaco-editor/language/html/html.worker.js?worker";
import tsWorker from "monaco-editor/language/typescript/ts.worker.js?worker";
import { useTheme } from "@/lib/theme";

const hasWorkerRuntime = typeof window !== "undefined" && typeof window.Worker !== "undefined";

if (hasWorkerRuntime && typeof self !== "undefined" && !self.MonacoEnvironment) {
  self.MonacoEnvironment = {
    getWorker(_: unknown, label: string) {
      if (label === "json") return new jsonWorker();
      if (label === "css" || label === "scss" || label === "less") return new cssWorker();
      if (label === "html" || label === "handlebars" || label === "razor") return new htmlWorker();
      if (label === "typescript" || label === "javascript") return new tsWorker();
      return new editorWorker();
    },
  };
  loader.config({ monaco });
}

function mapLanguage(lang: string, path: string): string {
  const lower = path.toLowerCase();
  if (lower.endsWith(".py")) return "python";
  if (lower.endsWith(".ts") || lower.endsWith(".tsx")) return "typescript";
  if (lower.endsWith(".js") || lower.endsWith(".jsx")) return "javascript";
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".md")) return "markdown";
  if (lower.endsWith(".yml") || lower.endsWith(".yaml")) return "yaml";
  if (lower.endsWith(".toml")) return "ini";
  if (lower.endsWith(".css")) return "css";
  if (lower.endsWith(".html")) return "html";
  if (lower.endsWith(".sh")) return "shell";
  return lang || "plaintext";
}

interface MonacoCodeEditorProps {
  path: string;
  language: string;
  value: string;
  onChange: (next: string) => void;
  readOnly?: boolean;
}

export const MonacoCodeEditor: React.FC<MonacoCodeEditorProps> = ({
  path,
  language,
  value,
  onChange,
  readOnly = false,
}) => {
  const { resolvedMode } = useTheme();
  const monacoLang = mapLanguage(language, path);

  if (!hasWorkerRuntime) {
    return (
      <textarea
        aria-label={`Code editor for ${path}`}
        value={value}
        readOnly={readOnly}
        onChange={(e) => onChange(e.target.value)}
        className="h-full min-h-[24rem] w-full resize-none bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100 focus:outline-none"
      />
    );
  }

  return (
    <Editor
      height="100%"
      path={path}
      language={monacoLang}
      value={value}
      theme={resolvedMode === "light" ? "vs" : "vs-dark"}
      onChange={(next) => onChange(next ?? "")}
      options={{
        readOnly,
        minimap: { enabled: true },
        fontSize: 13,
        lineHeight: 20,
        fontFamily: "JetBrains Mono, Consolas, ui-monospace, monospace",
        scrollBeyondLastLine: false,
        automaticLayout: true,
        tabSize: 4,
        renderWhitespace: "selection",
        smoothScrolling: true,
        padding: { top: 12, bottom: 12 },
      }}
    />
  );
};
