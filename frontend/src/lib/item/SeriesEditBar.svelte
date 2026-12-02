<script lang="ts">
  import Icon from "../components/Icon.svelte";

  let { count, busy = false, onleave, onremove }: {
    count: number;
    busy?: boolean;
    onleave: () => void;
    onremove: () => void;
  } = $props();

  function onKey(e: KeyboardEvent) {
    if (e.key === "Escape" && !e.defaultPrevented) onleave();
  }
</script>

<svelte:window onkeydown={onKey} />

<div class="eb" role="group" aria-label="Edit series">
  <button class="ib" type="button" aria-label="Leave edit mode" title="Leave edit mode" onclick={onleave}>
    <Icon name="x" size={20} />
  </button>
  <span class="n" role="status" aria-live="polite">{count}<span class="sr-only"> selected</span></span>
  <button
    class="ib"
    type="button"
    aria-label="Remove from series"
    title="Remove from series"
    disabled={count === 0 || busy}
    onclick={onremove}
  >
    <Icon name={busy ? "loader" : "folder-output"} size={20} />
  </button>
</div>

<style>
  .eb { display: flex; align-items: center; gap: 2px; }
  .n { min-width: 24px; margin: 0 6px; font-weight: 600; font-size: 14px; text-align: center; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
</style>
