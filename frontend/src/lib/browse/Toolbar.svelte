<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import FilterSheet from "./FilterSheet.svelte";
  import Button from "../ui/Button.svelte";
  import Select from "../ui/Select.svelte";
  import DropdownMenu from "../ui/DropdownMenu.svelte";
  import { selectPillClass } from "../ui/variants";
  import { sortLabel, RATING_LABELS } from "./filters";

  let {
    sort,
    rating,
    sorts,
    ratings,
    orderBlocked = false,
    favorites = false,
    favorite = false,
    canReset = false,
    onapply,
    onfavorite,
    onreset,
  }: {
    sort: string;
    rating: string[];
    sorts: string[];
    ratings: string[];
    orderBlocked?: boolean;
    favorites?: boolean;
    favorite?: boolean;
    canReset?: boolean;
    onapply: (next: { sort: string; rating: string[] }) => void;
    onfavorite: () => void;
    onreset: () => void;
  } = $props();

  let vw = $state(1024);
  let sheet = $state(false);
  let ratingOpen = $state(false);
  let wrapEl: HTMLDivElement | undefined = $state();
  let ratingBtn: HTMLButtonElement | undefined = $state();

  const phone = $derived(vw < 640);
  const hasSort = $derived(sorts.length > 1);
  const hasRating = $derived(ratings.length > 0);
  const count = $derived((sort ? 1 : 0) + (rating.length ? 1 : 0));

  function pickRating(r: string, on: boolean) {
    const next = on ? [...rating, r] : rating.filter((x) => x !== r);
    onapply({ sort, rating: ratings.filter((x) => next.includes(x)) });
  }
</script>

<svelte:window
  bind:innerWidth={vw}
  onpointerdown={(e) => { if (ratingOpen && wrapEl && !wrapEl.contains(e.target as Node)) ratingOpen = false; }}
  onkeydown={(e) => { if (ratingOpen && e.key === "Escape") { ratingOpen = false; ratingBtn?.focus(); } }}
/>

  {#if phone}
    {#if hasSort || hasRating}
      <Button variant="pill" size="icon" class="relative" aria-label="Filters" aria-haspopup="dialog" onclick={() => (sheet = true)}>
        <Icon name="sliders" />
        {#if count > 0}<span class="absolute -right-1.5 -top-1.5 grid size-[18px] place-items-center rounded-full bg-primary text-xs text-primary-foreground" data-testid="filter-badge">{count}</span>{/if}
      </Button>
      {#if sheet}
        <FilterSheet {sort} {rating} {sorts} {ratings} {orderBlocked} onapply={(n) => { sheet = false; onapply(n); }} onclose={() => (sheet = false)} />
      {/if}
    {/if}
  {:else}
    {#if hasSort}
      <label class="inline-flex items-center gap-1" title={orderBlocked ? "Sort is off while the search words fill the site's tag limit" : undefined}>
        <Select aria-label="Sort" class={selectPillClass} value={sort} disabled={orderBlocked} onchange={(e) => onapply({ sort: (e.currentTarget as HTMLSelectElement).value, rating })}>
          {#each sorts as o (o)}
            <option value={o === "newest" ? "" : o}>{sortLabel(o)}</option>
          {/each}
        </Select>
      </label>
    {/if}
    {#if hasRating}
      <DropdownMenu
        multiple
        label="Rating"
        class="max-w-[16rem] rounded-full"
        values={rating}
        options={ratings.map((r) => ({ value: r, label: RATING_LABELS[r] ?? r }))}
        onvalues={(v) => onapply({ sort, rating: ratings.filter((x) => v.includes(x)) })}
      >
        {#snippet trigger(cur)}
          <Icon name="shield" size={16} /><span class="truncate" title={cur || undefined}>{cur || "Rating"}</span><Icon name="chevron-down" size={16} />
        {/snippet}
      </DropdownMenu>
    {/if}
  {/if}
  {#if favorites}
    <Button variant="pill" size={phone ? "icon" : "default"} class={phone ? "" : "px-4"} aria-label="Favorites" aria-pressed={favorite} onclick={onfavorite}>
      <Icon name={favorite ? "heart-filled" : "heart"} size={phone ? undefined : 16} />{#if !phone}Favorites{/if}
    </Button>
  {/if}
  {#if canReset}
    <Button variant="pill" size="icon" aria-label="Reset" onclick={onreset}>
      <Icon name="rotate-ccw" />
    </Button>
  {/if}
