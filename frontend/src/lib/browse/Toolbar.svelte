<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import FilterSheet from "./FilterSheet.svelte";
  import { shellEnabled } from "../shell/nav";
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

  const shell = shellEnabled();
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

{#if shell}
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
{:else}
{#if phone}
  {#if hasSort || hasRating}
    <button type="button" class="tbtn" aria-label="Filters" aria-haspopup="dialog" onclick={() => (sheet = true)}>
      <Icon name="sliders" />
      {#if count > 0}<span class="badge" data-testid="filter-badge">{count}</span>{/if}
    </button>
    {#if sheet}
      <FilterSheet {sort} {rating} {sorts} {ratings} {orderBlocked} onapply={(n) => { sheet = false; onapply(n); }} onclose={() => (sheet = false)} />
    {/if}
  {/if}
{:else}
  {#if hasSort}
    <label class="dd" class:disabled={orderBlocked} title={orderBlocked ? "Sort is off while the search words fill the site's tag limit" : undefined}>
      <Icon name="order" size={16} />
      <select aria-label="Sort" value={sort} disabled={orderBlocked} onchange={(e) => onapply({ sort: (e.currentTarget as HTMLSelectElement).value, rating })}>
        {#each sorts as o (o)}
          <option value={o === "newest" ? "" : o}>{sortLabel(o)}</option>
        {/each}
      </select>
    </label>
  {/if}
  {#if hasRating}
    <div class="dd-wrap" bind:this={wrapEl}>
      <button type="button" class="dd" bind:this={ratingBtn} aria-label="Rating" aria-haspopup="true" aria-expanded={ratingOpen} onclick={() => (ratingOpen = !ratingOpen)}>
        <Icon name="shield" size={16} />
        <span>{rating.length ? rating.map((r) => RATING_LABELS[r] ?? r).join(", ") : "Rating"}</span>
      </button>
      {#if ratingOpen}
        <div class="menu" role="group" aria-label="Rating">
          {#each ratings as r (r)}
            <label class="opt">
              <input type="checkbox" checked={rating.includes(r)} onchange={(e) => pickRating(r, (e.currentTarget as HTMLInputElement).checked)} />
              {RATING_LABELS[r] ?? r}
            </label>
          {/each}
        </div>
      {/if}
    </div>
  {/if}
{/if}
{#if favorites}
  <button type="button" class="tbtn" aria-label="Favorites" aria-pressed={favorite} onclick={onfavorite}>
    <Icon name={favorite ? "heart-filled" : "heart"} />
  </button>
{/if}
{#if canReset}
  <button type="button" class="tbtn" aria-label="Reset" onclick={onreset}>
    <Icon name="rotate-ccw" />
  </button>
{/if}
{/if}

<style>
  .tbtn, .dd { position: relative; min-height: 44px; display: inline-flex; align-items: center; gap: var(--s-2); padding: 0 var(--s-4); border: 1px solid var(--text); border-radius: var(--s-2); background: var(--surface); color: var(--text); cursor: pointer; font: inherit; }
  .tbtn { min-width: 44px; justify-content: center; padding: 0; }
  .dd select { min-height: 44px; border: none; background: transparent; color: inherit; font: inherit; }
  .dd.disabled { opacity: 0.5; cursor: not-allowed; }
  .badge { position: absolute; top: -6px; right: -6px; min-width: 18px; height: 18px; padding: 0 4px; border-radius: 9px; background: var(--text); color: var(--surface); font-size: 0.75rem; display: grid; place-items: center; }
  .dd-wrap { position: relative; }
  .menu { position: absolute; top: 100%; left: 0; margin-top: var(--s-2); z-index: 20; display: flex; flex-direction: column; min-width: 12em; padding: var(--s-2); border: 1px solid var(--text); border-radius: var(--s-2); background: var(--surface); }
  .opt { min-height: 44px; display: flex; align-items: center; gap: var(--s-2); padding: 0 var(--s-2); cursor: pointer; color: var(--text); }
</style>
