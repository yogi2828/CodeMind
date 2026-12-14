import { expect, test } from "@playwright/test";

test("end-to-end live app walkthrough across all primary pages", async ({ page }) => {
  const consoleErrors: string[] = [];
  const serverErrors: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(msg.text());
    }
  });
  page.on("response", (resp) => {
    if (resp.status() >= 400) {
      serverErrors.push(`${resp.status()} ${resp.url()}`);
    }
  });

  // 1. Landing page
  await page.goto("/");
  await expect(page.getByText("From issue to verified pull request.")).toBeVisible();

  // 2. Sign in (Local Demo Mode)
  await page.getByRole("link", { name: /Connect GitHub or Open Local Demo/i }).click();
  await expect(page).toHaveURL(/\/login/);
  await page.getByRole("button", { name: /Sign in to Local Workspace/i }).click();
  await expect(page).toHaveURL(/\/onboarding/);

  // 3. Connect and index local demo fixture repository
  await page.getByRole("button", { name: /Connect Local Demo Repo/i }).click();
  await expect(page.getByText(/codemind-demo\/sample-repo/i)).toBeVisible();

  // 4. Repositories & Repository Detail
  await page.getByRole("link", { name: "Repositories", exact: true }).click();
  await expect(page).toHaveURL(/\/repositories/);
  await page.getByRole("link", { name: /codemind-demo\/sample-repo/i }).click();
  await expect(page).toHaveURL(/\/repositories\/.+/);
  await expect(page.getByText(/Detected test commands/i)).toBeVisible();

  await page.getByRole("button", { name: "files", exact: true }).click();
  await page.getByRole("button", { name: /README\.md/i }).click();
  await expect(page.getByText(/Sample Repo Fixture/i)).toBeVisible();

  await page.getByRole("button", { name: "architecture", exact: true }).click();
  await expect(page.getByRole("img", { name: /Repository visual architecture diagram/i })).toBeVisible();
  await expect(page.getByRole("button", { name: /Download PDF/i })).toBeVisible();
  await expect(page.getByRole("button", { name: /Generate Flow with AI/i })).toBeVisible();
  await expect(page.getByText(/Component Inspector/i)).toBeVisible();

  // 4b. Open VS Code Monaco IDE & run sandbox tests
  await page.getByRole("link", { name: /Open in VS Code IDE/i }).click();
  await expect(page).toHaveURL(/\/repositories\/.+\/ide/);
  await expect(page.getByText("CodeMind Studio IDE")).toBeVisible();
  await expect(page.getByText("CodeMind AI Bot", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /Run Tests/i }).click();
  await expect(page.getByText(/3 passed/i)).toBeVisible({ timeout: 25000 });

  // 5. Dashboard Overview
  await page.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(page).toHaveURL(/\/dashboard/);
  await expect(page.getByText("Connected Repositories")).toBeVisible();

  // 6. Settings, Google Theme Switching & Operations
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(page).toHaveURL(/\/settings/);
  await expect(page.getByText("AI Model Provider")).toBeVisible();
  await expect(page.getByText("Appearance & UI Theme")).toBeVisible();
  await page.getByRole("button", { name: /Google Sites Light/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "google-light");
  await page.getByRole("button", { name: /Google Dark Carbon/i }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "google-dark");
  await page.getByRole("button", { name: /System Auto/i }).click();

  await page.getByRole("link", { name: "Operations", exact: true }).click();
  await expect(page).toHaveURL(/\/admin/);
  await expect(page.getByText("Audit Event Log")).toBeVisible();

  // 7. New Task Composer & Create Task
  await page.getByRole("link", { name: "New Task", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks\/new/);
  await page.getByLabel("Task title").fill("Add square helper function");
  await page
    .getByLabel("Detailed engineering request")
    .fill("Implement square(x) in sample_repo and add pytest coverage.");
  await page.getByRole("button", { name: /Start Analysis & Plan/i }).click();

  await expect(page).toHaveURL(/\/tasks\/.+/);
  await expect(page.getByText("Add square helper function")).toBeVisible();
  await expect(page.getByText("Workflow Stages")).toBeVisible();

  // Delete the created test task via confirmation dialog
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("button", { name: "Delete Task", exact: true }).click();
  await expect(page).toHaveURL(/\/tasks$/);

  expect(serverErrors).toEqual([]);
  // Note: console errors from failed /api/v1/settings/ai/test when Ollama isn't running shouldn't occur (endpoint returns 200 ok=false)
  expect(consoleErrors.filter((e) => !e.includes("favicon"))).toEqual([]);
});
