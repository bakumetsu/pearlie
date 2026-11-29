<script lang="ts">
  import Icon from "./Icon.svelte";
  import type { Snippet } from "svelte";
  import { onMount } from "svelte";
  import { railColumns, RAIL_IMAGE, RAIL_VIDEO, RAIL_MIN_WIDTH } from "../browse/columns";
  import Button from "../ui/Button.svelte";

  // Flag on (D-50): N whole tiles + half a tile (tile 130-200 px) from container queries. Breakpoint k
  // is 96 + 208 (k - 1) px: N = ceil((width - 96) / 208). Rules sit on the strip wrap as Tailwind
  // arbitrary container variants; --tw is the tile width the arrows centre on.
  const COLS_CLASS =
    "[--cols:2] @min-[304px]:[--cols:2] @min-[512px]:[--cols:3] @min-[720px]:[--cols:4] @min-[928px]:[--cols:5] " +
    "@min-[1136px]:[--cols:6] @min-[1344px]:[--cols:7] @min-[1552px]:[--cols:8] @min-[1760px]:[--cols:9] @min-[1968px]:[--cols:10]";
  const TILE_W = "calc((100cqw - var(--cols) * 8px) / (var(--cols) + 0.5))";

  const GAP = 8;

  let { title, count, seeAllHref, onnavigate, hidden, rulesHref, error, onretry, wide, shell = false, thumbRatio, children }: {
    title: string;
    count?: number | null;
    seeAllHref?: string;
    onnavigate?: (e: MouseEvent) => void;
    hidden?: number;
    rulesHref?: string;
    error?: string | null;
    onretry?: () => void;
    wide?: boolean;
    /** Flag-on markup (D-07 look). Only the Library page sets it: the screen is under .ui-root. */
    shell?: boolean;
    /** Thumb width / height of the row's tiles; the overlay arrows centre on it. */
    thumbRatio?: number;
    children: Snippet;
  } = $props();

  let strip = $state<HTMLDivElement | undefined>();
  let scrollLeft = $state(0);
  let clientWidth = $state(0);
  let scrollWidth = $state(0);

  let cols = $state<number | null>(null);

  const canLeft = $derived(scrollLeft > 0);
  const canRight = $derived(scrollLeft + clientWidth < scrollWidth - 1);

  function updateMetrics() {
    if (strip) {
      scrollLeft = strip.scrollLeft;
      clientWidth = strip.clientWidth;
      scrollWidth = strip.scrollWidth;
      if (typeof window !== "undefined" && window.innerWidth >= RAIL_MIN_WIDTH && clientWidth > 0) {
        const r = wide ? RAIL_VIDEO : RAIL_IMAGE;
        cols = railColumns(clientWidth, r.base, r.maxTile, GAP, r.minTile);
      } else {
        cols = null;
      }
    }
  }

  function scrollBy(dir: -1 | 1) {
    if (!strip) return;
    if (shell) {
      const n = Number.parseInt(getComputedStyle(strip).getPropertyValue("--cols"), 10);
      const first = strip.firstElementChild as HTMLElement | null;
      if (n > 0 && first) {
        strip.scrollBy({ left: dir * n * (first.getBoundingClientRect().width + GAP), behavior: "smooth" });
        return;
      }
    }
    strip.scrollBy({ left: dir * strip.clientWidth * 0.8, behavior: "smooth" });
  }

  onMount(() => {
    updateMetrics();
    if (strip && typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(updateMetrics);
      ro.observe(strip);
      return () => ro.disconnect();
    }
  });
</script>

{#if shell}
  {@const ratio = thumbRatio ?? (wide ? 16 / 9 : 4 / 3)}
  <section class="lib-compat @container flex min-w-0 flex-col gap-2" aria-label={title}>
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
          class="[scrollbar-width:none] [&::-webkit-scrollbar]:hidden flex min-w-0 snap-x snap-proximity items-start gap-2 overflow-x-auto py-1 *:[content-visibility:visible]! *:shrink-0 *:grow-0 *:basis-[var(--tw)] *:snap-start"
          bind:this={strip}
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
{:else}
<div class="row">
  <header class="header">
    <div class="heading">
      <h2>{title}</h2>
      {#if count != null}
        <span class="count">{count}</span>
      {/if}
    </div>
    {#if seeAllHref}
      <a class="see-all" href={seeAllHref}
        aria-label="See all" onclick={onnavigate}>
        <Icon name="arrow-right" size={20} />
      </a>
    {/if}
  </header>

  {#if error}
    <div class="error-box">
      <p class="error-msg">{error}</p>
      <button class="retry-btn" onclick={onretry}>Retry</button>
    </div>
  {:else}
    <div class="strip-wrap">
      <button
        class="arrow arrow-left"
        class:hidden={!canLeft}
        aria-label="Scroll left"
        onclick={() => scrollBy(-1)}
      >
        <Icon name="chevron-left" size={20} />
      </button>
      <div class="strip no-scrollbar" class:wide class:cols={cols !== null} style:--cols={cols} bind:this={strip} onscroll={updateMetrics}>
        {@render children()}
      </div>
      <button
        class="arrow arrow-right"
        class:hidden={!canRight}
        aria-label="Scroll right"
        onclick={() => scrollBy(1)}
      >
        <Icon name="chevron-right" size={20} />
      </button>
    </div>
  {/if}

  {#if hidden != null && hidden > 0}
    <div class="footer">
      <a href={rulesHref} onclick={onnavigate}>{hidden} hidden by rules</a>
    </div>
  {/if}
</div>
{/if}

<style>
  .row {
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
    min-width: 0;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .heading {
    display: flex;
    align-items: baseline;
    gap: var(--s-1);
  }
  h2 {
    font-size: var(--t-20);
    font-weight: 600;
    color: var(--text);
    margin: 0;
  }
  .count {
    font-size: var(--t-14);
    color: var(--muted);
  }
  .see-all {
    min-width: 44px;
    min-height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--accent);
    text-decoration: none;
  }
  .strip-wrap {
    position: relative;
    min-width: 0;
  }
  .strip {
    display: flex;
    gap: var(--s-2);
    overflow-x: auto;
    scroll-snap-type: x proximity;
    scrollbar-width: none;
    padding: var(--s-1) 0;
    min-width: 0;
    align-items: flex-start;
  }
  .strip.wide > :global(*) {
    flex-basis: max(200px, calc((100% - 4 * var(--s-2)) / 5));
  }
  .strip.cols > :global(*) {
    flex: 0 0 calc((100% - (var(--cols) - 1) * var(--s-2)) / var(--cols));
  }
  .strip::-webkit-scrollbar {
    display: none;
  }
  .strip > :global(*) {
    scroll-snap-align: start;
    flex: 0 0 max(120px, calc((100% - 6 * var(--s-2)) / 7));
  }
  .arrow {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    z-index: 2;
    width: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
    background: rgba(0, 0, 0, 0.55);
    border: none;
    border-radius: 50%;
    color: #fff;
    cursor: pointer;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.15s ease;
  }
  .arrow :global(svg) {
    stroke-width: 1.5;
  }
  .strip-wrap:hover .arrow {
    opacity: 1;
    pointer-events: auto;
  }
  .arrow:focus-visible {
    opacity: 1;
    pointer-events: auto;
  }
  .arrow-left {
    left: var(--s-1);
  }
  .arrow-right {
    right: var(--s-1);
  }
  @media (hover: none) {
    .arrow {
      display: none;
    }
  }
  .hidden {
    display: none;
  }
  .error-box {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--s-2);
    padding: var(--s-3);
    background: var(--danger-bg);
    border-radius: var(--r-md);
    color: var(--danger-fg);
  }
  .error-msg {
    margin: 0;
    font-size: var(--t-14);
  }
  .retry-btn {
    background: var(--danger-fg);
    color: var(--surface);
    border: none;
    border-radius: var(--r-sm);
    padding: var(--s-1) var(--s-3);
    font-size: var(--t-13);
    cursor: pointer;
  }
  .footer {
    font-size: var(--t-13);
  }
  .footer a {
    color: var(--muted);
    text-decoration: none;
  }
</style>
