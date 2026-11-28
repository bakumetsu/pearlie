<script lang="ts">
  import type { Snippet } from "svelte";
  import { cn } from "$lib/utils";

  // Shared D-07 `.item` row for Queue and Trash: thumb 56, text, optional desktop cells, trailing 44 px actions.
  // `class` sets the desktop columns (container query, literal classes so Tailwind finds them).
  let {
    class: className = "",
    thumb,
    children,
    cells,
    actions,
  }: { class?: string; thumb: Snippet; children: Snippet; cells?: Snippet; actions?: Snippet } = $props();
</script>

<li class={cn("grid grid-cols-[56px_minmax(0,1fr)_auto] items-center gap-3 rounded-[10px] border border-border bg-card p-2.5", className)}>
  {@render thumb()}
  <div class="flex min-w-0 flex-col gap-1">{@render children()}</div>
  {@render cells?.()}
  <div class="flex items-center justify-end gap-1">{@render actions?.()}</div>
</li>
