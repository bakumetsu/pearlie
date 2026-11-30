<script lang="ts">
  import Icon from "../components/Icon.svelte";

  let { value, onrate, size = 20 }: {
    value: number | null;
    size?: number;
    onrate: (n: number) => void;
  } = $props();

  const stars: readonly number[] = [1, 2, 3, 4, 5];
</script>

<div role="radiogroup" aria-label="Rating" class="flex max-w-full">
  {#each stars as n (n)}
    {@const on = value !== null && n <= value}
    <button
      type="button"
      role="radio"
      aria-checked={value === n}
      aria-label="Rating {n} of 5"
      class="relative grid size-11 min-w-0! shrink cursor-pointer after:absolute after:-inset-x-1 after:inset-y-0 after:content-['']  place-items-center rounded-md border-0 bg-transparent p-0 hover:brightness-150 focus-visible:outline-2 focus-visible:outline-ring {on ? 'text-primary!' : 'text-muted-foreground!'}"
      onclick={() => onrate(n)}
    >
      <Icon name={on ? "star-filled" : "star"} {size} />
    </button>
  {/each}
</div>
