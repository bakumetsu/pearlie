/* global console, process, document, window, getComputedStyle, matchMedia */
// T-533 phone scan: overflow, field font size, zoom scale, sheet buttons above the bottom bar.
// Needs the stub (node scripts/stub-api.mjs 8010) and Vite (--config vite.stub.config.ts, port 5183).
// Desktop Chromium does not reproduce the iOS focus zoom or momentum scroll: test those on a phone.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const BASE = process.env.BASE ?? "http://127.0.0.1:5183";
const out = process.argv[2] ?? "shots";
mkdirSync(out, { recursive: true });
const sizes = [[414, 896], [375, 667]];
// [name, path, mode]: a mode is set through the View sheet; the mode is saved per source, so pages run one by one.
const pages = [
  ["discover", "/discover"], ["home", "/"], ["library", "/library"], ["queue", "/queue"],
  ["trash", "/trash"], ["options", "/options"],
  ["nhentai-wall", "/see-all?source=nhentai&q=a", "Wall"], ["nhentai-masonry", "/see-all?source=nhentai&q=a", "Masonry"],
];

const exe = process.env.CHROME_EXE;
const browser = await chromium.launch(exe ? { executablePath: exe, headless: true } : {});
let bad = 0;
const fail = (res, msg) => { bad++; res.push(`  FAIL ${msg}`); };
async function scan([w, h]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
  const rows = [];
  for (const [name, path, mode] of pages) {
    const page = await ctx.newPage();
    const res = [];
    const nh = name.startsWith("nhentai");
    await page.goto(BASE + path);
    await page.waitForTimeout(1500);
    if (mode) {
      const vb = page.getByRole("button", { name: /^View:/ }).first();
      if (!(await vb.count())) fail(res, `${name}: no View button`);
      else {
        await vb.click();
        await page.waitForTimeout(400);
        await page.getByRole("dialog").getByRole("button", { name: mode, exact: true }).first().click();
        await page.waitForTimeout(400);
        await page.keyboard.press("Escape");
        await page.waitForTimeout(800);
        const label = (await vb.getAttribute("aria-label")) ?? (await vb.textContent()) ?? "";
        if (!label.startsWith(`View: ${mode}`)) fail(res, `${name}: mode is "${label}", want ${mode}`);
      }
    }
    const m = await page.evaluate((w) => {
      const wide = [...document.querySelectorAll("body *")]
        .filter((e) => e.getBoundingClientRect().right > w + 1 && getComputedStyle(e).position !== "fixed")
        .slice(0, 3).map((e) => `${e.tagName}.${String(e.className).slice(0, 40)}`);
      const small = [...document.querySelectorAll("input:not([type=checkbox]):not([type=radio]):not([type=range]),select,textarea")]
        .filter((e) => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 16)
        .map((e) => `${e.tagName}.${String(e.className).slice(0, 30)}=${getComputedStyle(e).fontSize}`);
      return {
        sw: document.documentElement.scrollWidth, iw: window.innerWidth, scale: window.visualViewport?.scale ?? 1,
        coarse: matchMedia("(pointer: coarse)").matches, tiles: document.querySelectorAll(".vcell").length, wide, small,
      };
    }, w);
    if (m.sw > w || m.iw > w || m.scale !== 1 || m.small.length) bad++;
    res.push(`${w}x${h} ${name}: scrollWidth ${m.sw} innerWidth ${m.iw} want ${w} scale ${m.scale} coarse ${m.coarse} tiles ${m.tiles} small[${m.small}] wide[${m.wide}]`);
    if (nh && m.tiles === 0) fail(res, `${name}: no tiles drawn`);
    // Bottom sheets: the last button must be the top hit at its centre.
    for (const label of [/^Filters/, /^View:/]) {
      const btn = page.getByRole("button", { name: label }).first();
      if (!(await btn.count()) || !(await btn.isVisible())) {
        if (nh) fail(res, `${name}: no ${label} button`); else res.push(`  no sheet ${label}`);
        continue;
      }
      await btn.click();
      await page.waitForTimeout(500);
      const r = await page.evaluate(() => {
        const d = document.querySelector("[role=dialog]");
        const bs = d ? [...d.querySelectorAll("button")].filter((b) => b.offsetParent) : [];
        const b = bs[bs.length - 1];
        if (!b) return null;
        const q = b.getBoundingClientRect();
        const top = document.elementFromPoint(q.x + q.width / 2, q.y + q.height / 2);
        return { text: (b.textContent ?? "").trim().slice(0, 20), ok: b === top || b.contains(top), bottom: Math.round(q.bottom) };
      });
      const tag = String(label).replace(/[^A-Za-z]/g, "");
      if (!r) {
        if (nh) fail(res, `${name}: sheet ${label} has no last button`); else res.push(`  no sheet ${label}`);
      } else {
        if (!r.ok) bad++;
        res.push(`${w}x${h} ${name} sheet ${label}: last button "${r.text}" ${r.ok ? "visible" : "HIDDEN"} bottom ${r.bottom}`);
      }
      await page.screenshot({ path: `${out}/${name}-${tag}-${w}.png` });
      await page.keyboard.press("Escape");
      await page.waitForTimeout(300);
    }
    await page.screenshot({ path: `${out}/${name}-${w}.png` });
    await page.close();
    rows.push(...res);
  }
  await ctx.close();
  return rows;
}
for (const s of sizes) for (const line of await scan(s)) console.log(line);
await browser.close();
console.log(bad ? `FAIL ${bad} finding(s)` : "PASS");
process.exit(bad ? 1 : 0);
