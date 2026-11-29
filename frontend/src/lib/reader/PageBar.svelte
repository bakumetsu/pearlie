<script lang="ts">
  import type { Dir } from "./pages";
  import { segmentLayout, pageFromRatio } from "./pages";

  let { count, shown, dir, onjump }: {
    count: number;
    shown: number[];
    dir: Dir;
    onjump: (n: number) => void;
  } = $props();

  let trackWidth = $state(0);
  let dragging = $state(false);

  const layout = $derived(segmentLayout(count, trackWidth));
  const maxShown = $derived(shown.length ? Math.max(...shown) : 0);
  const shownSet = $derived(new Set(shown));
  const firstPage = $derived(shown[0] ?? 1);
  const fillPct = $derived(count > 1 ? ((maxShown - 1) / (count - 1)) * 100 : 0);

  function pageFromEvent(e: PointerEvent): number {
    const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
    return pageFromRatio((e.clientX - rect.left) / rect.width, count, dir);
  }

  function onPointerDown(e: PointerEvent) {
    dragging = true;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    onjump(pageFromEvent(e));
  }
  function onPointerMove(e: PointerEvent) {
    if (!dragging) return;
    onjump(pageFromEvent(e));
  }
  function onPointerUp() { dragging = false; }

  function onKeyDown(e: KeyboardEvent) {
    let delta: number;
    if (e.key === "ArrowRight") delta = dir === "ltr" ? 1 : -1;
    else if (e.key === "ArrowLeft") delta = dir === "rtl" ? 1 : -1;
    else return;
    e.preventDefault();
    onjump(Math.min(Math.max(firstPage + delta, 1), count));
  }
</script>

<div
  class="d54-pagebar"
  role="slider"
  aria-valuemin={1}
  aria-valuemax={count}
  aria-valuenow={firstPage}
  aria-valuetext="Page {firstPage} of {count}"
  tabindex={0}
  bind:clientWidth={trackWidth}
  onpointerdown={onPointerDown}
  onpointermove={onPointerMove}
  onpointerup={onPointerUp}
  onkeydown={onKeyDown}
>
  {#if layout.kind === "segments"}
    <div class="d54-segs" class:rtl={dir === "rtl"}>
      {#each Array.from({ length: layout.count }, (_, i) => i + 1) as p (p)}
        <div
          class="d54-seg"
          class:read={p <= maxShown && !shownSet.has(p)}
          class:cur={shownSet.has(p)}
          title="Page {p}"
        ></div>
      {/each}
    </div>
  {:else}
    <div class="d54-track" class:rtl={dir === "rtl"}>
      <div class="d54-fill" style="width:{fillPct}%"></div>
    </div>
  {/if}
</div>

<style>
  .d54-pagebar {
    flex: 1;
    height: 44px;
    display: flex;
    align-items: center;
    min-width: 0;
    cursor: pointer;
    user-select: none;
    border-radius: 8px;
    font-size: 13px;
  }
  .d54-pagebar:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }
  .d54-segs {
    display: flex;
    gap: 2px;
    align-items: center;
    width: 100%;
    min-width: 0;
  }
  .d54-segs.rtl { direction: rtl; }
  .d54-seg {
    flex: 1;
    min-width: 0;
    height: 44px;
    position: relative;
  }
  .d54-seg::before {
    content: "";
    position: absolute;
    left: 0; right: 0; top: 50%;
    height: 4px; margin-top: -2px;
    border-radius: 2px;
    background: var(--border-strong);
    transition: background 0.1s;
  }
  .d54-seg.read::before { background: color-mix(in oklab, var(--primary) 40%, transparent); }
  .d54-seg.cur::before { background: var(--primary); }
  .d54-seg:hover::before { background: color-mix(in oklab, var(--primary) 70%, transparent); }
  .d54-seg:first-child::before { border-radius: 2px 0 0 2px; }
  .d54-seg:last-child::before { border-radius: 0 2px 2px 0; }
  .d54-track {
    position: relative;
    width: 100%;
    height: 4px;
    border-radius: 2px;
    background: var(--border-strong);
  }
  .d54-track.rtl { direction: rtl; }
  .d54-fill {
    position: absolute;
    top: 0; left: 0;
    height: 100%;
    border-radius: 2px;
    background: var(--primary);
  }
  .d54-track.rtl .d54-fill { left: auto; right: 0; }
</style>
