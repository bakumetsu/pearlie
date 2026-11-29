<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import { shellEnabled } from "../shell/nav";

  let {
    title,
    index,
    total,
    onprev,
    onnext,
    onlist,
  }: {
    title: string;
    index: number;
    total: number;
    onprev: () => void;
    onnext: () => void;
    onlist: () => void;
  } = $props();

  // Flag on (D-54): D-07 chrome surface (radius 8), 44 px buttons.
  const shell = shellEnabled();

  const canPrev = $derived(index > 1);
  const canNext = $derived(index < total);
</script>

<div class={shell ? "d54-pill" : "pill"} data-testid="book-pill">
  <button class={shell ? "d54-ibtn" : "btn"} aria-label="Previous book" disabled={!canPrev} onclick={onprev}>
    <Icon name="chevron-left" size={20} />
  </button>
  <button class={shell ? "d54-ibtn d54-center" : "btn center"} aria-label="Book list" onclick={onlist}>
    <span class={shell ? "d54-label" : "label"}>{title}</span>
    <span class={shell ? "d54-num" : "num"}>{index}/{total}</span>
  </button>
  <button class={shell ? "d54-ibtn" : "btn"} aria-label="Next book" disabled={!canNext} onclick={onnext}>
    <Icon name="chevron-right" size={20} />
  </button>
</div>

<style>
  .pill {
    position: absolute;
    top: 4px;
    right: calc(8px + var(--sfw-inset));
    display: flex;
    align-items: center;
    padding: 4px;
    min-height: 52px;
    box-sizing: border-box;
    border-radius: 999px;
    background: rgb(20 20 24 / 0.82);
    border: 1px solid var(--line-strong);
    backdrop-filter: blur(8px);
  }

  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    min-width: 44px;
    min-height: 44px;
    padding: 0 8px;
    border: none;
    border-radius: 999px;
    background: none;
    color: var(--text);
    font: inherit;
    cursor: pointer;
  }

  .btn:hover:not(:disabled) {
    background: var(--line);
  }

  .btn:disabled {
    opacity: 0.35;
    cursor: default;
  }

  :focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  .label {
    font-size: var(--t-13);
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 160px;
  }

  .num {
    font-size: var(--t-13);
    color: var(--muted);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  @media (max-width: 600px) {
    .center .label {
      display: none;
    }
  }

  .d54-pill {
    position: absolute;
    top: 4px;
    right: calc(8px + var(--sfw-inset) + env(safe-area-inset-right, 0px));
    display: flex;
    align-items: center;
    padding: 4px;
    min-height: 52px;
    box-sizing: border-box;
    border-radius: 8px;
    background: color-mix(in oklab, var(--card) 92%, transparent);
    border: 1px solid var(--border-strong);
    backdrop-filter: blur(8px);
    box-shadow: var(--shadow-float);
  }

  .d54-ibtn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    min-width: 44px;
    min-height: 44px;
    padding: 0 8px;
    border: none;
    border-radius: 8px;
    background: transparent;
    color: var(--foreground);
    font: inherit;
    cursor: pointer;
  }

  .d54-ibtn:hover:not(:disabled) {
    background: var(--border);
  }

  .d54-ibtn:disabled {
    opacity: 0.4;
    cursor: default;
  }

  .d54-ibtn:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }

  .d54-label {
    font-size: 13px;
    font-weight: 600;
    color: var(--foreground);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 160px;
  }

  .d54-num {
    font-size: 13px;
    color: var(--muted-foreground);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }

  @media (max-width: 600px) {
    .d54-center .d54-label {
      display: none;
    }
  }
</style>
