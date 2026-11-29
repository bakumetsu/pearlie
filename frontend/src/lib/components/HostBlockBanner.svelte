<script lang="ts">
  import { hostBlock } from "../stores/hostBlock.svelte";
  import { shellEnabled } from "../shell/nav";
  import Icon from "./Icon.svelte";

  const shell = shellEnabled();
</script>

{#if hostBlock.message && shell}
  <div class="ui-root fixed inset-0 z-[1000] flex flex-col items-center justify-center gap-3 bg-background p-6 text-center text-foreground" role="alert">
    <span class="text-muted-foreground" aria-hidden="true"><Icon name="shield" size={32} /></span>
    <h1 class="m-0 text-xl font-semibold">Pearlie cannot be used from this address</h1>
    <p class="m-0 max-w-xl [overflow-wrap:anywhere]">{hostBlock.message}</p>
    <p class="m-0 max-w-xl text-muted-foreground">Set it in <code>.env</code> next to the Pearlie backend, then restart Pearlie.</p>
  </div>
{:else if hostBlock.message}
  <div class="host-block" role="alert">
    <h1>Pearlie cannot be used from this address</h1>
    <p>{hostBlock.message}</p>
    <p class="hint">Set it in <code>.env</code> next to the Pearlie backend, then restart Pearlie.</p>
  </div>
{/if}

<style>
  .host-block {
    position: fixed;
    inset: 0;
    z-index: 1000;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 24px;
    text-align: center;
    background: var(--bg, #111);
    color: var(--fg, #eee);
  }
  h1 {
    font-size: 1.25rem;
    margin: 0;
  }
  p {
    margin: 0;
    max-width: 36rem;
    overflow-wrap: anywhere;
  }
  .hint {
    opacity: 0.7;
  }
</style>
