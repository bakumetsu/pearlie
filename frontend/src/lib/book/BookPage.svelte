<script lang="ts">
  import type { Snippet } from "svelte";
  import Icon from "../components/Icon.svelte";

  let {
    ready = true,
    cover,
    backdrop,
    backdropStrength = 1,
    title = "",
    sub = [],
    by = "",
    progress,
    meta,
    tools,
    onback,
    bar,
    read,
    actions,
    children,
    side,
  }: {
    ready?: boolean;
    cover?: string;
    backdrop?: string;
    backdropStrength?: number;
    title?: string;
    sub?: string[];
    by?: string;
    progress?: number;
    meta?: Snippet;
    tools?: Snippet;
    onback: () => void;
    bar?: Snippet;
    read?: Snippet;
    actions?: Snippet;
    children?: Snippet;
    side?: Snippet;
  } = $props();

  let menuOpen = $state(false);
  let actsEl = $state<HTMLElement>();
  const bg = $derived(backdrop ? `url(${JSON.stringify(backdrop)})` : "");
  const lines = $derived(sub.filter(Boolean));
</script>

<svelte:window
  onpointerdown={(e) => { if (menuOpen && actsEl && !actsEl.contains(e.target as Node)) menuOpen = false; }}
  onkeydown={(e) => { if (e.key === "Escape" && menuOpen) menuOpen = false; }}
/>

<div class="bp d52">
  {#if bg && backdropStrength > 0}
    <div class="backdrop" style:background-image={bg} style:opacity={0.35 * backdropStrength} aria-hidden="true"></div>
  {/if}
  <header class="bar">
    <button class="ib back" type="button" aria-label="Back" onclick={onback}><Icon name="arrow-left" size={20} /></button>
    {#if bar}<div class="barx">{@render bar()}</div>{/if}
  </header>

  {#if !ready}
    <div class="rest">{@render children?.()}</div>
  {:else}
    <div class="cols">
      <main class="main">
        <section class="hero">
          <div class="lc">
            <img class="cover" src={cover} alt="" />
            {@render read?.()}
          </div>
          <div class="info">
            <h1 class="title">{title}</h1>
            {#each lines as l (l)}<p class="sub">{l}</p>{/each}
            {#if by}<p class="by">{by}</p>{/if}
            {@render meta?.()}
            {#if progress !== undefined}
              <div class="ratio" aria-hidden="true"><i style:width={Math.round(Math.min(1, Math.max(0, progress)) * 100) + "%"}></i></div>
            {/if}
            {#if actions}
              <div class="acts" bind:this={actsEl}>
                <button class="ib" type="button" aria-label="More actions" title="More actions" aria-haspopup="menu" aria-expanded={menuOpen} onclick={() => (menuOpen = !menuOpen)}>
                  <Icon name="ellipsis" size={20} />
                </button>
                {#if menuOpen}
                  <div class="menu" role="menu" tabindex="-1" onclick={() => (menuOpen = false)} onkeydown={(e) => { if (e.key === "Escape") menuOpen = false; }}>{@render actions()}</div>
                {/if}
              </div>
            {/if}
          </div>
          {#if tools}<span class="tl">{@render tools()}</span>{/if}
        </section>
        {@render children?.()}
      </main>
      {#if side}<aside class="side">{@render side()}</aside>{/if}
    </div>
  {/if}
</div>

<style>
  .bp { position: relative; min-height: 100%; padding: 0 var(--gutter) 32px; min-width: 0; }
  .backdrop { position: absolute; inset: 0 0 auto 0; height: 420px; background-size: cover; background-position: center; filter: blur(40px); opacity: .35; mask-image: linear-gradient(#000, transparent); -webkit-mask-image: linear-gradient(#000, transparent); pointer-events: none; z-index: 0; }
  .bar, .cols, .rest { position: relative; z-index: 1; }
  .bar { display: flex; align-items: center; gap: 8px; padding: 8px 0; }
  .barx { display: flex; gap: 8px; margin-left: auto; }
  .bp :global(.ib) { min-width: 44px; min-height: 44px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--legacy-line-strong); border-radius: 10px; background: rgb(20 20 24 / .6); color: var(--legacy-text); cursor: pointer; text-decoration: none; font: inherit; }
  .bp :global(.ib:disabled) { opacity: .5; cursor: default; }
  .bp :global(.btn) { min-height: 44px; display: inline-flex; align-items: center; gap: 8px; padding: 0 16px; border: 1px solid var(--legacy-line-strong); border-radius: 10px; background: transparent; color: var(--legacy-text); font: inherit; cursor: pointer; }
  .bp :global(.btn.primary) { background: #fff; color: #111; border-color: #fff; font-weight: 600; }
  .bp :global(.ib:focus-visible), .bp :global(.btn:focus-visible), .bp :global(.chip:focus-visible) { outline: 2px solid var(--accent); outline-offset: 2px; }
  .cols { display: grid; grid-template-columns: 1fr; gap: 24px; }
  .main { min-width: 0; }
  .hero { position: relative; display: flex; align-items: stretch; gap: 16px; text-align: left; padding-top: 8px; }
  .lc { display: flex; flex-direction: column; gap: 8px; width: 160px; flex: none; }
  .lc :global(.btn) { width: 100%; justify-content: center; }
  .cover { width: 100%; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 10px; background: var(--legacy-surface); }
  .info { display: flex; flex-direction: column; align-items: flex-start; gap: 6px; min-width: 0; flex: 1; }
  .title { margin: 0; font-size: 20px; line-height: 1.15; font-weight: 800; overflow-wrap: anywhere; }
  .sub { margin: 0; font-size: 14px; overflow-wrap: anywhere; }
  .by { margin: 0; color: var(--muted); font-size: 13px; }
  .ratio { width: 200px; max-width: 100%; height: 4px; background: var(--legacy-line); border-radius: 4px; overflow: hidden; }
  .ratio i { display: block; height: 100%; background: var(--progress); }
  .acts { position: relative; align-self: stretch; margin-top: auto; display: flex; align-items: center; gap: 8px; }
  .acts :global(.ib) { background: transparent; border-color: transparent; }
  /* On the Continue row (bottom of the hero), at the right edge of the page content. */
  .tl { position: absolute; right: 0; bottom: 0; display: flex; gap: 8px; }
  .menu { position: absolute; left: 0; bottom: 52px; z-index: 5; min-width: 220px; background: var(--legacy-surface); border: 1px solid var(--legacy-line-strong); border-radius: 10px; padding: 4px; display: flex; flex-direction: column; box-shadow: 0 8px 24px rgb(0 0 0 / .5); }
  .menu :global(.mi) { min-height: 44px; display: flex; align-items: center; gap: 12px; padding: 0 12px; border: 0; border-radius: 6px; background: transparent; color: var(--legacy-text); font: inherit; text-align: left; text-decoration: none; cursor: pointer; }
  .menu :global(.mi:hover) { background: var(--legacy-bg); }
  .menu :global(.mi:disabled) { opacity: .5; cursor: default; }
  .menu :global(.mi:focus-visible) { outline: 2px solid var(--accent); outline-offset: -2px; }
  .side { display: flex; flex-direction: column; gap: 16px; background: transparent; border: 0; padding: 0; min-width: 0; }
  .bp.d52 { background: var(--background); color: var(--foreground); }
  .bp.d52 :global(.ib) { border-color: var(--border-strong); border-radius: 12px; background: color-mix(in oklab, var(--card) 70%, transparent); color: var(--foreground); }
  .bp.d52 :global(.btn) { border-color: var(--border-strong); border-radius: 12px; color: var(--foreground); font-weight: 500; }
  .bp.d52 :global(.btn.primary) { background: var(--primary); color: var(--primary-foreground); border-color: var(--primary); font-weight: 600; }
  .bp.d52 :global(.ib:focus-visible), .bp.d52 :global(.btn:focus-visible), .bp.d52 :global(.chip:focus-visible) { outline-color: var(--ring); }
  .bp.d52 .acts :global(.ib) { background: transparent; border-color: transparent; }
  /* Back arrow and the tools icon (series list/grid toggle): icon only, no button background. */
  .bp .bar :global(.back), .bp .tl :global(.ib), .bp.d52 .bar :global(.back), .bp.d52 .tl :global(.ib) { background: transparent; border-color: transparent; }
  .bp.d52 .cover { border-radius: 12px; background: var(--card); }
  .bp.d52 .by { color: var(--muted-foreground); }
  .bp.d52 .ratio { background: var(--border); }
  .bp.d52 .ratio i { background: var(--progress); }
  .bp.d52 .menu { background: var(--popover); color: var(--popover-foreground); border-color: var(--border-strong); border-radius: 12px; box-shadow: var(--shadow-float); }
  .bp.d52 .menu :global(.mi) { color: var(--popover-foreground); border-radius: 8px; }
  .bp.d52 .menu :global(.mi:hover) { background: var(--muted); }
  .bp.d52 .menu :global(.mi:focus-visible) { outline-color: var(--ring); }
  /* Under lg the phone top bar has Back: hide the in-page one. From lg up the page keeps its own, above the cover. */
  @media (max-width: 1023.98px) { .bp.d52 :global(.back) { display: none; } }

  @media (min-width: 900px) {
    .cols { grid-template-columns: 1fr 260px; align-items: start; }
    .lc { width: 200px; }
    .title { font-size: 30px; }
    .sub { font-size: 16px; }
    .side { position: sticky; top: 16px; max-height: calc(100vh - 2 * 16px); overflow-y: auto; scrollbar-width: none; }
    .side::-webkit-scrollbar { display: none; }
  }

  @media (min-width: 1600px) {
    .cols { grid-template-columns: 1fr 320px; }
    .info { max-inline-size: var(--measure); }
  }
</style>
