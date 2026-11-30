<script lang="ts">
  import type { Mode } from "./layout";
  import { ZOOM_MIN, ZOOM_MAX } from "./layout";
  import { clampInput } from "./pager";
  import Button from "../ui/Button.svelte";
  import PanelPopover from "./PanelPopover.svelte";
  import IconButton from "../ui/IconButton.svelte";
  import Select from "../ui/Select.svelte";
  import Icon from "../components/Icon.svelte";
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
  } = $props();

  let custom = $state(false);
  let sheet = $state(false);
  let viewOpen = $state(false);
  let vw = $state(1024);
  let customVal = $state("");
  let customBad = $state(false);

  const phone = $derived(vw < 720);
  // Layout needs a choice; per page only where the source has presets (the merged list has none).
  const showLayout = $derived(modes.length > 1);
  const showPerPage = $derived(options.length > 0);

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

<svelte:window bind:innerWidth={vw} />

{#snippet panel()}
  <div class="flex flex-col gap-4">
    {#if showLayout}
      <div>
        <p class="mb-1.5 text-sm text-muted-foreground">Layout</p>
        <div class="flex gap-1" role="group" aria-label="Layout">
          {#each modes as m (m)}
            <IconButton variant="pill" icon={m} label={MODE_LABELS[m]} aria-pressed={mode === m} onclick={() => onmode(m)} />
          {/each}
        </div>
      </div>
    {/if}
    <div>
      <p class="mb-1.5 text-sm text-muted-foreground">Tile size</p>
      <Slider
        aria-label="Zoom"
        class="w-full min-w-0"
        min={ZOOM_MIN}
        max={ZOOM_MAX}
        step={1}
        value={zoom}
        oninput={(e) => onzoompreview(Number((e.currentTarget as HTMLInputElement).value))}
        onchange={(e) => onzoom(Number((e.currentTarget as HTMLInputElement).value))}
      />
    </div>
    {#if showPerPage}
      <div>
        <p class="mb-1.5 text-sm text-muted-foreground">Per page</p>
        <div class="flex flex-wrap items-center gap-1.5">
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
          {/if}
        </div>
        {#if customBad}
          <p class="mt-1 text-[13px] text-destructive" role="alert">Use 1 to {max}</p>
        {/if}
      </div>
    {/if}
  </div>
{/snippet}

{#snippet viewIcon()}
  <Icon name={mode} />
{/snippet}

{#if phone}
  <IconButton variant="pill" icon={mode} label={"View: " + MODE_LABELS[mode]} aria-haspopup="dialog" onclick={() => (sheet = true)} />
  <Sheet bind:open={sheet} title="View settings">
    {@render panel()}
    <Button variant="default" class="mt-4 w-full" onclick={() => (sheet = false)}>Done</Button>
  </Sheet>
{:else}
  <PanelPopover bind:open={viewOpen} label={"View: " + MODE_LABELS[mode]} trigger={viewIcon}>
    {@render panel()}
  </PanelPopover>
{/if}
