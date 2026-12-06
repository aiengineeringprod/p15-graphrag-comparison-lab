import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const KEY = process.env.P15_API_KEY || "";
const SHOTS = process.env.P15_SCREENSHOT_DIR || process.env.P15_SHOTS_DIR ||
  join(process.cwd(), "..", "docs", "screenshots");

test.beforeAll(() => mkdirSync(SHOTS, { recursive: true }));

async function connect(page: import("@playwright/test").Page) {
  if (!KEY) throw new Error("P15_API_KEY is required for end-to-end testing");
  await page.goto("/");
  await page.getByLabel("API key").fill(KEY);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("connects, loads the corpus and runs a three-way comparison", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Load benchmark corpus" }).click();
  await page.getByRole("button", { name: "Run comparison" }).click();
  await expect(page.getByRole("heading", { name: "Vector RAG" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Graph RAG" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Hybrid RAG" })).toBeVisible();
  await page.screenshot({ path: join(SHOTS, "compare-lab.png"), fullPage: true });
});

test("shows the benchmark report and the knowledge base", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Benchmark Report" }).click();
  await page.getByRole("button", { name: /Run benchmark/ }).click();
  await expect(page.getByText("Answer correctness")).toBeVisible({ timeout: 30000 });
  await page.screenshot({ path: join(SHOTS, "benchmark-report.png"), fullPage: true });
  await page.getByRole("button", { name: "About this Project" }).click();
  await expect(page.getByRole("heading", { name: "About this Project" })).toBeVisible();
  await page.screenshot({ path: join(SHOTS, "knowledge-about.png"), fullPage: true });
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  const questions = page.locator("article.question");
  await expect(questions).toHaveCount(7);
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).getByRole("button").first().click();
  }
  await page.getByRole("button", { name: "Check all 7 answers" }).click();
  await expect(page.getByRole("status")).toContainText("/ 7 correct");
  await page.screenshot({ path: join(SHOTS, "check-my-understanding.png"), fullPage: true });
});
