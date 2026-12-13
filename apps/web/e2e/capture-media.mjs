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
    recordVideo: { dir: MEDIA_DIR, size: { width: 1280, height: 800 } },
  });
  const page = await context.newPage();

  // 1. Landing
  await page.goto(`${BASE_URL}/`, { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "01-landing.png"), fullPage: true });

  // 2. Sign in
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

  // 4. Repositories list
  await page.getByRole("link", { name: "Repositories", exact: true }).click();
  await page.waitForURL(/\/repositories/);
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "04-repositories.png"), fullPage: true });

  // 5. Repository Detail (Overview + Files tab preview)
  await page.getByRole("link", { name: /codemind-demo\/sample-repo/i }).click();
  await page.waitForURL(/\/repositories\/.+/);
  await page.getByRole("button", { name: "files", exact: true }).click();
  await page.getByRole("button", { name: /src\/sample_repo\/__init__\.py/i }).click();
  await page.getByText(/summarize_records/i).waitFor({ state: "visible" });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "05-repository-detail.png"), fullPage: true });
  await page.getByRole("button", { name: "architecture", exact: true }).click();
  await page.getByRole("img", { name: /Repository visual architecture diagram/i }).waitFor({ state: "visible" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "12-repository-architecture-flow.png"), fullPage: true });
  await page.getByRole("button", { name: "overview", exact: true }).click();
  await page.getByText(/Sample Repo Fixture/i).waitFor({ state: "visible" });
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "13-repository-readme-formatted.png"), fullPage: true });

  // 6. New Task Composer
  await page.getByRole("link", { name: "New Task", exact: true }).first().click();
  await page.waitForURL(/\/tasks\/new/);
  await page.getByLabel("Task title").fill("Add square and percentage helpers");
  await page
    .getByLabel("Detailed engineering request")
    .fill("Add square(x) and percentage(part, total) helpers in sample_repo with unit tests.");
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "06-new-task.png"), fullPage: true });

  // 7. Create Task & Task Workspace
  await page.getByRole("button", { name: /Start Analysis & Plan/i }).click();
  await page.waitForURL(/\/tasks\/.+/);
  await page.getByText("Workflow Stages").waitFor({ state: "visible" });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "07-task-workspace.png"), fullPage: true });

  // 8. Dashboard Overview
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await page.waitForURL(/\/dashboard/);
  await page.getByText("Connected Repositories").waitFor({ state: "visible" });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "08-dashboard.png"), fullPage: true });

  // 9. Settings (with Themes) & Daylight Light Mode Screenshot
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await page.waitForURL(/\/settings/);
  await page.getByText("Appearance & UI Theme").waitFor({ state: "visible" });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "09-settings.png"), fullPage: true });
  await page.getByRole("button", { name: /Daylight Paper/i }).click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(SCREENSHOTS_DIR, "11-daylight-theme.png"), fullPage: true });
  await page.getByRole("button", { name: /Midnight Slate/i }).click();
  await page.waitForTimeout(300);

  // 10. Operations & Audit
  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await page.waitForURL(/\/admin/);
  await page.getByText("Audit Event Log").waitFor({ state: "visible" });
  await page.waitForTimeout(600);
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
