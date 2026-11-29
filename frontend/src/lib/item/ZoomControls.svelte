<script lang="ts">
  import { untrack } from "svelte";
  import Icon from "../components/Icon.svelte";
  import type { Zoom } from "./zoomModel.svelte";

  const zb = "inline-flex size-11 cursor-pointer items-center justify-center rounded-full border-0 bg-transparent p-0 text-white! hover:bg-white/15 disabled:pointer-events-none disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-ring";

  let { zoom, onhide }: { zoom: Zoom; onhide?: () => void } = $props();

  let bar: HTMLDivElement | undefined = $state();
  let announced = $state(untrack(() => zoom.percent));

  let first = true;
  $effect(() => {
    const p = zoom.percent;
    if (first) { first = false; announced = p; return; }
    const t = setTimeout(() => { announced = p; }, 400);
    return () => clearTimeout(t);
  });

  $effect.pre(() => {
    if (!zoom.active && bar && bar.contains(document.activeElement)) onhide?.();
  });
</script>

{#if zoom.active}
  <div
    class="ui-root absolute right-3 bottom-3 z-[2] flex rounded-full bg-black/55 text-white outline outline-1 outline-white/20"
    data-zoombar
    bind:this={bar}
  >
    <button
      type="button"
      class={zb}
      aria-label="Zoom out"
      disabled={zoom.scale <= zoom.min + 1e-6}
      onclick={() => zoom.stepOut()}
    >
      <Icon name="minus" size={20} />
    </button>
    <button
      type="button"
      class={zb + " w-auto min-w-13 px-2 text-sm tabular-nums"}
      aria-label={`Fit to screen, now ${zoom.percent}%`}
      onclick={() => zoom.fit()}
    >{zoom.percent}%</button>
    <button
      type="button"
      class={zb}
      aria-label="Zoom in"
      disabled={zoom.scale >= zoom.max - 1e-6}
      onclick={() => zoom.stepIn()}
    >
      <Icon name="plus" size={20} />
    </button>
    <span class="sr-only" role="status" aria-live="polite">Zoom {announced} percent</span>
  </div>
{/if}

<style>
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
  }
</style>
