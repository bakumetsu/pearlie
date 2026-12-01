<script lang="ts">
  import Icon from "./Icon.svelte";
  import type { Snippet } from "svelte";
  import { onMount } from "svelte";
  import Button from "../ui/Button.svelte";
  import { dragScroll } from "../dragScroll";

  // Flag on (D-50): N whole tiles + half a tile (tile 130-200 px) from container queries. Breakpoint k
  // is 96 + 208 (k - 1) px: N = ceil((width - 96) / 208). Rules sit on the strip wrap as Tailwind
  // arbitrary container variants; --tw is the tile width the arrows centre on.
  const COLS_CLASS =
    "[--cols:2] @min-[304px]:[--cols:2] @min-[512px]:[--cols:3] @min-[720px]:[--cols:4] @min-[928px]:[--cols:5] " +
    "@min-[1136px]:[--cols:6] @min-[1344px]:[--cols:7] @min-[1552px]:[--cols:8] @min-[1760px]:[--cols:9] @min-[1968px]:[--cols:10]";
  const TILE_W = "calc((100cqw - var(--cols) * 8px) / (var(--cols) + 0.5))";

  const GAP = 8;

  let { title, count, seeAllHref, onnavigate, hidden, rulesHref, error, onretry, wide, thumbRatio, children }: {
    title: string;
    count?: number | null;
    seeAllHref?: string;
    onnavigate?: (e: MouseEvent) => void;
    hidden?: number;
    rulesHref?: string;
    error?: string | null;
    onretry?: () => void;
    wide?: boolean;
    /** Thumb width / height of the row's tiles; the overlay arrows centre on it. */
    thumbRatio?: number;
    children: Snippet;
  } = $props();

  let strip = $state<HTMLDivElement | undefined>();
  let scrollLeft = $state(0);
  let clientWidth = $state(0);
  let scrollWidth = $state(0);

  const canLeft = $derived(scrollLeft > 0);
  const canRight = $derived(scrollLeft + clientWidth < scrollWidth - 1);

  function updateMetrics() {
    if (strip) {
      scrollLeft = strip.scrollLeft;
      clientWidth = strip.clientWidth;
      scrollWidth = strip.scrollWidth;
    }
  }

  const ratio = $derived(thumbRatio ?? (wide ? 16 / 9 : 4 / 3));

  function scrollBy(dir: -1 | 1) {
    if (!strip) return;
    const n = Number.parseInt(getComputedStyle(strip).getPropertyValue("--cols"), 10);
    const first = strip.firstElementChild as HTMLElement | null;
    if (n > 0 && first) {
      strip.scrollBy({ left: dir * n * (first.getBoundingClientRect().width + GAP), behavior: "smooth" });
      return;
    }
    strip.scrollBy({ left: dir * strip.clientWidth * 0.8, behavior: "smooth" });
  }

  // The strip's own box does not change when tiles load or are added, so watch the children too;
  // otherwise scrollWidth stays stale and the right arrow never shows.
  onMount(() => {
    updateMetrics();
    if (!strip) return;
    const cleanups: Array<() => void> = [];
    if (typeof ResizeObserver !== "undefined") {
      const observed = new WeakSet<Element>();
      const roInst = new ResizeObserver(updateMetrics);
      const watchChildren = () => {
        if (!strip) return;
        for (const el of Array.from(strip.children)) {
          if (!observed.has(el)) {
            observed.add(el);
            roInst.observe(el);
          }
        }
        updateMetrics();
      };
      roInst.observe(strip);
      watchChildren();
      if (typeof MutationObserver !== "undefined") {
        const mo = new MutationObserver(watchChildren);
        mo.observe(strip, { childList: true });
        cleanups.push(() => mo.disconnect());
      }
      cleanups.push(() => roInst.disconnect());
    }
    return () => cleanups.forEach((fn) => fn());
  });
</script>

<section class="@container flex min-w-0 flex-col gap-2" aria-label={title}>
  <header class="flex min-h-11 items-center justify-between">
    <div class="flex items-baseline gap-2">
      <h2 class="m-0 text-xl font-semibold">{title}</h2>
      {#if count != null}<span class="text-sm text-muted-foreground">{count}</span>{/if}
    </div>
    {#if seeAllHref}
      <a
        class="inline-flex size-11 items-center justify-center rounded-md text-primary! hover:bg-border focus-visible:outline-2 focus-visible:outline-ring"
        href={seeAllHref}
        aria-label="See all"
        onclick={onnavigate}><Icon name="arrow-right" size={20} /></a
      >
    {/if}
  </header>

  {#if error}
    <div role="alert" class="flex flex-col items-start gap-2 rounded-lg bg-destructive/15 p-3 text-destructive">
      <p class="m-0 text-sm">{error}</p>
      <Button size="sm" onclick={onretry}>Retry</Button>
    </div>
  {:else}
    <div class={"group/strip relative min-w-0 " + COLS_CLASS} style:--tw={TILE_W} style:--ratio={ratio}>
      <button
        class={"absolute left-1 z-2 size-11 -translate-y-1/2 items-center justify-center rounded-full border-0 bg-black/55 p-0 text-white! opacity-0 pointer-events-none transition-opacity duration-150 focus-visible:pointer-events-auto focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-ring group-hover/strip:pointer-events-auto group-hover/strip:opacity-100 pointer-coarse:hidden " + (canLeft ? "flex" : "hidden")}
        style="top: calc(4px + var(--tw) / var(--ratio) / 2)"
        aria-label="Scroll left"
        onclick={() => scrollBy(-1)}><Icon name="chevron-left" size={20} /></button
      >
      <div
        class={"strip-drag [scrollbar-width:none] [&::-webkit-scrollbar]:hidden flex min-w-0 snap-x snap-proximity items-start gap-2 overflow-x-auto py-1 *:[content-visibility:visible]! *:shrink-0 *:grow-0 *:basis-[var(--tw)] *:snap-start" + (canLeft || canRight ? " pointer-fine:cursor-grab" : "")}
        bind:this={strip}
        use:dragScroll
        onscroll={updateMetrics}
      >
        {@render children()}
      </div>
      <button
        class={"absolute right-1 z-2 size-11 -translate-y-1/2 items-center justify-center rounded-full border-0 bg-black/55 p-0 text-white! opacity-0 pointer-events-none transition-opacity duration-150 focus-visible:pointer-events-auto focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-ring group-hover/strip:pointer-events-auto group-hover/strip:opacity-100 pointer-coarse:hidden " + (canRight ? "flex" : "hidden")}
        style="top: calc(4px + var(--tw) / var(--ratio) / 2)"
        aria-label="Scroll right"
        onclick={() => scrollBy(1)}><Icon name="chevron-right" size={20} /></button
      >
    </div>
  {/if}

  {#if hidden != null && hidden > 0}
    <div class="text-[13px]">
      <a class="text-muted-foreground! no-underline hover:underline" href={rulesHref} onclick={onnavigate}>{hidden} hidden by rules</a>
    </div>
  {/if}
</section>

<style>
  .strip-drag:global(.dragging),
  .strip-drag:global(.dragging) :global(*) {
    user-select: none;
    cursor: grabbing;
  }
  .row {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  h2 {
    font-size: 20px;
    font-weight: 600;
    color: var(--foreground);
    margin: 0;
  }
  .count {
    font-size: 14px;
    color: var(--muted-foreground);
  }
  .strip {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    scroll-snap-type: x proximity;
    scrollbar-width: none;
    padding: 4px 0;
    min-width: 0;
    align-items: flex-start;
  }
  .strip.wide > :global(*) {
    flex-basis: max(200px, calc((100% - 4 * 8px) / 5));
  }
  .strip::-webkit-scrollbar {
    display: none;
  }
  .strip > :global(*) {
    scroll-snap-align: start;
    flex: 0 0 max(120px, calc((100% - 6 * 8px) / 7));
  }
  .arrow :global(svg) {
    stroke-width: 1.5;
  }
  .arrow-right {
    right: 4px;
  }
  .hidden {
    display: none;
  }
</style>
