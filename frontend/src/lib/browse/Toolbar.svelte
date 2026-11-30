<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import FilterSheet from "./FilterSheet.svelte";
  import FilterPanel from "./FilterPanel.svelte";
  import PanelPopover from "./PanelPopover.svelte";
  import Button from "../ui/Button.svelte";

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

  let vw = $state(1024);
  let sheet = $state(false);
  let open = $state(false);

  const phone = $derived(vw < 720);
  const show = $derived(sorts.length > 1 || ratings.length > 0 || favorites);
  const count = $derived((sort ? 1 : 0) + (rating.length ? 1 : 0) + (favorites && favorite ? 1 : 0));
</script>

<svelte:window bind:innerWidth={vw} />

{#snippet badge()}
  <Icon name="sliders" />
  {#if count > 0}<span class="absolute -right-1.5 -top-1.5 grid size-[18px] place-items-center rounded-full bg-primary text-xs text-primary-foreground" data-testid="filter-badge">{count}</span>{/if}
{/snippet}

{#if show}
  {#if phone}
    <Button variant="pill" size="icon" class="relative" aria-label="Filters" aria-haspopup="dialog" onclick={() => (sheet = true)}>
      {@render badge()}
    </Button>
    {#if sheet}
      <FilterSheet {sort} {rating} {sorts} {ratings} {orderBlocked} {favorites} {favorite} {onfavorite} onapply={(n) => { sheet = false; onapply(n); }} onclose={() => (sheet = false)} />
    {/if}
  {:else}
    <PanelPopover bind:open label="Filters" trigger={badge}>
      <FilterPanel {sort} {rating} {sorts} {ratings} {orderBlocked} {favorites} {favorite} {onapply} {onfavorite} />
    </PanelPopover>
  {/if}
{/if}
