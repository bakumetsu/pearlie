<script lang="ts">
  import type { Mode } from "./layout";
  import { ZOOM_MIN, ZOOM_MAX } from "./layout";
  import { clampInput } from "./pager";
  import Icon from "../components/Icon.svelte";
  import Button from "../ui/Button.svelte";
  import IconButton from "../ui/IconButton.svelte";
  import Select from "../ui/Select.svelte";
  import Slider from "../ui/Slider.svelte";
  import Sheet from "../ui/Sheet.svelte";
  import { fieldClass, selectPillClass } from "../ui/variants";
  import { cn } from "$lib/utils";
  import { toasts } from "../stores/toasts.svelte";

  let {
    mode,
    modes,
    perPage,
    zoom,
    options,
    max,
    onmode,
    onperpage,
    onzoom,
    onzoompreview,
    zoomOnly = false,
  }: {
    mode: Mode;
    modes: Mode[];
    perPage: number;
    zoom: number;
    options: number[];
    max: number;
    onmode: (m: Mode) => void;
    onperpage: (n: number) => void;
    onzoom: (z: number) => void;
    onzoompreview: (z: number) => void;
    // Only the zoom slider: no per-page select, no mode picker (the merged See all list).
    zoomOnly?: boolean;
  } = $props();

  let custom = $state(false);
  let sheet = $state(false);
  let viewOpen = $state(false);
  let viewWrap: HTMLDivElement | undefined = $state();
  let viewBtn: HTMLButtonElement | undefined = $state();
  let vw = $state(1024);
  let customVal = $state("");
  let customBad = $state(false);

  const phone = $derived(vw < 720);

  const MODE_LABELS: Record<Mode, string> = {
    grid: "Grid",
    wall: "Wall",
    masonry: "Masonry",
    list: "List",
  };

  const selectOptions = $derived.by(() => {
    const base = [...options].sort((a, b) => a - b);
    if (!base.includes(perPage)) {
      const i = base.findIndex((v) => v > perPage);
      if (i === -1) base.push(perPage);
      else base.splice(i, 0, perPage);
    }
    return base;
  });

  function onPerPageChange(e: Event) {
    const el = e.currentTarget as HTMLSelectElement;
    if (el.value === "custom") {
      custom = true;
      customVal = String(perPage);
      el.value = String(perPage);
    } else {
      onperpage(Number(el.value));
    }
  }

  function commitCustom(blur = false) {
    const n = clampInput(customVal, max);
    if (n === null && customVal.trim() !== "") {
      if (!blur) {
        customBad = true;
        return;
      }
      toasts.push({ kind: "error", message: `Per page must be 1 to ${max}` });
    }
    if (n !== null && n !== perPage) onperpage(n);
    custom = false;
    customBad = false;
    customVal = "";
  }
</script>

<svelte:window
  bind:innerWidth={vw}
  onpointerdown={(e) => { if (viewOpen && viewWrap && !viewWrap.contains(e.target as Node)) viewOpen = false; }}
  onkeydown={(e) => { if (viewOpen && e.key === "Escape") { viewOpen = false; viewBtn?.focus(); } }}
/>

{#snippet controls(inline: boolean)}
  {#if !zoomOnly}
  <div class="pp">
    <select aria-label="Per page" value={String(perPage)} onchange={onPerPageChange}>
      {#each selectOptions as n (n)}
        <option value={String(n)}>{n}</option>
      {/each}
      <option value="custom">Custom...</option>
    </select>
    {#if custom}
      <input
        aria-label="Custom per page"
        inputmode="numeric"
        class="custom-input"
        placeholder={String(max)}
        bind:value={customVal}
        aria-invalid={customBad}
        oninput={() => (customBad = false)}
        onkeydown={(e) => e.key === "Enter" && commitCustom()}
        onblur={() => commitCustom(true)}
      />
      {#if customBad}
        <span class="custom-err" role="alert">Use 1 to {max}</span>
      {/if}
    {/if}
  </div>
  {#if inline}
    <div class="modes">
      {#each modes as m (m)}
        <button type="button" aria-label={MODE_LABELS[m]} aria-pressed={mode === m} class:active={mode === m} onclick={() => onmode(m)}>
          <Icon name={m} />
        </button>
      {/each}
    </div>
  {:else}
  <div class="view-wrap" bind:this={viewWrap}>
    <button
      type="button"
      class="viewbtn"
      bind:this={viewBtn}
      aria-label="View"
      aria-haspopup="dialog"
      aria-expanded={viewOpen}
      onclick={() => (viewOpen = !viewOpen)}
    >
      <Icon name={mode} />
    </button>
    {#if viewOpen}
      <div class="modes menu" role="group" aria-label="View mode">
        {#each modes as m (m)}
          <button
            type="button"
            aria-label={MODE_LABELS[m]}
            aria-pressed={mode === m}
            class:active={mode === m}
            onclick={() => { viewOpen = false; onmode(m); }}
          >
            <Icon name={m} />
            <span>{MODE_LABELS[m]}</span>
          </button>
        {/each}
      </div>
    {/if}
  </div>
  {/if}
  {/if}
  <div class="zoom-wrap">
    <input
      type="range"
      aria-label="Zoom"
      min={ZOOM_MIN}
      max={ZOOM_MAX}
      step="1"
      value={zoom}
      oninput={(e) => onzoompreview(Number((e.currentTarget as HTMLInputElement).value))}
      onchange={(e) => onzoom(Number((e.currentTarget as HTMLInputElement).value))}
    />
  </div>
{/snippet}

{#snippet shellControls()}
  {#if !zoomOnly}
    <div class="flex items-center gap-1.5">
      <Select aria-label="Per page" class={selectPillClass} value={String(perPage)} onchange={onPerPageChange}>
        {#each selectOptions as n (n)}
          <option value={String(n)}>{n}</option>
        {/each}
        <option value="custom">Custom...</option>
      </Select>
      {#if custom}
        <input
          aria-label="Custom per page"
          inputmode="numeric"
          class={cn(fieldClass, "w-[4.5em] rounded-full px-3 aria-invalid:border-destructive")}
          placeholder={String(max)}
          bind:value={customVal}
          aria-invalid={customBad}
          oninput={() => (customBad = false)}
          onkeydown={(e) => e.key === "Enter" && commitCustom()}
          onblur={() => commitCustom(true)}
        />
        {#if customBad}
          <span class="text-[13px] text-destructive" role="alert">Use 1 to {max}</span>
        {/if}
      {/if}
    </div>
    <div class="flex gap-1" role="group" aria-label="View mode">
      {#each modes as m (m)}
        <IconButton variant="pill" icon={m} label={MODE_LABELS[m]} aria-pressed={mode === m} onclick={() => onmode(m)} />
      {/each}
    </div>
  {/if}
  <Slider
    aria-label="Zoom"
    class="w-[120px] min-w-0"
    min={ZOOM_MIN}
    max={ZOOM_MAX}
    step={1}
    value={zoom}
    oninput={(e) => onzoompreview(Number((e.currentTarget as HTMLInputElement).value))}
    onchange={(e) => onzoom(Number((e.currentTarget as HTMLInputElement).value))}
  />
{/snippet}

  {#if !phone}
    <div class="flex min-w-0 flex-1 items-center gap-2">{@render shellControls()}</div>
  {:else}
    <IconButton variant="pill" icon={mode} label="View" aria-haspopup="dialog" onclick={() => (sheet = true)} />
    <Sheet bind:open={sheet} title="View settings">
      <div class="flex flex-col items-start gap-3">{@render shellControls()}</div>
      <Button variant="default" class="mt-4 w-full" onclick={() => (sheet = false)}>Done</Button>
    </Sheet>
  {/if}

<style>
  .view-wrap {
    position: relative;
  }

  .modes.menu {
    position: absolute;
    top: 100%;
    right: 0;
    margin-top: var(--s-2);
    z-index: 20;
    flex-direction: column;
    min-width: 10em;
    padding: var(--s-2);
    border: 1px solid var(--text);
    border-radius: var(--s-2);
    background: var(--surface);
  }

  .modes.menu button {
    justify-content: flex-start;
    gap: var(--s-2);
    padding: 0 var(--s-2);
  }

  .pp {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .pp select {
    height: 44px;
    min-width: 5.5em;
    padding: 0 8px;
    border: 1px solid var(--text);
    border-radius: var(--s-2);
    background: var(--surface, #1e1e1e);
    color: inherit;
    font-size: 0.9rem;
  }

  .custom-input {
    width: 4.5em;
    height: 44px;
    padding: 0 8px;
    border: 1px solid var(--text);
    border-radius: var(--s-2);
    background: var(--surface, #1e1e1e);
    color: inherit;
    font-size: 0.9rem;
  }

  .custom-input[aria-invalid="true"] {
    border-color: var(--danger, #e5484d);
  }

  .custom-err {
    color: var(--danger, #e5484d);
    font-size: 0.8rem;
  }

  .modes {
    display: flex;
    gap: 4px;
  }

  .modes button {
    display: flex;
    align-items: center;
    justify-content: center;
    min-width: 44px;
    min-height: 44px;
    border: 1px solid var(--text);
    border-radius: var(--s-2);
    background: var(--surface, #1e1e1e);
    color: inherit;
    cursor: pointer;
    padding: 0;
  }

  .modes button.active {
    border-color: var(--accent, #4fc3f7);
    background: color-mix(in srgb, var(--accent, #4fc3f7) 15%, transparent);
  }

  .zoom-wrap {
    flex: 1;
    min-width: 80px;
  }

  .zoom-wrap input[type="range"] {
    width: 100%;
    height: 44px;
    accent-color: var(--accent, #4fc3f7);
  }

  .viewbtn {
    display: flex;
    align-items: center;
    justify-content: center;
    min-width: 44px;
    min-height: 44px;
    border: 1px solid var(--text);
    border-radius: var(--s-2);
    background: var(--surface, #1e1e1e);
    color: inherit;
    cursor: pointer;
    padding: 0;
  }

  .sheet {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    background: var(--surface, #1e1e1e);
    border-top: 1px solid var(--text);
    padding: 16px;
    z-index: 1001;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
</style>
