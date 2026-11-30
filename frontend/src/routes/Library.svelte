<script lang="ts">
  import { getApi } from "../lib/api/client";
  import { getRouter } from "../lib/ctx";
  import { itemHref } from "../lib/item/kinds";
  import { linkClick, inPageClick } from "../lib/router";
  import type { Match } from "../lib/router";
  import type { Kind, LibraryItem } from "../lib/api/client";
  import SelectBar from "../lib/components/SelectBar.svelte";
  import { resetAllGrids } from "../lib/stores/shared.svelte";
  import { selection } from "../lib/library/selection.svelte";
  import SectionRow from "../lib/components/SectionRow.svelte";
  import Tile from "../lib/components/Tile.svelte";
  import WallOverlay from "../lib/browse/WallOverlay.svelte";
  import { onePageGrid } from "../lib/browse/onePageGrid";
  import { parseOpen, openKey, withOpen } from "../lib/browse/overlayState";
  import { toasts } from "../lib/stores/toasts.svelte";
  import { onMount, untrack } from "svelte";
  import { SvelteURLSearchParams } from "svelte/reactivity";
  import { HUBS, loadHub, saveHub, hubKinds } from "../lib/library/hub";
  import type { Hub } from "../lib/library/hub";
  import { seedVideoQueue } from "../lib/item/rowQueue";
  import Button from "../lib/ui/Button.svelte";
  import DropdownMenu from "../lib/ui/DropdownMenu.svelte";
  import Skeleton from "../lib/ui/Skeleton.svelte";
  import EmptyState from "../lib/ui/EmptyState.svelte";
  import Icon from "../lib/components/Icon.svelte";
  import { buttonVariants } from "../lib/ui/variants";

  const ROW_PAGE_SIZE = 28;

  let { match }: { match: Match } = $props();

  const api = getApi();
  const router = getRouter();

  let h1: HTMLHeadingElement | undefined;

  onMount(() => {
    h1?.focus();
    return () => selection.clear();
  });

  const ROWS: { kind: Kind; title: string; seeAll: string }[] = [
    { kind: "images", title: "Images", seeAll: "/library/stash/images" },
    { kind: "videos", title: "Videos", seeAll: "/library/stash/videos" },
    { kind: "series", title: "Books", seeAll: "/library/stump/series" },
  ];

  type RowState = {
    status: "loading" | "done" | "error";
    items: LibraryItem[];
    total: number | null;
    next_page: number | null;
  };

  let rowStates = $state<Record<Kind, RowState>>({
    images: { status: "loading", items: [], total: null, next_page: null },
    videos: { status: "loading", items: [], total: null, next_page: null },
    series: { status: "loading", items: [], total: null, next_page: null },
    books: { status: "loading", items: [], total: null, next_page: null },
  });

  let notice = $state<string | null>(null);

  let hub = $state<Hub>(loadHub());
  const visibleRows = $derived(ROWS.filter((r) => hubKinds(hub, ROWS.map((x) => x.kind)).includes(r.kind)));

  const fav = $derived(match.query.get("favorite") === "true");
  const random = $derived(match.query.get("sort") === "random");
  const seedParam = $derived(match.query.get("seed"));
  const seed = $derived(
    random && seedParam && Number.isFinite(Number(seedParam)) ? Number(seedParam) : undefined,
  );

  async function loadRow(kind: Kind, signal?: AbortSignal) {
    rowStates[kind] = { status: "loading", items: [], total: null, next_page: null };
    try {
      const result = await api.list(
        kind,
        {
          page_size: ROW_PAGE_SIZE,
          favorite: fav ? true : undefined,
          sort: random ? "random" : undefined,
          seed,
        },
        signal,
      );
      if (signal?.aborted) return;
      rowStates[kind] = {
        status: "done",
        items: result.items ?? [],
        total: result.total ?? null,
        next_page: result.next_page ?? null,
      };
      if (result.notice?.message) notice = result.notice.message;
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      rowStates[kind] = { status: "error", items: [], total: null, next_page: null };
    }
  }

  $effect(() => {
    const controller = new AbortController();
    notice = null;
    for (const { kind } of visibleRows) {
      loadRow(kind, controller.signal);
    }
    return () => controller.abort();
  });

  const allEmpty = $derived(
    visibleRows.every(({ kind }) => rowStates[kind].status === "done" && rowStates[kind].items.length === 0),
  );

  function reloadRows() {
    resetAllGrids();
    for (const { kind } of visibleRows) loadRow(kind);
  }

  function toggleFav(value: boolean) {
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("sort");
    qs.delete("seed");
    if (value) qs.set("favorite", "true");
    else qs.delete("favorite");
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  // Every tap on Random shuffles with a new seed; the seed stays in the URL so paging is stable.
  function shuffle() {
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("favorite");
    qs.set("sort", "random");
    qs.set("seed", String(Math.floor(Math.random() * 1e8)));
    router.navigate(`${match.path}?${qs.toString()}`, { replace: true });
  }

  function setHub(h: Hub) {
    hub = h;
    saveHub(h);
  }

  function seeAllHref(base: string): string {
    if (random && seed !== undefined) return `${base}?sort=random&seed=${seed}`;
    return fav ? `${base}?favorite=true` : base;
  }

  // A video tile click queues the row's loaded items; further pages load as in See all.
  function queueVideos(rs: RowState) {
    const favorite = fav ? true : undefined;
    const sort = random ? "random" : undefined;
    seedVideoQueue(
      "row:library:videos:" + (fav ? "fav" : random ? "random:" + seed : "all"),
      rs.items,
      async (page, signal) => {
        const r = await api.list("videos", { page, page_size: ROW_PAGE_SIZE, favorite, sort, seed }, signal);
        return { items: r.items, total: r.total ?? null, next_page: r.next_page ?? null, page: r.page ?? null, pages: r.pages ?? null, page_size: r.page_size ?? null };
      },
      { total: rs.total, pageSize: ROW_PAGE_SIZE, hasNext: rs.next_page !== null },
    );
  }

  function onNav(e: MouseEvent) {
    linkClick(e, router);
  }

  // D-29 (flag on): a local image opens in the layer over a one-page list of its row; other kinds keep their pages.
  // The layer is in the URL (open=image:<id>), so Back closes it first. The list is the live row: delete and rate show in it.
  let localGrid: ReturnType<typeof onePageGrid> | null = $state(null);
  let openedByPush = false;
  const openId = $derived(parseOpen(match.query));
  function navOpen(key: string | null, replace: boolean) {
    const qs = withOpen(match.query, key);
    router.navigate(match.path + (qs ? `?${qs}` : ""), replace ? { replace: true } : undefined);
  }
  function openLocal(e: MouseEvent, item: LibraryItem, row: LibraryItem[]) {
    if (item.kind === "image" && inPageClick(e)) {
      e.preventDefault();
      localGrid = onePageGrid(row);
      openedByPush = true;
      navOpen(openKey(item.id), false);
      return;
    }
    onNav(e);
  }
  function closeLocal() {
    if (openedByPush) {
      openedByPush = false;
      history.back();
    } else {
      navOpen(null, true);
    }
  }
  $effect(() => {
    if (openId === null) {
      localGrid = null;
      return;
    }
    if (untrack(() => localGrid)) return;
    const rs = rowStates.images;
    if (rs.status === "loading") return;
    if (rs.items.some((i) => String(i.id) === openId)) localGrid = onePageGrid(rs.items);
    else navOpen(null, true);
  });
  const filterValue = $derived(random ? "random" : fav ? "favorites" : "all");
</script>

  <div class="@container min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
    <div class="flex min-w-0 flex-col gap-4 px-[var(--gutter)] py-6">
      <h1 class="sr-only" tabindex="-1" bind:this={h1}>Library</h1>
      <h2 class="m-0 hidden text-[28px] font-semibold lg:block">Library</h2>

      <div class="flex flex-wrap items-center gap-2">
        <div class="flex flex-wrap gap-2" role="group" aria-label="Source">
          {#each HUBS as h (h.id)}
            <Button variant="pill" class="px-4" aria-pressed={hub === h.id} onclick={() => setHub(h.id)}>{h.label}</Button>
          {/each}
        </div>
        <div class="ml-auto flex items-center gap-2">
          <SelectBar onchanged={reloadRows} />
          <DropdownMenu
            label="Filter"
            align="end"
            value={filterValue}
            class="rounded-full"
            options={[
              { value: "all", label: "All" },
              { value: "random", label: "Random" },
              { value: "favorites", label: "Favorites" },
            ]}
            onchange={(v) => (v === "random" ? shuffle() : toggleFav(v === "favorites"))}
          >
            {#snippet trigger(cur)}<Icon name={filterValue === "random" ? "rotate-ccw" : filterValue === "favorites" ? "heart" : "grid"} size={16} /><span>{cur}</span><Icon name="chevron-down" size={16} />{/snippet}
          </DropdownMenu>
        </div>
      </div>

      {#if notice}<p class="m-0 text-sm text-muted-foreground" role="status">{notice}</p>{/if}

      {#if allEmpty}
        <EmptyState title="Nothing here yet. Save something from Discover">
          {#snippet action()}
            <a class={buttonVariants({ variant: "outline" })} href="/" onclick={onNav}>Go to Discover</a>
          {/snippet}
        </EmptyState>
      {:else}
        {#each visibleRows as row (row.kind)}
          {@const rs = rowStates[row.kind]}
          <SectionRow
            wide={false}
            thumbRatio={row.kind === "series" ? 2 / 3 : row.kind === "videos" ? 16 / 9 : 2 / 3}
            title={row.title}
            count={rs.total}
            seeAllHref={seeAllHref(row.seeAll)}
            onnavigate={onNav}
            error={rs.status === "error" ? `Could not load ${row.title}` : null}
            onretry={() => loadRow(row.kind)}
          >
            {#if rs.status === "loading"}
              {#each Array.from({ length: 7 }, (_, i) => i) as i (i)}
                <Skeleton class={"bg-border " + (row.kind === "series" ? "aspect-[2/3]" : row.kind === "videos" ? "aspect-video" : "aspect-[2/3]")} />
              {/each}
            {:else}
              {#each rs.items as item (item.id)}
                <Tile item={item} href={itemHref(item)} onnavigate={(e) => { if (row.kind === "videos" && inPageClick(e)) queueVideos(rs); openLocal(e, item, rs.items); }} landscape selectable rowRatio={row.kind === "series" ? "2 / 3" : row.kind === "videos" ? "16 / 9" : "2 / 3"} />
              {/each}
            {/if}
          </SectionRow>
        {/each}
      {/if}
    </div>
  </div>

{#if openId !== null && localGrid}
  <WallOverlay
    id={openId}
    grid={localGrid}
    perPage={localGrid.items.length || 1}
    api={api}
    toasts={toasts}
    onstep={(id) => navOpen(openKey(id), true)}
    onclose={closeLocal}
  />
{/if}

<style>
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
  }

  .notice {
    margin: 0;
    font-size: 0.875rem;
    color: var(--muted);
  }
</style>
