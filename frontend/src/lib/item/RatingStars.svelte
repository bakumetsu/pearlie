<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import { shellEnabled } from "../shell/nav";

  // Flag on (D-52): 44 px star targets, accent fill. Flag off: today's look.
  const shell = shellEnabled();

  let { value, onrate, size = 20 }: {
    value: number | null;
    size?: number;
    onrate: (n: number) => void;
  } = $props();

  const stars: readonly number[] = [1, 2, 3, 4, 5];
</script>

{#if shell}
<div role="radiogroup" aria-label="Rating" class="flex max-w-full">
  {#each stars as n (n)}
    {@const on = value !== null && n <= value}
    <button
      type="button"
      role="radio"
      aria-checked={value === n}
      aria-label="Rating {n} of 5"
      class="relative grid size-11 min-w-0! shrink cursor-pointer after:absolute after:-inset-x-1 after:inset-y-0 after:content-['']  place-items-center rounded-md border-0 bg-transparent p-0 hover:bg-border focus-visible:outline-2 focus-visible:outline-ring {on ? 'text-primary!' : 'text-muted-foreground!'}"
      onclick={() => onrate(n)}
    >
      <Icon name={on ? "star-filled" : "star"} {size} />
    </button>
  {/each}
</div>
{:else}
<div role="radiogroup" aria-label="Rating" class="rs" class:big={size > 20}>
  {#each stars as n (n)}
    <button
      type="button"
      role="radio"
      aria-checked={value === n}
      aria-label="Rating {n} of 5"
      class:filled={value !== null && n <= value}
      onclick={() => onrate(n)}
    >
      <Icon name={value !== null && n <= value ? "star-filled" : "star"} {size} />
    </button>
  {/each}
</div>
{/if}

<style>
  .rs {
    display: flex;
    gap: var(--s-1);
  }
  button {
    background: transparent;
    border: none;
    color: var(--muted);
    min-height: 44px;
    min-width: 32px;
    padding: 0;
    cursor: pointer;
  }
  /* Big stars sit in the narrow hero by-line: every button stays 44 x 44 px; neighbours overlap so five fit a phone column. */
  .big { gap: 0; padding-left: 10px; }
  .big button { flex: none; width: 44px; min-width: 44px; margin-left: -20px; display: grid; place-items: center; }
  button.filled {
    color: var(--accent);
  }
  .big button, .big button.filled { color: var(--text); }
</style>
