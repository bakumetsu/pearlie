/* global console, document, window */
// logs-shots.mjs: Playwright shots of the Options > Logs viewer (T-520, D-60)
// Needs: node scripts/stub-api.mjs and vite --config vite.stub.config.ts (:5183). Run: node scripts/logs-shots.mjs [outdir]

import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import process from "node:process";

const out = process.argv[2] || "../kit/reports/T-520-feat-log-viewer-ui/shots";
mkdirSync(out, { recursive: true });
const BASE = "http://127.0.0.1:5183";
const errors = [];
const browser = await chromium.launch();

for (const [w, h] of [
  [1440, 900],
  [390, 844],
]) {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  page.on("pageerror", (e) => errors.push(`${w}: ${e.message}`));
  await page.goto(`${BASE}/options/logs`);
  const viewer = page.locator("section.viewer");
  await viewer.waitFor();
  await page.waitForSelector("ol.lines");
  await viewer.scrollIntoViewIfNeeded();
  const shot = async (name) => {
    await page.waitForTimeout(500);
    await viewer.screenshot({ path: `${out}/logs-${name}-${w}.png` });
  };
  await shot("default");

  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByRole("button", { name: "Jobs", exact: true }).click();
  await page.waitForTimeout(400);
  await shot("filters");

  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByLabel("Search this day").fill("failed");
  await page.waitForTimeout(800);
  await shot("search");

  await page.getByRole("button", { name: "Clear search" }).click();
  await page.getByRole("button", { name: /Remove filter/ }).first().click();
  await page.waitForSelector("ol.lines");
  await page.getByRole("button", { name: "Follow" }).click();
  await page.waitForTimeout(500);
  await page.locator("div.scroll").evaluate((e) => (e.scrollTop = 0));
  await page.waitForTimeout(3500);
  await shot("follow-paused");

  // 44 px targets for the toolbar controls
  for (const c of await viewer.locator(".toolbar button, .toolbar a, .toolbar select").all()) {
    const b = await c.boundingBox();
    if (b && (b.width < 44 || b.height < 44)) errors.push(`${w}: ${await c.getAttribute("aria-label")} ${b.width}x${b.height}`);
  }
  const over = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  if (over) errors.push(`${w}: horizontal page scroll`);
  await page.close();
}
await browser.close();
console.log(errors.length ? errors.join("\n") : "ok");
process.exit(errors.length ? 1 : 0);
