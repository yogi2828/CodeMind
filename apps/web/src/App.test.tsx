import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LandingPage } from "./features/auth/LandingPage";
import { StatusBadge } from "./components/StatusBadge";
import { DiffViewer } from "./components/DiffViewer";
import { MarkdownRenderer } from "./components/MarkdownRenderer";
import { RepositoryFlowDiagram } from "./components/RepositoryFlowDiagram";
import { StageTimeline } from "./components/StageTimeline";
import { ToolTimeline } from "./components/ToolTimeline";
import { ThemeProvider, useTheme } from "./lib/theme";

function ThemeHarness() {
  const { theme, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="active-theme">{theme}</span>
      <button type="button" onClick={() => setTheme("google-light")}>
        Switch Google Light
      </button>
    </div>
  );
}

describe("CodeMind Web Components", () => {
  it("renders landing page headline and security principles", () => {
    render(
      <ThemeProvider>
        <MemoryRouter>
          <LandingPage />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getByText(/From issue to verified pull request/i)).toBeInTheDocument();
    expect(screen.getByText(/4. Approval-Gated PR/i)).toBeInTheDocument();
  });

  it("renders status badge with readable label", () => {
    render(<StatusBadge status="awaiting_plan_approval" />);
    expect(screen.getByText(/awaiting plan approval/i)).toBeInTheDocument();
  });

  it("renders unified and split diff viewer", () => {
    const sampleDiff =
      "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n@@ -1 +1,2 @@\n print(1)\n+print(2)";
    render(<DiffViewer diffText={sampleDiff} changedFiles={["app.py"]} />);
    expect(screen.getAllByText("app.py").length).toBeGreaterThan(0);
    expect(screen.getByText("+print(2)")).toBeInTheDocument();
  });

  it("switches and persists Google System and Light UI themes", () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>
    );
    expect(screen.getByTestId("active-theme")).toHaveTextContent("system");
    fireEvent.click(screen.getByText("Switch Google Light"));
    expect(screen.getByTestId("active-theme")).toHaveTextContent("google-light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("google-light");
  });

  it("renders studio repository flow diagram and switches to Mermaid source", () => {
    render(
      <RepositoryFlowDiagram
        flow={{
          repository_id: "r1",
          full_name: "demo/repo",
          commit_sha: "abcdef123456",
          title: "AI System Flow",
          summary: "Core engine tested by pytest.",
          generation_mode: "ai_synthesized",
          ai_model: "gemini-2.5-flash",
          node_count: 2,
          edge_count: 1,
          layers: { core: "Core Modules", tests: "Tests" },
          stages: [
            { index: 0, key: "core", title: "Core Processing", subtitle: "Domain logic" },
            { index: 1, key: "tests", title: "QA Verification", subtitle: "Test gate" },
          ],
          nodes: [
            {
              id: "core-engine",
              label: "app.py",
              title: "Core Engine",
              description: "Executes main domain workflow",
              path: "src/app.py",
              files: ["src/app.py"],
              layer: "core",
              shape: "rect",
              stage: 0,
              language: "python",
              symbol_count: 2,
              symbols: ["run"],
            },
            {
              id: "qa-suite",
              label: "test_app.py",
              title: "Pytest Gate",
              description: "Asserts expected outputs",
              path: "tests/test_app.py",
              files: ["tests/test_app.py"],
              layer: "tests",
              shape: "hexagon",
              stage: 1,
              language: "python",
              symbol_count: 1,
              symbols: ["test_run"],
            },
          ],
          edges: [
            { source: "qa-suite", target: "core-engine", kind: "tests", label: "Verifies" },
          ],
          mermaid_diagram: "flowchart LR\n  N1 --> N0",
        }}
        onGenerateAi={() => {}}
      />
    );
    expect(screen.getByText(/AI System Flow/i)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Repository visual architecture diagram/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download PDF/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Generate Flow with AI/i })).toBeInTheDocument();
    expect(screen.getAllByText("src/app.py").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /Mermaid Source/i }));
    expect(screen.getByText(/flowchart LR/i)).toBeInTheDocument();
  });

  it("renders markdown headings, bold text, and code safely", () => {
    render(
      <MarkdownRenderer content={"# CodeMind Demo\n\n- Supports **Markdown** and `pytest`."} />
    );
    expect(screen.getByText("CodeMind Demo")).toBeInTheDocument();
    expect(screen.getByText("Markdown")).toBeInTheDocument();
    expect(screen.getByText("pytest")).toBeInTheDocument();
  });

  it("renders stage timeline with skipped bounded repair when tests pass first try", () => {
    render(<StageTimeline currentStage="code_review" status="code_review" debugAttempts={0} />);
    expect(screen.getByText("Bounded Repair")).toBeInTheDocument();
    expect(screen.getByText("Skipped")).toBeInTheDocument();
  });

  it("renders chronological tool timeline with filter tabs and expandable I/O details", () => {
    render(
      <ToolTimeline
        isRunning
        events={[
          {
            seq: 1,
            event_id: "e1",
            task_id: "t1",
            type: "task.created",
            actor: { type: "user", id: "user-uuid-123" },
            stage: "queued",
            summary: "Task created.",
            data_ref: null,
            correlation_id: "c1",
            payload: {},
            timestamp: "2026-12-13T12:00:00Z",
          },
          {
            seq: 2,
            event_id: "e2",
            task_id: "t1",
            type: "tool.completed",
            actor: { type: "tool", id: "sandbox_test_runner" },
            stage: "testing",
            summary: "2 tests passed",
            data_ref: null,
            correlation_id: "c1",
            payload: {
              duration_ms: 412,
              exit_code: 0,
              input_summary: "pytest -q",
              output_summary: "2 passed in 0.41s",
            },
            timestamp: "2026-12-13T12:00:02Z",
          },
        ]}
      />
    );
    expect(screen.getByText(/Agent & Tool Execution Timeline/i)).toBeInTheDocument();
    expect(screen.getByText("Sandbox Test Runner Executed")).toBeInTheDocument();
    expect(screen.getByText("412ms")).toBeInTheDocument();
    expect(screen.getByText("exit 0")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Inspect details/i }));
    expect(screen.getByText("pytest -q")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Tools \(1\)/i }));
    expect(screen.queryByText("Task Created")).not.toBeInTheDocument();
    expect(screen.getByText("Sandbox Test Runner Executed")).toBeInTheDocument();
  });
});
