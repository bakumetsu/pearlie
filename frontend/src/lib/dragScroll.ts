// Mouse/pen drag to scroll a horizontal strip. Release glides on and rests with a tile at the left edge.
// Touch is left to the browser (native swipe).
const THRESHOLD = 6; // px from the press point; under it the press is a plain click
const TAU = 325; // ms, glide time constant
const MIN_MS = 250;
const MAX_MS = 600;
const WINDOW_MS = 100; // speed is measured over this window

/** The tile start nearest to where momentum would stop, clamped to 0 .. max. */
export function nearestTileStart(starts: number[], projected: number, max: number): number {
  const p = Math.min(Math.max(projected, 0), max);
  let best = Math.min(Math.max(starts[0] ?? 0, 0), max);
  for (const s of starts) {
    const c = Math.min(Math.max(s, 0), max);
    if (Math.abs(c - p) < Math.abs(best - p)) best = c;
  }
  return best;
}

export function dragScroll(node: HTMLElement) {
  let pointerId = -1;
  let pending = false;
  let dragging = false;
  let startX = 0;
  let startY = 0;
  let startScroll = 0;
  let samples: Array<{ t: number; x: number }> = [];
  let raf = 0;
  let swallow: (() => void) | null = null;

  const reduced = () =>
    typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function endMotion() {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    node.style.scrollSnapType = "";
    node.classList.remove("dragging");
  }

  function reset() {
    pending = false;
    dragging = false;
    pointerId = -1;
    samples = [];
  }

  function onDown(e: PointerEvent) {
    if (e.pointerType !== "mouse" && e.pointerType !== "pen") return;
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (node.scrollWidth <= node.clientWidth) return;
    if (raf) endMotion();
    pointerId = e.pointerId;
    startX = e.clientX;
    startY = e.clientY;
    startScroll = node.scrollLeft;
    pending = true;
    dragging = false;
    samples = [];
  }

  function onMove(e: PointerEvent) {
    if (e.pointerId !== pointerId || (!pending && !dragging)) return;
    if (pending) {
      if (Math.hypot(e.clientX - startX, e.clientY - startY) < THRESHOLD) return;
      pending = false;
      dragging = true;
      node.setPointerCapture?.(e.pointerId);
      node.style.scrollSnapType = "none";
      node.classList.add("dragging");
      getSelection()?.removeAllRanges();
    }
    node.scrollLeft = startScroll - (e.clientX - startX);
    const t = performance.now();
    samples.push({ t, x: node.scrollLeft });
    while (samples.length > 1 && t - samples[0].t > WINDOW_MS) samples.shift();
  }

  function installSwallow() {
    const stop = (ev: Event) => {
      ev.preventDefault();
      ev.stopPropagation();
      remove();
    };
    const remove = () => {
      node.removeEventListener("click", stop, true);
      clearTimeout(timer);
      swallow = null;
    };
    const timer = setTimeout(remove, 0);
    node.addEventListener("click", stop, true);
    swallow = remove;
  }

  function finish(samples: Array<{ t: number; x: number }>) {
    const first = samples[0];
    const last = samples[samples.length - 1];
    const v = first && last && last.t > first.t ? (last.x - first.x) / (last.t - first.t) : 0;
    const max = Math.max(0, node.scrollWidth - node.clientWidth);
    const origin = node.getBoundingClientRect().left;
    const starts = Array.from(node.children).map(
      (c) => c.getBoundingClientRect().left - origin + node.scrollLeft,
    );
    const from = node.scrollLeft;
    const target = nearestTileStart(starts, from + v * TAU, max);
    if (reduced()) {
      node.scrollLeft = target;
      endMotion();
      return;
    }
    const dur = Math.min(MAX_MS, Math.max(MIN_MS, Math.abs(target - from) * 2));
    const t0 = performance.now();
    const step = () => {
      const k = Math.min(1, (performance.now() - t0) / dur);
      node.scrollLeft = from + (target - from) * (1 - (1 - k) ** 3);
      if (k < 1) raf = requestAnimationFrame(step);
      else {
        raf = 0;
        node.scrollLeft = target;
        endMotion();
      }
    };
    raf = requestAnimationFrame(step);
  }

  function onEnd(e: PointerEvent) {
    if (e.pointerId !== pointerId) return;
    if (!dragging) {
      // Includes pointercancel before the threshold (native pen pan): no drag, no glide, no swallow.
      reset();
      return;
    }
    const done = samples;
    reset(); // before the release: it fires lostpointercapture, which must find no active press
    if (node.hasPointerCapture?.(e.pointerId)) node.releasePointerCapture?.(e.pointerId);
    swallow?.();
    installSwallow();
    finish(done);
  }

  const onWheel = () => {
    if (raf) endMotion();
  };
  const onDragStart = (e: Event) => e.preventDefault(); // no native ghost drag of images and links
  const onSelectStart = (e: Event) => {
    if (dragging) e.preventDefault();
  };

  node.addEventListener("pointerdown", onDown);
  node.addEventListener("pointermove", onMove);
  node.addEventListener("pointerup", onEnd);
  node.addEventListener("pointercancel", onEnd);
  node.addEventListener("lostpointercapture", onEnd);
  node.addEventListener("wheel", onWheel, { passive: true });
  node.addEventListener("dragstart", onDragStart);
  node.addEventListener("selectstart", onSelectStart);

  return {
    update() {},
    destroy() {
      if (raf) endMotion();
      swallow?.();
      node.removeEventListener("pointerdown", onDown);
      node.removeEventListener("pointermove", onMove);
      node.removeEventListener("pointerup", onEnd);
      node.removeEventListener("pointercancel", onEnd);
      node.removeEventListener("lostpointercapture", onEnd);
      node.removeEventListener("wheel", onWheel);
      node.removeEventListener("dragstart", onDragStart);
      node.removeEventListener("selectstart", onSelectStart);
    },
  };
}
