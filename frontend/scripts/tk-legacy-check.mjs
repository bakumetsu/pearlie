/* global console document getComputedStyle */
// tk-legacy-check.mjs: Search parts outside .lib-compat (ChipField) keep the old look (radius 10px, surface #1E1E23);
// tiles (inside SectionRow / See-all .lib-compat) use the Library values (radius 8px).
// usage: node scripts/tk-legacy-check.mjs [base url]   (stub api on 8010, vite stub config on 5183)
import { chromium } from "@playwright/test";
import process from "node:process";

const BASE = process.argv[2] ?? "http://127.0.0.1:5183";
const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" })).newPage();
const probe = (inCompat) => {
  const root = document.querySelector(".ui-root");
  const probeEl = document.createElement("i");
  probeEl.style.cssText = "background:var(--tk-surface, var(--card));border-radius:var(--tk-r-md, 8px);width:1px;height:1px";
  const host = (inCompat ? document.querySelector(".lib-compat") : document.querySelector(".tk-legacy")) ?? document.querySelector("main") ?? root;
  host.appendChild(probeEl);
  const s = getComputedStyle(probeEl);
  const r = { bg: s.backgroundColor, radius: s.borderTopLeftRadius, legacy: !!document.querySelector(".tk-legacy") };
  probeEl.remove();
  return r;
};
let bad = 0;
const check = async (path, want) => {
  await page.goto(BASE + path);
  await page.waitForTimeout(2000);
  const r = await page.evaluate(probe, want.compat);
  const ok = r.legacy === want.legacy && (want.compat ? r.radius === "8px" : !want.legacy || (r.radius === "10px" && r.bg === "rgb(30, 30, 35)"));
  console.log(ok ? "OK  " : "FAIL", path, JSON.stringify(r));
  if (!ok) bad++;
};
await check("/?q=sunset", { legacy: true });
await check("/?q=sunset", { legacy: true, compat: true });
await check("/library/stash/images", { legacy: false });
await browser.close();
process.exit(bad ? 1 : 0);
