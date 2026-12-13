import React from "react";
import { ArrowRight, GitPullRequest, Lock, ShieldCheck, Terminal, Workflow } from "lucide-react";
import { Link } from "react-router-dom";

export const LandingPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 font-mono text-sm font-bold text-white">
            CM
          </div>
          <span className="text-base font-semibold tracking-tight">CodeMind</span>
        </div>
        <div className="flex items-center gap-3">
          <Link to="/login" className="text-xs font-medium text-slate-300 hover:text-white">
            Sign in
          </Link>
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            Open Workspace <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 pb-20 pt-12">
        <div className="max-w-3xl">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-700/60 bg-indigo-950/50 px-3 py-1 text-xs font-medium text-indigo-300">
            <ShieldCheck className="h-3.5 w-3.5" /> Open-source-first • Human-supervised • Local LLM ready
          </span>
          <h1 className="mt-5 text-4xl font-bold tracking-tight text-white sm:text-5xl">
            From issue to verified pull request.
          </h1>
          <p className="mt-4 text-base leading-relaxed text-slate-300">
            CodeMind connects to your GitHub repositories, builds a commit-pinned index, drafts a
            file-level plan for your approval, implements changes on an isolated task branch, executes
            tests in a sandboxed runner, and prepares a pull request only after your explicit review.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-500"
            >
              Connect GitHub or Open Local Demo <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#workflow"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-5 py-3 text-sm font-medium text-slate-200 hover:bg-slate-800"
            >
              Inspect Workflow
            </a>
          </div>
        </div>

        <section id="workflow" className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              icon: Workflow,
              title: "1. Grounded Plan",
              body: "Repository Analyst pins the commit SHA and Planner maps impacted files and acceptance criteria before any write.",
            },
            {
              icon: Terminal,
              title: "2. Isolated Execution",
              body: "Changes apply only inside a per-task Git branch. Tests run inside a non-root container or explicitly labeled local runner.",
            },
            {
              icon: Lock,
              title: "3. Security & Review",
              body: "Static analysis and secret scanning inspect every diff. Critical/high findings block PR creation by default.",
            },
            {
              icon: GitPullRequest,
              title: "4. Approval-Gated PR",
              body: "Human approval is enforced before code writes and again before PR creation. Never pushes to default branch.",
            },
          ].map(({ icon: Icon, title, body }) => (
            <div key={title} className="rounded-2xl border border-slate-800/90 bg-slate-900/60 p-5">
              <Icon className="h-5 w-5 text-indigo-400" />
              <h2 className="mt-3 text-sm font-semibold text-white">{title}</h2>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{body}</p>
            </div>
          ))}
        </section>
      </main>
    </div>
  );
};
