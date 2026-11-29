<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import PageBar from "./PageBar.svelte";
  import type { Dir } from "./pages";

  let {
    count,
    shown,
    dir,
    thumbsOpen,
    away = false,
    onjump,
    onthumbs,
  }: {
    count: number;
    shown: number[];
    dir: Dir;
    thumbsOpen: boolean;
    away?: boolean;
    onjump: (n: number) => void;
    onthumbs: () => void;
  } = $props();

  const label = $derived(
    shown.length <= 1
      ? `${shown[0] ?? 1} / ${count}`
      : `${Math.min(...shown)}–${Math.max(...shown)} / ${count}`,
  );
</script>

<div class="d54-card" class:away inert={away} data-testid="bottom-card">
  <PageBar {count} {shown} {dir} onjump={onjump} />
  <span class="d54-pos">{label}</span>
  <button
    class="d54-chevron"
    aria-label="Thumbnails"
    aria-expanded={thumbsOpen}
    onclick={onthumbs}
  >
    <Icon name={thumbsOpen ? "chevron-down" : "chevron-up"} size={20} />
  </button>
</div>

<style>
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
    transition: opacity 180ms ease-out;
  }

  .d54-card.away {
    opacity: 0;
  }

  @media (prefers-reduced-motion: reduce) {
    .d54-card {
      transition: none;
    }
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
