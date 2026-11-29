<script lang="ts">
  import { untrack } from "svelte";
  import { sortLabel, RATING_LABELS } from "./filters";
  import Sheet from "../ui/Sheet.svelte";
  import Button from "../ui/Button.svelte";

  let {
    sort,
    rating,
    sorts,
    ratings,
    orderBlocked = false,
    onapply,
    onclose,
  }: {
    sort: string;
    rating: string[];
    sorts: string[];
    ratings: string[];
    orderBlocked?: boolean;
    onapply: (next: { sort: string; rating: string[] }) => void;
    onclose: () => void;
  } = $props();

  // Draft state: nothing is sent until Apply, so several changes are one request.
  let dSort = $state(untrack(() => sort));
  let dRating = $state<string[]>(untrack(() => [...rating]));

  function toggle(r: string) {
    dRating = dRating.includes(r) ? dRating.filter((x) => x !== r) : [...dRating, r];
  }

  let open = $state(true);
  $effect(() => {
    if (!open) onclose();
  });

  function apply() {
    onapply({ sort: dSort, rating: ratings.filter((r) => dRating.includes(r)) });
  }
</script>

  <Sheet bind:open title="Filters">
    {#if sorts.length > 1}
      <p class="mb-2 mt-3 font-semibold">Sort</p>
      {#if orderBlocked}<p class="mb-2 text-sm text-muted-foreground">Sort is off while the search words fill the site's tag limit.</p>{/if}
      <div class="flex flex-wrap gap-2" role="group" aria-label="Sort">
        {#each sorts as o (o)}
          {@const v = o === "newest" ? "" : o}
          <Button variant="chip" class="rounded-full border-input px-4" aria-pressed={dSort === v} disabled={orderBlocked} onclick={() => (dSort = v)}>{sortLabel(o)}</Button>
        {/each}
      </div>
    {/if}
    {#if ratings.length > 0}
      <p class="mb-2 mt-4 font-semibold">Rating</p>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Rating">
        {#each ratings as r (r)}
          <Button variant="chip" class="rounded-full border-input px-4" aria-pressed={dRating.includes(r)} onclick={() => toggle(r)}>{RATING_LABELS[r] ?? r}</Button>
        {/each}
      </div>
    {/if}
    <Button variant="default" class="mt-4 w-full" onclick={apply}>Apply</Button>
  </Sheet>

<style>
  .chip { min-height: 44px; padding: 0 var(--s-4); border: 1px solid var(--text); border-radius: var(--s-4); background: none; color: var(--text); cursor: pointer; font: inherit; }
  .chip[aria-pressed="true"] { background: var(--text); color: var(--surface); }
  .chip:disabled { opacity: 0.5; cursor: not-allowed; }
  .apply { width: 100%; min-height: 44px; margin-top: var(--s-4); border: none; border-radius: var(--s-2); background: var(--text); color: var(--surface); cursor: pointer; font: inherit; font-weight: 700; }
</style>
