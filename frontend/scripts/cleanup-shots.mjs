/* global console, fetch */
// cleanup-shots.mjs: every screen at 1440 and 390, dark, ~2.5 s after load (T-451 visual gate).
// usage: node scripts/cleanup-shots.mjs <out dir> [base url]
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import process from "node:process";

const out = process.argv[2] ?? "shots/cleanup";
const BASE = process.argv[3] ?? "http://127.0.0.1:5183";
mkdirSync(out, { recursive: true });
const pages = [
  ["discover", "/"],
  ["discover-q", "/?q=sunset"],
  ["home", "/home"],
  ["library", "/library"],
  ["seeall-images", "/library/stash/images"],
  ["seeall-web", "/see-all?source=danbooru&q=sunset"],
  ["item-image", "/item/images/0"],
  ["item-series", "/item/series/0"],
  ["item-video", "/item/videos/0"],
  ["reader", "/read/0"],
  ["reader-series", "/read/0?series=0"],
  ["queue", "/queue"],
  ["trash", "/trash"],
  ...["general", "viewing", "content-filter", "rules", "sources", "library", "save-folders", "trash", "cache", "update", "changelog", "logs", "about"].map((s) => [`options-${s}`, `/options/${s}`]),
];
const browser = await chromium.launch();
const errors = [];
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: "dark" });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(String(e)));
  for (const [name, path] of pages) {
    await page.goto(BASE + path);
    await page.waitForTimeout(2500);
    await page.screenshot({ path: `${out}/${name}-${w}.png` });
  }
  // wall overlay: open the first tile of the images wall
  await page.goto(BASE + "/library/stash/images");
  await page.waitForTimeout(2500);
  await page.locator("main a, main [role=button]").first().click({ trial: false }).catch(() => {});
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${out}/wall-overlay-${w}.png` });
  // reader states (T-449): stub modes set before the load, reset after
  const API = "http://127.0.0.1:8010";
  for (const [name, hook] of [["loading", "library"], ["error", "library"], ["empty", "reader"], ["pagefail", "reader"]]) {
    await fetch(`${API}/__${hook}?mode=${name}`);
    await page.goto(BASE + "/read/0");
    await page.waitForTimeout(2500);
    await page.screenshot({ path: `${out}/reader-${name}-${w}.png` });
    await fetch(`${API}/__${hook}?mode=ok`);
  }
  await ctx.close();
}
console.log(JSON.stringify({ errors }));
await browser.close();
