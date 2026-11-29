<script lang="ts">
  import { onMount, tick, untrack } from "svelte";
  import { getApi } from "../lib/api/client";
  import { getRouter, findJobs } from "../lib/ctx";
  import { itemHref, toPlural } from "../lib/item/kinds";
  import { toasts } from "../lib/stores/toasts.svelte";
  import { createSearch } from "../lib/stores/search.svelte";
  import { createMergedRow } from "../lib/stores/mergedRow.svelte";
  import { options } from "../lib/stores/options.svelte";
  import { placement } from "../lib/stores/placement.svelte";
  import { sfw } from "../lib/stores/sfw.svelte";
  import { tappedSite, firstTapped } from "../lib/stores/tappedSite.svelte";
  import { readSites, writeSites, readAll, writeAll } from "../lib/stores/siteMemory";
  import { parseSearchParams, buildSearchParams, serialiseQuery, commitText, nhentaiIdOf, filterChips, effectiveSites, orderedSites, SITE_ORDER, DEFAULT_SITES } from "../lib/query";
  import type { SearchState, SiteId } from "../lib/query";
  import { hrefOf, linkClick, inPageClick, webItemHref } from "../lib/router";
  import { seedVideoQueue } from "../lib/item/rowQueue";
  import type { Section } from "../lib/api/client";
  import type { Match } from "../lib/router";
  import type { LibraryItem, WebItem } from "../lib/api/client";
  import { parseOpen, openKey, withOpen } from "../lib/browse/overlayState";
  import Icon from "../lib/components/Icon.svelte";
  import ChipField from "../lib/components/ChipField.svelte";
  import SiteMarks from "../lib/components/SiteMarks.svelte";
  import FilterPanel from "../lib/components/FilterPanel.svelte";
  import SectionRow from "../lib/components/SectionRow.svelte";
  import MergedRow from "../lib/components/MergedRow.svelte";
  import Tile from "../lib/components/Tile.svelte";
  import Button from "../lib/ui/Button.svelte";
  import Skeleton from "../lib/ui/Skeleton.svelte";
  import EmptyState from "../lib/ui/EmptyState.svelte";
  import { saveWebItem } from "../lib/web/saveFlow";
  import { restoreSaved } from "../lib/web/restoreSaved";
  import WallOverlay from "../lib/browse/WallOverlay.svelte";
  import { onePageGrid } from "../lib/browse/onePageGrid";
  import { parseWeb, withWeb, webTileHref, fetchWebPost } from "../lib/browse/webOpen";

  let { match }: { match: Match } = $props();

  const api = getApi();
  const router = getRouter();
  const search = createSearch(api);
  const mergedRow = createMergedRow(api);
  const jobsStore = findJobs();
  $effect(() => {
    if (jobsStore) search.settle(jobsStore.items);
  });

  const hidden = $derived(options.values?.hidden_sites ?? []);
  // The address keeps the saved sites; a hidden one is only left out of what is shown and searched.
  // A sites or all param in the address wins; without one, the pills last chosen on this device apply.
  // A device that remembers sites but never saw All keeps its site choice (no All).
  const saved = $derived.by(() => {
    const parsed = parseSearchParams("?" + match.query.toString());
    if (match.query.has("sites") || match.query.has("all")) return parsed;
    const sites = readSites();
    return { ...parsed, sites: sites ?? parsed.sites, all: readAll() ?? sites === undefined };
  });
  // The saved site order sets the order of the site rows; the address keeps the fixed order.
  const siteOrder = $derived(orderedSites(options.values?.site_order));
  const names = $derived(options.values?.site_names ?? true);
  const query = $derived({
    ...saved,
    sites: firstTapped(
      siteOrder.filter((id) => effectiveSites(saved.sites, hidden).includes(id)),
      tappedSite.id,
      options.values?.tapped_first ?? false,
    ),
  });

  // The merged row: All on, no query, and at least 2 rail sites (the sites not hidden in Options).
  const rail = $derived(siteOrder.filter((id) => !hidden.includes(id)));
  const mergedMode = $derived(!!query.all && query.pill === "all" && query.chips.length === 0 && rail.length >= 2);

  // Chip edits stay in a draft until the user runs the search.
  let draftChips = $derived(query.chips);
  let pending = $state("");
  const dirty = $derived(pending.trim() !== "" || serialiseQuery(draftChips) !== serialiseQuery(query.chips));

  let first = true;
  let lastSafe: boolean | undefined;
  $effect(() => {
    // The server drops the safe-mode posts, so a toggle sends the same query again.
    const safe = sfw?.on ?? false;
    const toggled = lastSafe !== undefined && safe !== lastSafe;
    lastSafe = safe;
    // The merged row has its own request: no /api/search call (no sections).
    search.run(mergedMode ? { ...query, sites: [] } : query, { immediate: first || toggled, force: toggled });
    first = false;
  });

  // The merged row loads while it shows; a pill tap away stops the wait (the backend call goes on and fills its cache).
  let lastMergedSafe: boolean | undefined;
  $effect(() => {
    const safe = sfw?.on ?? false;
    const on = mergedMode;
    const key = `merged:${rail.join(",")}:${safe ? "safe" : "open"}`;
    const toggled = lastMergedSafe !== undefined && safe !== lastMergedSafe;
    lastMergedSafe = safe;
    untrack(() => {
      // Safe mode off: the shown tiles are safe too, so they stay until the open answer replaces them.
      if (on) mergedRow.load({ key, force: toggled, keep: toggled && !safe });
      else mergedRow.abort();
    });
  });

  let h1: HTMLHeadingElement | undefined;
  // Phone portrait pins the field row at the bottom; landscape (short height) pins it at the top.
  let phone = $state(false);
  let landscape = $state(false);
  onMount(() => {
    h1?.focus();
    const off: (() => void)[] = [];
    if (typeof window.matchMedia === "function") {
      const watch = (q: string, set: (v: boolean) => void) => {
        const mq = window.matchMedia(q);
        set(mq.matches);
        const on = (e: { matches: boolean }) => set(e.matches);
        mq.addEventListener("change", on);
        off.push(() => mq.removeEventListener("change", on));
      };
      watch("(max-width: 719px)", (v) => (phone = v));
      watch("(max-height: 500px)", (v) => (landscape = v));
    }
    return () => {
      off.forEach((f) => f());
      search.cancel();
    };
  });

  let filterOpen = $state(false);
  let fibEl: HTMLButtonElement | undefined;

  function closeFilters(): void {
    filterOpen = false;
    void tick().then(() => fibEl?.focus());
  }
  const chips = $derived(filterChips(query));

  function navigateState(next: SearchState): void {
    writeSites(next.sites);
    writeAll(!!next.all);
    router.navigate("/" + buildSearchParams(next), { replace: true });
  }

  function handleChipsChange(chips: typeof query.chips): void {
    draftChips = chips;
  }

  // A lone book id (typed, or the only chip) opens the nhentai book page; with other chips it stays a chip.
  function bookIdNow(): string | null {
    if (draftChips.length === 0) return nhentaiIdOf(pending);
    if (draftChips.length === 1 && !pending.trim()) return nhentaiIdOf(draftChips[0].raw);
    return null;
  }

  function openBook(id: string): void {
    pending = "";
    router.navigate("/web/nhentai/" + id);
  }

  function interceptEnter(): boolean {
    const id = bookIdNow();
    if (!id) return false;
    openBook(id);
    return true;
  }

  function runSearch(): void {
    if (!dirty) return;
    const id = bookIdNow();
    if (id) return openBook(id);
    const next = pending.trim() ? commitText(draftChips, pending) : draftChips;
    pending = "";
    navigateState({ ...saved, chips: next });
  }

  function handlePillChange(pill: typeof query.pill): void {
    navigateState({ ...saved, pill });
  }

  // Build from the saved state so hidden sites stay, and keep the unsaved draft chips and pending text.
  function removeFilterChip(change: Partial<typeof query>): void {
    const draft = draftChips;
    const keep = change.sites;
    const next = keep ? { ...saved, sites: saved.sites.filter((id) => hidden.includes(id) || keep.includes(id)) } : { ...saved, ...change };
    navigateState(next);
    void tick().then(() => {
      draftChips = draft;
    });
  }

  function clearFilters(): void {
    navigateState({ ...saved, pill: "all", sites: DEFAULT_SITES, all: true });
  }

  function handleSitesChange(sites: SiteId[]): void {
    const kept = sites.length ? saved.sites.filter((id) => hidden.includes(id)) : [];
    navigateState({ ...saved, all: false, sites: SITE_ORDER.map((d) => d.id).filter((id) => kept.includes(id) || sites.includes(id)) });
  }

  // All is exclusive: the site selection shows empty and stays in memory for the next site tap.
  function handleAll(): void {
    navigateState({ ...saved, all: true });
  }

  function tileSaveState(item: WebItem): "idle" | "queued" | "in_library" {
    const s = search.saveStateOf(item)?.state;
    if (s === "queued") return "queued";
    if (s === "in_library") return "in_library";
    return "idle";
  }

  function tileSavedHref(item: WebItem): string | undefined {
    const ss = search.saveStateOf(item);
    if (ss?.state === "in_library") {
      if (ss.ref) return `/item/${toPlural(ss.ref.kind) ?? ss.ref.kind}/${ss.ref.id}`;
      const saved = (item as Record<string, unknown>).saved;
      if (saved && typeof saved === "object" && "kind" in saved && "id" in saved) {
        const ref = saved as { kind: string; id: string };
        return `/item/${toPlural(ref.kind) ?? ref.kind}/${ref.id}`;
      }
    }
    const saved = (item as Record<string, unknown>).saved;
    if (saved && typeof saved === "object" && "kind" in saved && "id" in saved) {
      const ref = saved as { kind: string; id: string };
      return `/item/${toPlural(ref.kind) ?? ref.kind}/${ref.id}`;
    }
    return undefined;
  }

  let lightbox: WebItem | null = $state(null);

  // The address names the open post (replace, no history entries); a new tab opens it from there.
  function setWebParam(key: string | null) {
    const qs = withWeb(match.query, key);
    if (qs !== match.query.toString()) router.navigate(match.path + (qs ? `?${qs}` : ""), { replace: true });
  }
  function openWeb(item: WebItem) {
    lightbox = item;
    setWebParam(item.source + ":" + item.post_id);
  }
  // D-29 (flag on): a local image opens in the layer over a one-page list of its row; other kinds keep their pages.
  // The layer is in the URL (open=image:<id>), so Back closes it first. The list is the live row: delete and rate show in it.
  let localGrid: ReturnType<typeof onePageGrid> | null = $state(null);
  let localSection: string | null = null;
  let openedByPush = false;
  const openId = $derived(parseOpen(match.query));
  function navOpen(key: string | null, replace: boolean) {
    const qs = withOpen(match.query, key);
    router.navigate(match.path + (qs ? `?${qs}` : ""), replace ? { replace: true } : undefined);
  }
  function openLocal(e: MouseEvent, item: LibraryItem | WebItem, sectionId: string) {
    if ("kind" in item && item.kind === "image" && inPageClick(e)) {
      e.preventDefault();
      localSection = sectionId;
      openedByPush = true;
      navOpen(openKey(item.id), false);
      return;
    }
    linkClick(e, router);
  }
  function closeLocal() {
    if (openedByPush) {
      openedByPush = false;
      history.back();
    } else {
      navOpen(null, true);
    }
  }
  function sectionImages(sectionId: string | null): LibraryItem[] {
    const items = sectionId ? (search.sections[sectionId]?.section?.items ?? []) : [];
    return items.filter((i): i is LibraryItem => "kind" in i && i.kind === "image");
  }
  $effect(() => {
    if (openId === null) {
      localGrid = null;
      return;
    }
    const sid = untrack(() => localSection) ?? Object.keys(search.sections).find((k) => sectionImages(k).some((i) => String(i.id) === openId)) ?? null;
    const rows = sectionImages(sid);
    if (rows.some((i) => String(i.id) === openId)) {
      localSection = sid;
      localGrid = onePageGrid(rows);
    } else if (!untrack(() => localGrid) && Object.values(search.sections).every((e) => e.status !== "loading")) {
      navOpen(null, true);
    }
  });
  function closeWeb() {
    lightbox = null;
    setWebParam(null);
  }

  const rawWeb = $derived(parseWeb(match.query));
  let webTried: string | null = null;
  $effect(() => {
    const ref = rawWeb;
    if (!ref) { webTried = null; return; }
    if (search.loading || mergedRow.status === "loading") return;
    if (lightbox && lightbox.source === ref.source && lightbox.post_id === ref.postId) return;
    const hit = [...Object.values(search.sections).flatMap((e) => (e.section?.items ?? [])), ...mergedRow.items]
      .find((i): i is WebItem => "post_id" in i && i.source === ref.source && i.post_id === ref.postId);
    if (hit) { lightbox = hit; return; }
    const key = ref.source + ":" + ref.postId;
    if (webTried === key) return;
    webTried = key;
    fetchWebPost(api, ref).then((w) => {
      if (parseWeb(match.query)?.postId !== ref.postId) return;
      if (w) lightbox = w;
      else {
        toasts.push({ kind: "error", message: "Post not available" });
        setWebParam(null);
      }
    });
  });

  const lightboxSaveState = $derived(
    lightbox ? (search.saveStateOf(lightbox)?.state ?? "idle") : "idle"
  );
  const lightboxSavedHref = $derived(
    lightbox ? tileSavedHref(lightbox) : undefined
  );

  function doSave(item: WebItem): Promise<void> {
    return saveWebItem(
      { ask: (i) => placement.ask(i), save: (i, p) => search.save(i, p), toast: (t) => toasts.push(t), restore: restoreSaved({ api, navigate: (h) => router.navigate(h), toast: (t) => toasts.push(t) }) },
      item,
    );
  }

  const noResults = $derived(
    Object.keys(search.sections).length > 0 &&
      Object.values(search.sections).every(
        (entry) =>
          entry.status === "done" &&
          (!entry.section || (entry.section as { items?: unknown[] }).items?.length === 0)
      )
  );

  // The store builds the rows in query order: site rows come first in the pill order, library rows below.
  // A video tile click queues the row's loaded items; further pages load as in See all.
  function queueVideos(section: Section | null | undefined) {
    const q = serialiseQuery(query.chips);
    const pageSize = section?.page_size ?? undefined;
    seedVideoQueue(
      "row:discover:videos:" + q,
      section?.items ?? [],
      async (page, signal) => {
        const r = await api.search({ q, sources: ["stash_videos"], page, page_size: pageSize }, signal);
        const s = r.sections?.find((x: { id: string }) => x.id === "stash_videos");
        return { items: s?.items ?? [], total: s?.total ?? null, next_page: s?.next_page ?? null, pages: s?.pages ?? null, page_size: s?.page_size ?? null };
      },
      { total: section?.total ?? null, pageSize: pageSize ?? null, hasNext: section?.next_page != null },
    );
  }

  const orderedSections = $derived(Object.entries(search.sections));

  const SKELETONS = Array.from({ length: 6 }, (_, i) => i);

  const pinned = $derived(phone && !landscape);
  function rowRatio(id: string): string {
    return id === "stash_videos" ? "16 / 9" : "2 / 3";
  }
  function thumbRatioOf(id: string, items: readonly unknown[] | undefined): number {
    if (items?.[0] && "post_id" in (items[0] as object)) return 3 / 4;
    return id === "stash_videos" ? 16 / 9 : 2 / 3;
  }
</script>

<div class="@container flex min-h-[calc(100dvh-6.5rem)] flex-col bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
  <header class={pinned || landscape ? "contents" : "sticky top-12 z-30 flex flex-col gap-2 border-b border-border bg-background px-[var(--gutter)] py-3"}>
    <h1 class="sr-only" tabindex="-1" bind:this={h1}>Discover</h1>
    <div class={pinned || landscape ? "px-3 pt-2" : ""}>
      <SiteMarks sites={mergedMode ? [] : query.sites} all={rail.length >= 2 ? mergedMode : undefined} onall={handleAll} onsites={handleSitesChange} {hidden} order={siteOrder} ontap={(id) => (tappedSite.id = id)} onreorder={(o) => options.set({ site_order: o })} {names} />
    </div>
    <div
      class={pinned
        ? "fixed inset-x-0 bottom-[calc(3.5rem+env(safe-area-inset-bottom,0px))] z-30 border-t border-border bg-background px-3 py-2"
        : landscape
          ? "sticky top-12 z-30 border-b border-border bg-background px-3 py-2"
          : ""}
    >
      <div class="flex items-center gap-2">
        <div class="min-w-0 flex-1">
          <ChipField bind:pending chips={draftChips} onchange={handleChipsChange} onsubmit={runSearch} intercept={interceptEnter}>
            {#snippet trailing()}
              <button
                class={"relative ml-auto grid size-11 flex-none place-items-center rounded-full border-0 bg-transparent p-0 hover:bg-border focus-visible:outline-2 focus-visible:outline-ring " + (chips.length ? "text-primary!" : "text-muted-foreground!")}
                bind:this={fibEl}
                type="button"
                aria-label={chips.length ? `Filters (${chips.length} set)` : "Filters"}
                aria-expanded={filterOpen}
                onclick={() => (filterOpen = true)}
              >
                <Icon name="sliders" size={20} />
                {#if chips.length}<b class="absolute right-0.5 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-primary px-1 text-[10px] font-semibold text-primary-foreground">{chips.length}</b>{/if}
              </button>
            {/snippet}
          </ChipField>
        </div>
        <Button variant="default" size="icon" class="rounded-full" aria-label="Search" onclick={runSearch}><Icon name="search" size={20} /></Button>
      </div>
    </div>
    {#if chips.length}
      <div class={"flex items-center gap-1 overflow-x-auto [scrollbar-width:none] " + (pinned || landscape ? "px-3" : "")} role="group" aria-label="Active filters">
        {#each chips as c (c.key)}
          <span class="inline-flex min-h-9 flex-none items-center whitespace-nowrap rounded-pill bg-accent pl-3 text-[13px] text-primary!">
            {c.label}
            <button type="button" class="grid size-11 place-items-center rounded-full border-0 bg-transparent p-0 text-inherit! hover:bg-border focus-visible:outline-2 focus-visible:outline-ring" aria-label="Remove {c.label}" onclick={() => removeFilterChip(c.remove)}>
              <Icon name="x" size={14} />
            </button>
          </span>
        {/each}
      </div>
    {/if}
  </header>

  <main class={"flex min-w-0 flex-1 flex-col gap-6 px-[var(--gutter)] py-4 " + (pinned ? "pb-24" : "")}>
    {#if search.banner}
      <div class="flex items-center justify-between gap-2 rounded-lg bg-destructive/15 p-3 text-sm text-destructive" role="alert">
        <span>Search failed</span>
        <Button variant="destructive" onclick={() => search.retryAll()}>Retry</Button>
      </div>
    {/if}

    {#if mergedMode}
      <MergedRow
        items={mergedRow.items}
        status={mergedRow.status}
        error={mergedRow.error}
        hidden={mergedRow.hidden}
        onretry={() => mergedRow.retry()}
        onnavigate={(e) => linkClick(e, router)}
        tileHref={(item) => webItemHref(item.source, item.post_id) ?? webTileHref(match.path, match.query, item)}
        saveState={tileSaveState}
        savedHref={tileSavedHref}
        onsave={doSave}
        onopen={(item) => { const h = webItemHref(item.source, item.post_id); if (h) router.navigate(h); else openWeb(item); }}
      />
    {/if}

    {#each orderedSections as [id, entry] (id)}
      {#if entry.status === "loading"}
        <div class="flex flex-col gap-2" aria-busy="true">
          <Skeleton class="h-6 w-30 bg-border" />
          <div class="flex gap-2 overflow-hidden">
            {#each SKELETONS as s (s)}
              <Skeleton class={"w-40 flex-none bg-border " + (id === "stash_videos" ? "aspect-video" : "aspect-[3/4]")} />
            {/each}
          </div>
        </div>
      {:else if entry.status === "error" || (entry.section && (entry.section as { items?: unknown[] }).items?.length)}
        <SectionRow
          thumbRatio={thumbRatioOf(id, entry.section?.items)}
          title={(entry.section as { title?: string })?.title ?? id}
          count={(entry.section as { total?: number })?.total}
          seeAllHref={id === "stump_books" ? hrefOf("/library/stump/series") : hrefOf("/see-all", { source: id, q: serialiseQuery(query.chips) })}
          hidden={(entry.section as { hidden?: number })?.hidden}
          rulesHref="/rules"
          error={entry.error}
          wide={id === "stash_videos"}
          onretry={() => search.retrySection(id)}
          onnavigate={(e) => linkClick(e, router)}
        >
          {#each (entry.section?.items ?? []) as item (("post_id" in item) ? item.source + ":" + item.post_id : item.kind + ":" + item.id)}{#if "post_id" in item}<Tile item={item} href={webItemHref(item.source, item.post_id) ?? webTileHref(match.path, match.query, item)} saveState={tileSaveState(item)} savedHref={tileSavedHref(item)} onsave={() => doSave(item)} onopen={() => { const h = webItemHref(item.source, item.post_id); if (h) router.navigate(h); else openWeb(item); }} />{:else}<Tile item={item} href={itemHref(item)} landscape={id === "stash_videos"} rowRatio={rowRatio(id)} onnavigate={(e) => { if (id === "stash_videos" && inPageClick(e)) queueVideos(entry.section); openLocal(e, item, id); }} />{/if}{/each}
        </SectionRow>
      {/if}
    {/each}

    {#if noResults}
      <EmptyState title="No results" text="Remove a tag or add a source." />
    {/if}
  </main>
</div>

{#if filterOpen}
  <FilterPanel
    pill={query.pill}
    sites={query.sites}
    {hidden}
    onpill={handlePillChange}
    onsites={handleSitesChange}
    onclear={clearFilters}
    onclose={closeFilters}
    phone={pinned}
  />
{/if}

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

{#if lightbox}
  <WallOverlay
    id=""
    grid={onePageGrid([])}
    perPage={1}
    api={api}
    toasts={toasts}
    onstep={() => {}}
    onclose={closeWeb}
    web={{
      item: lightbox,
      saveState: lightboxSaveState,
      savedHref: lightboxSavedHref,
      onsave: () => { if (lightbox) doSave(lightbox); },
    }}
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
    clip: rect(0 0 0 0);
    white-space: nowrap;
    border: 0;
  }

  .page {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }

  .header {
    position: sticky;
    top: 0;
    background: var(--legacy-bg);
    z-index: 100;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 12px 16px;
    border-bottom: 1px solid var(--legacy-line);
  }

  .search-row :global(.field) {
    flex: 1;
    min-width: 0;
  }

  /* Phone portrait: only the field row is pinned, at the bottom. Landscape: pinned at the top. */
  .page.phone .header,
  .page.landscape .header {
    display: contents;
  }
</style>
