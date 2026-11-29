<script lang="ts">
  import { trapFocus } from "./focus";
  import type { Mode, Fit, Dir, Turn } from "./pages";
  import Icon, { type IconName } from "../components/Icon.svelte";

  let {
    mode,
    fit,
    dir,
    turn,
    onmode,
    onfit,
    ondir,
    onturn,
    onclose,
  }: {
    mode: Mode;
    fit: Fit;
    dir: Dir;
    turn: Turn;
    onmode: (m: Mode) => void;
    onfit: (f: Fit) => void;
    ondir: (d: Dir) => void;
    onturn: (t: Turn) => void;
    onclose: () => void;
  } = $props();

  function handleKey(e: KeyboardEvent) {
    if (e.key === "Escape") onclose();
  }

  const modeOptions: { value: Mode; label: string; icon: IconName }[] = [
    { value: "single", label: "Single page", icon: "mode-single" },
    { value: "spread", label: "Spread", icon: "mode-spread" },
    { value: "scroll", label: "Scroll", icon: "mode-scroll" },
  ];

  const fitOptions: { value: Fit; label: string; icon: IconName }[] = [
    { value: "width", label: "Fit width", icon: "fit-width" },
    { value: "height", label: "Fit height", icon: "fit-height" },
    { value: "both", label: "Fit both", icon: "fit-both" },
    { value: "actual", label: "1:1", icon: "fit-actual" },
  ];

  const dirOptions: { value: Dir; label: string }[] = [
    { value: "ltr", label: "LTR" },
    { value: "rtl", label: "RTL" },
  ];

  const turnOptions: { value: Turn; label: string }[] = [
    { value: "none", label: "None" },
    { value: "slide", label: "Slide" },
    { value: "swipe", label: "Swipe" },
  ];
</script>

<div role="dialog" aria-label="View" tabindex="-1" class="d54-popover" use:trapFocus onkeydown={handleKey}>
  <h4 class="d54-title">View</h4>

  <div class="d54-row">
    <span class="d54-lbl">Mode</span>
    <div class="d54-grp">
      {#each modeOptions as opt (opt.value)}
        <button
          class:on={mode === opt.value}
          aria-pressed={mode === opt.value}
          aria-label={opt.label}
          title={opt.label}
          onclick={() => onmode(opt.value)}
        >
          <Icon name={opt.icon} size={20} />
        </button>
      {/each}
    </div>
  </div>

  <div class="d54-row">
    <span class="d54-lbl">Fit</span>
    <div class="d54-grp">
      {#each fitOptions as opt (opt.value)}
        <button
          class:on={fit === opt.value}
          aria-pressed={fit === opt.value}
          aria-label={opt.label}
          title={opt.label}
          onclick={() => onfit(opt.value)}
        >
          <Icon name={opt.icon} size={20} />
        </button>
      {/each}
    </div>
  </div>

  <div class="d54-row">
    <span class="d54-lbl">Direction</span>
    <div class="d54-grp">
      {#each dirOptions as opt (opt.value)}
        <button
          class:on={dir === opt.value}
          aria-pressed={dir === opt.value}
          onclick={() => ondir(opt.value)}
        >
          {opt.label}
        </button>
      {/each}
    </div>
  </div>

  
  <div class="d54-row">
    <span class="d54-lbl">Page turn</span>
    <div class="d54-grp">
      {#each turnOptions as opt (opt.value)}
        <button
          class:on={turn === opt.value}
          aria-pressed={turn === opt.value}
          onclick={() => onturn(opt.value)}
        >
          {opt.label}
        </button>
      {/each}
    </div>
  </div>
  
</div>

<style>
  h4 {
    margin: 0;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--muted);
  }

  :focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  .d54-popover {
    position: absolute;
    right: calc(72px + env(safe-area-inset-right, 0px));
    top: 50%;
    transform: translateY(-50%);
    z-index: 30;
    background: color-mix(in oklab, var(--card) 92%, transparent);
    border: 1px solid var(--border-strong);
    backdrop-filter: blur(8px);
    border-radius: 10px;
    box-shadow: var(--shadow-float);
    padding: 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    width: min(280px, calc(100vw - 84px));
    box-sizing: border-box;
    color: var(--foreground);
    font-size: 13px;
  }

  .d54-title {
    margin: 0;
    font-size: 13px;
    font-weight: 600;
    color: var(--muted-foreground);
  }

  .d54-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .d54-lbl {
    color: var(--muted-foreground);
    font-size: 13px;
  }

  .d54-grp {
    display: inline-flex;
    gap: 4px;
  }

  .d54-grp button {
    font: inherit;
    color: var(--foreground);
    min-height: 44px;
    min-width: 44px;
    cursor: pointer;
    background: transparent;
    border: 1px solid var(--border-strong);
    border-radius: 8px;
    padding: 0 10px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }

  .d54-grp button[aria-pressed="true"] {
    background: var(--accent);
    color: var(--primary);
    border-color: var(--primary);
  }

  .d54-grp button:hover:not([aria-pressed="true"]) {
    background: var(--border);
  }

  .d54-grp button:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }
</style>
