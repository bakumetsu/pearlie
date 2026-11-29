<script lang="ts">
  import { onMount } from "svelte";
  import { shellEnabled } from "../lib/shell/nav";
  import EmptyState from "../lib/ui/EmptyState.svelte";

  // Flag on (VITE_UI_SHELL): D-07 page look. Flag off: today's markup, untouched.
  const shell = shellEnabled();

  let h1: HTMLHeadingElement;

  onMount(() => h1.focus());
</script>

{#if shell}
  <div class="ui-root min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
    <div class="mx-auto flex w-full max-w-[960px] min-w-0 flex-col gap-2 px-4 py-4 lg:py-6">
      <h1 tabindex="-1" bind:this={h1} class="text-xl font-semibold outline-none! max-lg:sr-only">Home</h1>
      <EmptyState title="Nothing here yet" />
    </div>
  </div>
{:else}
<section class="placeholder">
  <h1 tabindex="-1" bind:this={h1}>Home</h1>
  <p>Nothing here yet</p>
</section>
{/if}

<style>
  .placeholder {
    padding: var(--s-4);
  }

  .placeholder p {
    color: var(--muted);
  }
</style>
