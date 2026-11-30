<script lang="ts">
  import { sortLabel, RATING_LABELS } from "./filters";
  import Checkbox from "../ui/Checkbox.svelte";

  // The desktop Filters panel: every change is applied at once.
  let {
    sort,
    rating,
    sorts,
    ratings,
    orderBlocked = false,
    favorites = false,
    favorite = false,
    onapply,
    onfavorite,
  }: {
    sort: string;
    rating: string[];
    sorts: string[];
    ratings: string[];
    orderBlocked?: boolean;
    favorites?: boolean;
    favorite?: boolean;
    onapply: (next: { sort: string; rating: string[] }) => void;
    onfavorite: () => void;
  } = $props();

  const NOTE = "Sort is off while the search words fill the site's tag limit";

  function toggle(r: string) {
    const next = rating.includes(r) ? rating.filter((x) => x !== r) : [...rating, r];
    onapply({ sort, rating: ratings.filter((x) => next.includes(x)) });
  }
</script>

<div class="flex flex-col gap-4">
  {#if sorts.length > 1}
    <div role="radiogroup" aria-label="Sort" title={orderBlocked ? NOTE : undefined}>
      <p class="mb-1 text-sm font-semibold">Sort</p>
      {#each sorts as o (o)}
        {@const v = o === "newest" ? "" : o}
        <button
          type="button"
          role="radio"
          aria-checked={sort === v}
          disabled={orderBlocked}
          title={orderBlocked ? NOTE : undefined}
          onclick={() => onapply({ sort: v, rating })}
          class="flex h-11 w-full items-center gap-2.5 rounded-md px-2.5 text-left hover:bg-border focus-visible:outline-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-45"
        >
          <span class="grid size-5 place-items-center rounded-full border border-input {sort === v ? 'border-primary' : ''}">
            {#if sort === v}<span class="size-2.5 rounded-full bg-primary"></span>{/if}
          </span>
          {sortLabel(o)}
        </button>
      {/each}
    </div>
  {/if}
  {#if ratings.length > 0}
    <div role="group" aria-label="Rating">
      <p class="mb-1 text-sm font-semibold">Rating</p>
      {#each ratings as r (r)}
        <Checkbox class="w-full px-2.5" label={RATING_LABELS[r] ?? r} checked={rating.includes(r)} onchange={() => toggle(r)} />
      {/each}
    </div>
  {/if}
  {#if favorites}
    <Checkbox class="w-full px-2.5" label="Only favorites" checked={favorite} onchange={onfavorite} />
  {/if}
</div>
