import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL = "http://localhost:5173";
const SCREENSHOTS_DIR = path.resolve("../../docs/screenshots");
const MEDIA_DIR = path.resolve("../../docs/media");

fs.mkdirSync(SCREENSHOTS_DIR, { recursive: true });
fs.mkdirSync(MEDIA_DIR, { recursive: true });

async function run() {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 800 },
    colorScheme: "dark",
    recordVideo: { dir: MEDIA_DIR, size: { width: 1280, height: 800 } },
  });
  const page = await context.newPage();

  // 1. Landing Page (Google System Dark + Quick Peek)
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "01-landing.png"), fullPage: true });

  // 2. Sign in Page
  await page.getByRole("link", { name: /Connect GitHub or Open Local Demo/i }).click();
  await page.waitForURL(/\/login/);
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "02-login.png"), fullPage: true });

  // 3. Onboarding + Connect Local Demo Repo
  await page.getByRole("button", { name: /Sign in to Local Workspace/i }).click();
  await page.waitForURL(/\/onboarding/);
  await page.getByRole("button", { name: /Connect Local Demo Repo/i }).click();
  await page.getByText(/codemind-demo\/sample-repo/i).waitFor({ state: "visible" });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "03-onboarding.png"), fullPage: true });

  // 4. Repositories Catalog
  await page.getByRole("link", { name: "Repositories", exact: true }).click();
  await page.waitForURL(/\/repositories/);
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "04-repositories.png"), fullPage: true });

  // 5. Repository Detail: Formatted README + Files + Studio AI Architecture Diagram
  await page.getByRole("link", { name: /codemind-demo\/sample-repo/i }).click();
  await page.waitForURL(/\/repositories\/.+/);
  await page.getByText(/Sample Repo Fixture/i).waitFor({ state: "visible" });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "13-repository-readme-formatted.png"), fullPage: true });

  await page.getByRole("button", { name: "files", exact: true }).click();
  await page.getByRole("button", { name: /src\/sample_repo\/__init__\.py/i }).click();
  await page.getByText(/summarize_records/i).waitFor({ state: "visible" });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "05-repository-detail.png"), fullPage: true });

  await page.getByRole("button", { name: "architecture", exact: true }).click();
  await page.getByRole("img", { name: /Repository visual architecture diagram/i }).waitFor({ state: "visible" });
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "12-repository-architecture-flow.png"), fullPage: true });

  // 6. VS Code Monaco IDE + Integrated Runner + AI Copilot
  await page.getByRole("link", { name: /Open in VS Code IDE/i }).click();
  await page.waitForURL(/\/repositories\/.+\/ide/);
  await page.getByText("CodeMind Studio IDE").waitFor({ state: "visible" });
  await page.waitForTimeout(1400);
  await page.getByRole("button", { name: /Run Tests/i }).click();
  await page.getByText(/3 passed/i).waitFor({ state: "visible", timeout: 25000 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "14-vscode-ide-copilot.png"), fullPage: true });

  // 7. New Task Composer
  await page.getByRole("link", { name: "New Task", exact: true }).first().click();
  await page.waitForURL(/\/tasks\/new/);
  await page.getByLabel("Task title").fill("Add square and percentage helpers");
  await page
    .getByLabel("Detailed engineering request")
    .fill("Add square(x) and percentage(part, total) helpers in sample_repo with unit tests.");
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "06-new-task.png"), fullPage: true });

  // 8. Task Workspace (Stages + Tool Execution Timeline)
  await page.getByRole("button", { name: /Start Analysis & Plan/i }).click();
  await page.waitForURL(/\/tasks\/.+/);
  await page.getByText("Workflow Stages").waitFor({ state: "visible" });
  await page.waitForTimeout(1600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "07-task-workspace.png"), fullPage: true });

  // 9. Dashboard Overview
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page.waitForURL(/\/dashboard/);
  await page.getByText("Connected Repositories").waitFor({ state: "visible" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "08-dashboard.png"), fullPage: true });

  // 10. Settings & Google Sites Light/Dark/System Theme Demo
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.waitForURL(/\/settings/);
  await page.getByText("Appearance & UI Theme").waitFor({ state: "visible" });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "09-settings.png"), fullPage: true });

  await page.getByRole("button", { name: /Google Sites Light/i }).click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "11-daylight-theme.png"), fullPage: true });
  await page.getByRole("button", { name: /System Auto/i }).click();
  await page.waitForTimeout(400);

  // 11. Operations & Audit
  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await page.waitForURL(/\/admin/);
  await page.getByText("Audit Event Log").waitFor({ state: "visible" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "10-operations.png"), fullPage: true });

  const videoPath = await page.video()?.path();
  await context.close();
  await browser.close();

  if (videoPath && fs.existsSync(videoPath)) {
    const finalVideo = path.join(MEDIA_DIR, "codemind-walkthrough.webm");
    if (fs.existsSync(finalVideo)) fs.unlinkSync(finalVideo);
    fs.renameSync(videoPath, finalVideo);
    console.log("Saved video:", finalVideo);
  }
  console.log("Saved screenshots in:", SCREENSHOTS_DIR);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
