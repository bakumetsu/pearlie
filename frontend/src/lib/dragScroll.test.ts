import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { dragScroll, nearestTileStart } from "./dragScroll";

const TILE = 100;
const N = 10;
const CW = 300;

type Init = { pointerType?: string; button?: number; clientX?: number; clientY?: number; ctrlKey?: boolean; shiftKey?: boolean; altKey?: boolean; metaKey?: boolean };

function ev(type: string, init: Init = {}, cancelable = false): Event {
  const e = new Event(type, { bubbles: true, cancelable });
  Object.assign(e, { pointerType: "mouse", button: 0, clientX: 0, clientY: 0, pointerId: 1, ...init });
  return e;
}

let rafCbs: Array<(t: number) => void> = [];
let reduced = false;

function setup(opts: { overflow?: boolean } = {}) {
  const node = document.createElement("div");
  for (let i = 0; i < N; i++) {
    const c = document.createElement("button");
    Object.defineProperty(c, "getBoundingClientRect", {
      value: () => ({ left: i * TILE - node.scrollLeft, width: TILE }),
    });
    node.appendChild(c);
  }
  Object.defineProperty(node, "getBoundingClientRect", { value: () => ({ left: 0, width: CW }) });
  Object.defineProperty(node, "scrollWidth", { value: opts.overflow === false ? CW : N * TILE });
  Object.defineProperty(node, "clientWidth", { value: CW });
  document.body.appendChild(node);
  const action = dragScroll(node);
  const clicked = vi.fn();
  node.firstElementChild!.addEventListener("click", clicked);
  return { node, action, clicked, child: node.firstElementChild as HTMLElement };
}

function runFrames(ms: number) {
  for (let i = 0; i < 100 && rafCbs.length; i++) {
    vi.advanceTimersByTime(ms);
    const cbs = rafCbs;
    rafCbs = [];
    cbs.forEach((cb) => cb(performance.now()));
  }
}

function drag(node: HTMLElement, dx: number, init: Init = {}) {
  node.dispatchEvent(ev("pointerdown", { clientX: 500, ...init }));
  node.dispatchEvent(ev("pointermove", { clientX: 500 + dx, ...init }));
  node.dispatchEvent(ev("pointerup", { clientX: 500 + dx, ...init }));
}

beforeEach(() => {
  vi.useFakeTimers();
  rafCbs = [];
  reduced = false;
  vi.stubGlobal("requestAnimationFrame", (cb: (t: number) => void) => rafCbs.push(cb));
  vi.stubGlobal("cancelAnimationFrame", () => {
    rafCbs = [];
  });
  vi.stubGlobal("matchMedia", () => ({ matches: reduced }));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

describe("dragScroll", () => {
  it("touch does nothing", () => {
    const { node } = setup();
    drag(node, -40, { pointerType: "touch" });
    expect(node.scrollLeft).toBe(0);
  });

  it("mouse under 6 px is a click", () => {
    const { node, clicked, child } = setup();
    drag(node, -5);
    child.dispatchEvent(new Event("click", { bubbles: true }));
    expect(clicked).toHaveBeenCalledTimes(1);
    expect(node.scrollLeft).toBe(0);
  });

  it("drag scrolls, swallows the next click once", () => {
    reduced = true;
    const { node, clicked, child } = setup();
    node.dispatchEvent(ev("pointerdown", { clientX: 500 }));
    node.dispatchEvent(ev("pointermove", { clientX: 460 }));
    expect(node.scrollLeft).toBe(40);
    expect(node.style.scrollSnapType).toBe("none");
    node.dispatchEvent(ev("pointerup", { clientX: 460 }));
    child.dispatchEvent(new Event("click", { bubbles: true, cancelable: true }));
    expect(clicked).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    child.dispatchEvent(new Event("click", { bubbles: true, cancelable: true }));
    expect(clicked).toHaveBeenCalledTimes(1);
  });

  it("swallow listener goes away on the next tick without a click", () => {
    reduced = true;
    const { node, clicked, child } = setup();
    drag(node, -40);
    vi.advanceTimersByTime(1);
    child.dispatchEvent(new Event("click", { bubbles: true }));
    expect(clicked).toHaveBeenCalledTimes(1);
  });

  it("modifier keys and non-primary buttons never drag", () => {
    const { node } = setup();
    for (const init of [{ ctrlKey: true }, { shiftKey: true }, { altKey: true }, { metaKey: true }, { button: 1 }]) {
      drag(node, -40, init);
      expect(node.scrollLeft).toBe(0);
    }
  });

  it("a row that does not overflow does not drag", () => {
    const { node } = setup({ overflow: false });
    drag(node, -40);
    expect(node.scrollLeft).toBe(0);
  });

  it("dragstart is prevented; selectstart only while dragging", () => {
    const { node } = setup();
    expect(node.dispatchEvent(ev("dragstart", {}, true))).toBe(false);
    expect(node.dispatchEvent(ev("selectstart", {}, true))).toBe(true);
    node.dispatchEvent(ev("pointerdown", { clientX: 500 }));
    node.dispatchEvent(ev("pointermove", { clientX: 450 }));
    expect(node.dispatchEvent(ev("selectstart", {}, true))).toBe(false);
  });

  it("reduced motion: release jumps to a tile start and restores snap", () => {
    reduced = true;
    const { node } = setup();
    drag(node, -140);
    expect(node.scrollLeft).toBe(100);
    expect(node.style.scrollSnapType).toBe("");
    expect(node.classList.contains("dragging")).toBe(false);
    expect(rafCbs.length).toBe(0);
  });

  it("motion: glide ends on a tile start; a new press cancels the loop", () => {
    const { node } = setup();
    drag(node, -140);
    expect(rafCbs.length).toBe(1);
    runFrames(50);
    expect(node.scrollLeft % TILE).toBe(0);
    expect(node.style.scrollSnapType).toBe("");

    drag(node, -230);
    expect(rafCbs.length).toBe(1);
    node.dispatchEvent(ev("pointerdown", { clientX: 10 }));
    expect(rafCbs.length).toBe(0);
    expect(node.style.scrollSnapType).toBe("");
  });

  it("clamps at the end", () => {
    reduced = true;
    const { node } = setup();
    drag(node, -5000);
    expect(node.scrollLeft).toBe(N * TILE - CW);
  });

  it("destroy removes the listeners", () => {
    const { node, action } = setup();
    action.destroy();
    drag(node, -40);
    expect(node.scrollLeft).toBe(0);
  });

  it("pen pointercancel before the threshold: no drag, no glide, no swallow, snap untouched", () => {
    const { node, clicked, child } = setup();
    node.dispatchEvent(ev("pointerdown", { pointerType: "pen", clientX: 500 }));
    node.dispatchEvent(ev("pointermove", { pointerType: "pen", clientX: 497 }));
    node.dispatchEvent(ev("pointercancel", { pointerType: "pen" }));
    expect(node.scrollLeft).toBe(0);
    expect(rafCbs.length).toBe(0);
    expect(node.style.scrollSnapType).toBe("");
    child.dispatchEvent(new Event("click", { bubbles: true }));
    expect(clicked).toHaveBeenCalledTimes(1);
  });
});

describe("nearestTileStart", () => {
  const starts = [0, 100, 200, 300, 400];
  it("slow release picks the closest tile", () => {
    expect(nearestTileStart(starts, 130, 400)).toBe(100);
    expect(nearestTileStart(starts, 160, 400)).toBe(200);
  });
  it("fast flick lands further on", () => {
    expect(nearestTileStart(starts, 390, 400)).toBe(400);
  });
  it("clamps at max", () => {
    expect(nearestTileStart(starts, 900, 340)).toBe(340);
    expect(nearestTileStart(starts, -50, 340)).toBe(0);
  });
});
