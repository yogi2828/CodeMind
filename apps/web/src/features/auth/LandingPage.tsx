import React from "react";
import {
  ArrowRight,
  Code2,
  GitPullRequest,
  Lock,
  Palette,
  ShieldCheck,
  Terminal,
  Workflow,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useTheme } from "@/lib/theme";

export const LandingPage: React.FC = () => {
  const { theme, resolvedMode, cycleTheme, currentMeta } = useTheme();

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 font-mono text-sm font-bold text-white shadow-sm">
            CM
          </div>
          <div>
            <span className="text-base font-semibold tracking-tight">CodeMind</span>
            <p className="text-[11px] text-slate-400">Open-Source AI Engineering Studio</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={cycleTheme}
            aria-label="Cycle theme"
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            <Palette className="h-3.5 w-3.5 text-indigo-400" />
            <span>{theme === "system" ? `System (${resolvedMode})` : currentMeta.name}</span>
          </button>
          <Link to="/login" className="text-xs font-medium text-slate-300 hover:text-indigo-300">
            Sign in
          </Link>
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 rounded-full bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            Open Workspace <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 pb-20 pt-10">
        <div className="max-w-3xl">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-700/40 bg-indigo-950/50 px-3.5 py-1 text-xs font-medium text-indigo-300">
            <ShieldCheck className="h-3.5 w-3.5" /> Custom Ollama LLM (codemind-engineer) • VS Code IDE • Sandbox Runner
          </span>
          <h1 className="mt-5 text-4xl font-bold tracking-tight text-white sm:text-5xl">
            From issue to verified pull request.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-300">
            CodeMind connects to GitHub repositories, builds a commit-pinned AST index and vector architecture
            flowchart, lets you edit and run code in a built-in VS Code Monaco IDE with an Antigravity-style AI
            Copilot, executes tests inside an isolated sandbox, and opens Draft PRs only after human approval.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-full bg-indigo-600 px-6 py-3 text-sm font-semibold text-white hover:bg-indigo-500"
            >
              Connect GitHub or Open Local Demo <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#workflow"
              className="inline-flex items-center gap-2 rounded-full border border-slate-800 bg-slate-900 px-6 py-3 text-sm font-medium text-slate-200 hover:bg-slate-800"
            >
              Inspect Platform
            </a>
          </div>
        </div>

        <section id="workflow" className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              icon: Workflow,
              title: "1. Grounded Plan & Flow",
              body: "Commit-pinned indexing, studio SVG architecture flowcharts (PDF/PNG/SVG/Mermaid), and Plan Approval before edits.",
            },
            {
              icon: Code2,
              title: "2. VS Code IDE & AI Bot",
              body: "Built-in Monaco Editor with Explorer, multi-tabs, live Sandbox Terminal, and Copilot powered by our own Ollama LLM.",
            },
            {
              icon: Terminal,
              title: "3. Sandboxed Execution",
              body: "Runs tests inside rootless Podman/Docker (--network=none) or explicitly badged local sandbox with Bandit security scans.",
            },
            {
              icon: GitPullRequest,
              title: "4. Approval-Gated PR",
              body: "Human approval required before code writes and again before Draft PR creation. Never pushes to main automatically.",
            },
          ].map(({ icon: Icon, title, body }) => (
            <div key={title} className="rounded-2xl border border-slate-800/90 bg-slate-900/60 p-5">
              <Icon className="h-5 w-5 text-indigo-400" />
              <h2 className="mt-3 text-sm font-semibold text-white">{title}</h2>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{body}</p>
            </div>
          ))}
        </section>

        <footer className="mt-16 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-6 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <Lock className="h-3.5 w-3.5 text-indigo-400" /> Zero mandatory paid APIs • Google Material System Theme
          </span>
          <span>Developed by Yogendra Karri</span>
        </footer>
      </main>
    </div>
  );
};
