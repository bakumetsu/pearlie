<script lang="ts">
  import { onMount } from "svelte";
  import EmptyState from "../lib/ui/EmptyState.svelte";

  let h1: HTMLHeadingElement;

  onMount(() => h1.focus());
</script>

  <div class="ui-root min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
    <div class="mx-auto flex w-full max-w-[960px] min-w-0 flex-col gap-2 px-4 py-4 lg:py-6">
      <h1 tabindex="-1" bind:this={h1} class="text-xl font-semibold outline-none! max-lg:sr-only">Home</h1>
      <EmptyState title="Nothing here yet" />
    </div>
  </div>
