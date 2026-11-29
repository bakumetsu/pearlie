<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import PageBar from "./PageBar.svelte";
  import type { Dir } from "./pages";
  import { shellEnabled } from "../shell/nav";

  // Flag on (D-54): D-07 chrome surface, accent chevron, --mut position label.
  const shell = shellEnabled();

  let {
    count,
    shown,
    dir,
    thumbsOpen,
    onjump,
    onthumbs,
  }: {
    count: number;
    shown: number[];
    dir: Dir;
    thumbsOpen: boolean;
    onjump: (n: number) => void;
    onthumbs: () => void;
  } = $props();

  const label = $derived(
    shown.length <= 1
      ? `${shown[0] ?? 1} / ${count}`
      : `${Math.min(...shown)}–${Math.max(...shown)} / ${count}`,
  );
</script>

<div class={shell ? "d54-card" : "card"} data-testid="bottom-card">
  <PageBar {count} {shown} {dir} onjump={onjump} />
  <span class={shell ? "d54-pos" : "pos"}>{label}</span>
  <button
    class={shell ? "d54-chevron" : "chevron"}
    aria-label="Thumbnails"
    aria-expanded={thumbsOpen}
    onclick={onthumbs}
  >
    <Icon name={thumbsOpen ? "chevron-down" : "chevron-up"} size={20} />
  </button>
</div>

<style>
  .card {
    position: absolute;
    bottom: 16px;
    left: 50%;
    transform: translateX(-50%);
    width: min(720px, calc(100% - 32px));
    display: flex;
    align-items: center;
    gap: 10px;
    background: rgb(20 20 24 / 0.82);
    border: 1px solid var(--line-strong);
    backdrop-filter: blur(8px);
    border-radius: 12px;
    padding: 2px 8px;
  }

  .pos {
    flex: none;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
    font-size: var(--t-13);
    color: var(--t-13);
  }

  .chevron {
    flex: none;
    min-width: 44px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: none;
    border: 0;
    border-radius: 10px;
    cursor: pointer;
    color: inherit;
    padding: 0;
  }

  .chevron:hover {
    background: var(--line);
  }

  :focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  .d54-card {
    position: absolute;
    bottom: calc(16px + env(safe-area-inset-bottom, 0px));
    left: 50%;
    transform: translateX(-50%);
    width: min(720px, calc(100% - 32px));
    display: flex;
    align-items: center;
    gap: 10px;
    background: color-mix(in oklab, var(--card) 92%, transparent);
    border: 1px solid var(--border-strong);
    backdrop-filter: blur(8px);
    border-radius: 10px;
    box-shadow: var(--shadow-float);
    padding: 2px 8px;
  }

  .d54-pos {
    flex: none;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
    font-size: 13px;
    color: var(--muted-foreground);
  }

  .d54-chevron {
    flex: none;
    min-width: 44px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: transparent;
    border: 0;
    border-radius: 8px;
    cursor: pointer;
    color: var(--foreground);
    padding: 0;
  }

  .d54-chevron:hover {
    background: var(--border);
  }

  .d54-chevron[aria-expanded="true"] {
    background: var(--accent);
    color: var(--primary);
  }

  .d54-chevron:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }
</style>
