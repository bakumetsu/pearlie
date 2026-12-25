// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import { tick } from "svelte";
import ResultsGrid from "./ResultsGrid.svelte";
import type { Mode } from "./layout";
import { mockItems } from "./testFixtures";
import { keyOf } from "../stores/shared.svelte";

// T-533 fix 1: no tile on screen moves when a picture loads or a page is appended.
// jsdom has no layout: width, viewport and scroll are mocked; rAF is queued and flushed by the test.

const VH = 800;
let scrollY = 0;
let now = 1_000_000;
let rafQueue: Array<() => void> = [];
let scrollBy: ReturnType<typeof vi.fn>;

beforeEach(() => {
  scrollY = 0;
  now = 1_000_000;
  rafQueue = [];
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  vi.spyOn(Date, "now").mockImplementation(() => now);
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
  vi.stubGlobal("IntersectionObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("requestAnimationFrame", (cb: () => void) => rafQueue.push(cb));
  vi.stubGlobal("cancelAnimationFrame", () => {
    rafQueue = [];
  });
  Object.defineProperty(Element.prototype, "clientWidth", { configurable: true, get: () => 400 });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: VH });
  Object.defineProperty(window, "scrollY", { configurable: true, get: () => scrollY });
  window.scrollTo = ((_x: number, y: number) => {
    scrollY = y;
  }) as typeof window.scrollTo;
  scrollBy = vi.fn((_x: number, dy: number) => {
    scrollY += dy;
  });
  window.scrollBy = scrollBy as unknown as typeof window.scrollBy;
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
    return { top: this.classList.contains("rg") ? -scrollY : 0 } as DOMRect;
  });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  delete (Element.prototype as { clientWidth?: number }).clientWidth;
});

async function settle() {
  await tick();
  await Promise.resolve();
  await tick();
}

function flushRaf() {
  const q = rafQueue;
  rafQueue = [];
  q.forEach((f) => f());
}

const items = mockItems(400, 5);
const mk = (mode: Mode, extra: Record<string, unknown> = {}) =>
  render(ResultsGrid, { zoom: 3, loading: false, skeletons: 12, saveStates: {}, onsave: () => {}, onnavigate: () => {}, items, mode, ...extra });

function cellBox(c: HTMLElement): string {
  return `${c.getAttribute("aria-posinset")}|${c.style.transform}|${c.style.width}|${c.style.height}`;
}

function load(img: HTMLImageElement, w: number, h: number) {
  Object.defineProperty(img, "naturalWidth", { configurable: true, value: w });
  Object.defineProperty(img, "naturalHeight", { configurable: true, value: h });
  img.dispatchEvent(new Event("load"));
}

describe("T-533: a fix-up never moves a tile on screen", () => {
  for (const mode of ["wall", "masonry"] as Mode[]) {
    it(`${mode}: a fix-up above the screen is dropped; every tile on screen keeps place and size, no scrollBy`, async () => {
      mk(mode);
      await settle();
      scrollY = 20000;
      window.dispatchEvent(new Event("scroll"));
      flushRaf();
      await settle();
      const cells = [...document.querySelectorAll<HTMLElement>(".vcell")];
      const before = cells.map(cellBox);
      // The first rendered tile is above the screen (inside the buffer); its picture is much taller than guessed.
      const above = cells[0];
      load(above.querySelector("img")!, 100, 1000);
      await settle();
      flushRaf();
      await settle();
      expect(scrollBy).not.toHaveBeenCalled();
      expect([...document.querySelectorAll<HTMLElement>(".vcell")].map(cellBox)).toEqual(before);
    });

    it(`${mode}: a fix-up below the screen is applied`, async () => {
      mk(mode);
      await settle();
      scrollY = 20000;
      window.dispatchEvent(new Event("scroll"));
      flushRaf();
      await settle();
      const cells = [...document.querySelectorAll<HTMLElement>(".vcell")];
      const last = cells[cells.length - 1];
      const h0 = last.style.height;
      const w0 = last.style.width;
      load(last.querySelector("img")!, 100, 1000);
      await settle();
      flushRaf();
      await settle();
      const again = document.querySelector<HTMLElement>(`.vcell[aria-posinset="${last.getAttribute("aria-posinset")}"]`)!;
      expect(again.style.height !== h0 || again.style.width !== w0).toBe(true);
      expect(scrollBy).not.toHaveBeenCalled();
    });
  }
});

describe("T-533: holdTail keeps the open last wall row back", () => {
  it("wall: the last row is held while more pages follow; a bigger page keeps every old tile in place", async () => {
    const first = items.slice(0, 12);
    const r = mk("wall", { items: first, holdTail: true });
    await settle();
    const shown = () => Number(document.querySelector(".vcell")?.getAttribute("aria-setsize"));
    const held = shown();
    expect(held).toBeGreaterThan(0);
    expect(held).toBeLessThan(12);
    const boxes = [...document.querySelectorAll<HTMLElement>(".vcell")].map(cellBox);
    await r.rerender({ items: items.slice(0, 20), holdTail: true });
    await settle();
    // Old rows are closed: those tiles have the same place and size after the append.
    const after = [...document.querySelectorAll<HTMLElement>(".vcell")].map(cellBox);
    expect(after.slice(0, boxes.length)).toEqual(boxes);
    expect(shown()).toBeGreaterThan(held);
    await r.rerender({ items: items.slice(0, 20), holdTail: false });
    await settle();
    expect(shown()).toBeGreaterThanOrEqual(after.length);
  });

  it("wall: scrollToKey on a tile of the held last row opens the hold and lands on it", async () => {
    const list = items.slice(0, 12);
    const r = mk("wall", { items: list, holdTail: true });
    await settle();
    const shown = Number(document.querySelector(".vcell")?.getAttribute("aria-setsize"));
    expect(shown).toBeLessThan(12);
    const handle = r.component as unknown as { scrollToKey(k: string, o?: number): boolean };
    expect(handle.scrollToKey(keyOf(list[11]), 0)).toBe(true);
    await settle();
    expect(Number(document.querySelector(".vcell")?.getAttribute("aria-setsize"))).toBe(12);
  });
  it("wall: after a landing in the tail, later pages are held again", async () => {
    const list = items.slice(0, 12);
    const r = mk("wall", { items: list, holdTail: true });
    await settle();
    const handle = r.component as unknown as { scrollToKey(k: string, o?: number): boolean };
    handle.scrollToKey(keyOf(list[11]), 0);
    await settle();
    const shown = () => Number(document.querySelector(".vcell")?.getAttribute("aria-setsize"));
    expect(shown()).toBe(12);
    await r.rerender({ items: items.slice(0, 20), holdTail: true });
    await settle();
    const p2 = shown();
    expect(p2).toBeGreaterThanOrEqual(12);
    expect(p2).toBeLessThan(20);
    const boxes = [...document.querySelectorAll<HTMLElement>(".vcell")].map(cellBox);
    await r.rerender({ items: items.slice(0, 30), holdTail: true });
    await settle();
    const after = [...document.querySelectorAll<HTMLElement>(".vcell")].map(cellBox);
    expect(shown()).toBeLessThan(30);
    // The last shown row of page 2 may resize once (accepted); every row above it stays put.
    const rowY = (b: string) => b.split("|")[1].split(",")[1];
    const lastY = rowY(boxes[boxes.length - 1]);
    const closed = boxes.filter((b) => rowY(b) !== lastY);
    expect(closed.length).toBeGreaterThan(0);
    expect(after.slice(0, closed.length)).toEqual(closed);
  });
});
