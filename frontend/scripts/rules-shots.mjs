/* global console */
// rules-shots.mjs: Playwright shots for Home and Options > Rules (T-450)
// usage: node scripts/rules-shots.mjs <out dir> <base url>
import { chromium } from '@playwright/test';
import { Buffer } from 'node:buffer';
import { mkdirSync } from 'node:fs';
import process from 'node:process';

const out = process.argv[2] || 'shots/rules';
const BASE = process.argv[3] || 'http://127.0.0.1:5283';
mkdirSync(out, { recursive: true });

const EMPTY = { version: 1, base_list: { read_only: true, tags: [] }, reject: [], warn: [], require: [], mapping: [] };
const browser = await chromium.launch();
const small = [];

async function open(w, h, path, rulesBody) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: 'dark' });
  const page = await ctx.newPage();
  if (rulesBody) await page.route('**/api/rules', (r) => (r.request().method() === 'GET' ? r.fulfill({ json: rulesBody }) : r.continue()));
  await page.goto(BASE + path);
  await page.waitForTimeout(2500);
  return { page, ctx };
}

async function shot(page, name, w) {
  await page.screenshot({ path: `${out}/${name}-${w}.png`, fullPage: true });
}

async function hit(page, label, w) {
  for (const b of await page.locator('button:visible, select:visible, input:visible').all()) {
    const box = await b.boundingBox();
    if (box && (box.height < 27 || box.width < 27) && (await b.getAttribute('aria-label'))?.match(/^(Remove|Add|Target)/)) {
      small.push(`${label} ${w}: ${await b.getAttribute('aria-label')} ${box.width}x${box.height}`);
    }
  }
}

for (const [w, h] of [[1440, 900], [390, 844]]) {
  let { page, ctx } = await open(w, h, '/home');
  await shot(page, 'home', w);
  await ctx.close();

  ({ page, ctx } = await open(w, h, '/options/rules'));
  await shot(page, 'rules-filled', w);
  await hit(page, 'filled', w);
  await page.getByRole('button', { name: /Base list/ }).click();
  await page.getByLabel('Test tags').fill('gore ntr');
  await page.waitForTimeout(800);
  await shot(page, 'rules-base-tester', w);
  await page.getByLabel('Remove gore').click();
  await page.waitForTimeout(300);
  await shot(page, 'rules-dirty', w);
  // leave guard: click the Queue link in the shell bar
  const link = page.locator('a[href="/queue"]:visible').first();
  if (await link.count()) {
    await link.click();
    await page.waitForTimeout(500);
    await shot(page, 'rules-leave-guard', w);
  }
  await ctx.close();

  ({ page, ctx } = await open(w, h, '/options/rules', EMPTY));
  await shot(page, 'rules-empty', w);
  await hit(page, 'empty', w);
  await page.locator('input[type=file]').setInputFiles({ name: 'bad.json', mimeType: 'application/json', buffer: Buffer.from('not json') });
  await page.waitForTimeout(500);
  await shot(page, 'rules-import-error', w);
  const good = { version: 1, reject: ['a', 'b'], warn: [], require: [], mapping: [] };
  await page.locator('input[type=file]').setInputFiles({ name: 'ok.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(good)) });
  await page.waitForTimeout(600);
  await shot(page, 'rules-import-undo', w);
  await ctx.close();
}
await browser.close();
console.log(small.length ? 'SMALL TARGETS:\n' + small.join('\n') : 'no small targets');
