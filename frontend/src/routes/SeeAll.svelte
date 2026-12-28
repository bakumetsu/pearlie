<script lang="ts" module>
  import type { SourceFilters } from "../lib/api/client";

  // Kept across mounts: a remount that starts with no caps reads a site Order (Popular today) as unknown, changes the list key and drops the kept grid with its scroll place.
  let capsCache: Record<string, SourceFilters> = {};
  // The scroll-restoration mode the page had before any list took it over; a list left for a tile keeps "manual" (see below).
  let baseRestoration: History["scrollRestoration"] | null = null;
</script>

<script lang="ts">
  import { untrack, tick } from "svelte";
  import { getApi } from "../lib/api/client";
  import { getRouter, findJobs } from "../lib/ctx";
  import { settleQueued } from "../lib/web/saveFlow";
  import { linkClick, webItemHref } from "../lib/router";
  import type { Match } from "../lib/router";
  import { SITE_ORDER } from "../lib/query";
  import type { Kind, WebItem, LibraryItem } from "../lib/api/client";
  import { ApiError as ApiErrorClass } from "../lib/api/client";
  import { gridFor } from "../lib/stores/shared.svelte";
  import { sfw } from "../lib/stores/sfw.svelte";
  import { setSeeAllTitle } from "../lib/shell/nav";
  import Button from "../lib/ui/Button.svelte";
  import IconButton from "../lib/ui/IconButton.svelte";
  import { toasts } from "../lib/stores/toasts.svelte";
  import { onMount } from "svelte";
  import { restoreSaved } from "../lib/web/restoreSaved";
  import SelectBar from "../lib/components/SelectBar.svelte";
  import { selection } from "../lib/library/selection.svelte";
  import { SvelteURLSearchParams } from "svelte/reactivity";
  import { viewSettings } from "../lib/stores/viewSettings.svelte";
  import { options } from "../lib/stores/options.svelte";
  import { placement } from "../lib/stores/placement.svelte";
  import { pageOf, remapPage, rangeText } from "../lib/browse/pager";
  import type { Mode } from "../lib/browse/layout";
  import ResultsGrid from "../lib/browse/ResultsGrid.svelte";
  import Pager from "../lib/browse/Pager.svelte";
  import ViewBar from "../lib/browse/ViewBar.svelte";
  import WallOverlay from "../lib/browse/WallOverlay.svelte";
  import Toolbar from "../lib/browse/Toolbar.svelte";
  import SeeAllSearch from "../lib/browse/SeeAllSearch.svelte";
  import { cachedSearch, clearSearchAnswers, searchBatch } from "../lib/stores/search.svelte";
  import { nextAutohide } from "../lib/browse/autohide";
  import { parseOrder, parseRating } from "../lib/browse/filters";
  import { parseOpen, openKey, withOpen, findTile } from "../lib/browse/overlayState";
  import { readPlace, writePlace, atOfKey } from "../lib/browse/urlPlace";
  import { parseWeb, webKey as webRefKey, withWeb, webTileHref, fetchWebPost } from "../lib/browse/webOpen";

  let { match }: { match: Match } = $props();

  const api = getApi();
  const router = getRouter();

  let h1: HTMLHeadingElement | undefined;
  let notice = $state<string | null>(null);

  $effect(() => () => selection.clear());

  onMount(() => {
    h1?.focus();
    selection.clear();
    viewSettings.load(api);
    // Capability list for the toolbar. No answer yet or a failed call: no Order/Rating controls, plain list.
    api.searchFilters().then((f) => { capsCache = f; filterCaps = f; }).catch(() => {});
  });

  let filterCaps = $state<Record<string, SourceFilters>>(capsCache);

  const source = $derived.by(() => {
    switch (match.name) {
      case "library_images": return "stash_images";
      case "library_videos": return "stash_videos";
      case "library_series": return "stump_series";
      case "library_books": return "stump_books";
      default: return match.query.get("source") ?? "";
    }
  });

  const q = $derived(match.query.get("q") ?? "");
  const sort = $derived(match.query.get("sort") ?? "");
  const favorite = $derived(match.query.get("favorite") === "true");
  const caps = $derived(filterCaps[source]);
  const rawOrder = $derived(parseOrder(match.query.get("order"), caps?.order ?? undefined));
  const rating = $derived(parseRating(match.query.get("rating"), caps?.rating ?? undefined));
  const seed = $derived(match.query.get("seed") ?? undefined);
  const page = $derived(pageOf(match.query.get("page")));
  let vw = $state(1024);
  const wide = $derived(vw >= 720);
  const vs = $derived(viewSettings.get(source));
  // The merged list is always infinite: no total, no pager.
  const merged = $derived(source === "merged");
  const infinite = $derived(merged || (options.values?.infinite_scroll ?? false));
  let sentinelEl = $state<HTMLElement | null>(null);
  let pagerEl = $state<HTMLSelectElement | HTMLInputElement | null>(null);

  function sourceToKind(s: string): Kind | null {
    if (s === "stash_images") return "images";
    if (s === "stash_videos") return "videos";
    if (s === "stump_series") return "series";
    if (s === "stump_books") return "books";
    return null;
  }

  const kind = $derived(sourceToKind(source));
  const isLibrary = $derived(kind !== null);

  const title = $derived.by(() => {
    switch (source) {
      case "stash_images": return "Images";
      case "stash_videos": return "Videos";
      case "stump_series": return "Books";
      case "stump_books": return "Books";
      case "merged": return "Latest from your sites";
      default: return source || "Results";
    }
  });

  $effect(() => {
        setSeeAllTitle(title);
    return () => setSeeAllTitle("");
  });

  const grid = $derived(gridFor(kind));
  const rangeLine = $derived(infinite ? "" : rangeText({ page: grid.page, perPage: vs.per_page, shown: grid.items.length, total: grid.total }));

  const wallMode = $derived(source === "stash_images" && (vs.mode === "wall" || vs.mode === "masonry"));
  const rawOpen = $derived(parseOpen(match.query));
  const openId = $derived(wallMode && viewSettings.ready ? rawOpen : null);
  const isOpen = $derived(openId !== null);
  // Infinite booru/nhentai lists keep `page` and `at` (the top tile) in the URL; library lists and the merged list do not.
  const placeList = $derived(infinite && !isLibrary && !merged && source !== "");
  // The tile named by `at` when the list opened from the URL; scrolled to once, after the grid is ready.
  let pendingAt: string | null = null;
  let openedByPush = false;
  let openedPage = 0;
  let lastOpenId = "";
  $effect(() => { if (openId) lastOpenId = openId; });

  function navQuery(qs: string, replace: boolean) {
    router.navigate(match.path + (qs ? `?${qs}` : ""), replace ? { replace: true } : undefined);
  }
  function openItem(item: LibraryItem) {
    openedByPush = true;
    openedPage = grid.page;
    navQuery(withOpen(match.query, openKey(item.id)), false);
  }
  function onStep(id: string) {
    navQuery(withOpen(match.query, openKey(id)), true);
  }
  // Close after a page crossing: pop the opening entry, then replace it with the current page without `open`.
  let pendingCloseQuery = $state<string | null>(null);
  function closeOverlay() {
    if (openedByPush && grid.page === openedPage) {
      openedByPush = false;
      history.back();
    } else if (openedByPush) {
      openedByPush = false;
      pendingCloseQuery = withOpen(match.query, null);
      history.back();
    } else {
      openedByPush = false;
      navQuery(withOpen(match.query, null), true);
    }
  }

  // Pending close: popstate lands on the opening entry (no `open`, old page); replace it with the
  // wanted query. The grid effects skip while pendingCloseQuery is set; it is cleared only once
  // match.query equals it, so the skip never depends on effect order.
  $effect(() => {
    const path = match.path;
    const cur = match.query.toString();
    if (pendingCloseQuery === null) return;
    const want = new SvelteURLSearchParams(pendingCloseQuery).toString();
    if (cur === want) { pendingCloseQuery = null; return; }
    if (parseOpen(match.query) !== null) return;
    router.navigate(path + (want ? `?${want}` : ""), { replace: true });
  });

  // Stale param: remove open key when not applicable
  $effect(() => {
    if (!viewSettings.ready) return;
    if (rawOpen !== null && openId === null) navQuery(withOpen(match.query, null), true);
  });

  // Scroll lock and focus return (depends on isOpen only, not openId)
  $effect(() => {
    if (!isOpen) return;
    const y = window.scrollY;
    document.documentElement.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = "";
      window.scrollTo(0, y);
      const id = lastOpenId;
      // The tile may be out of the window: scroll it into range first, then it can be found and focused.
      gridEl?.scrollToKey(openKey(id));
      tick().then(() => { const tile = findTile(document, openKey(id)); tile?.scrollIntoView?.({ block: "nearest" }); tile?.focus(); });
    };
  });

  const orderOptions = $derived(caps?.order ?? []);
  const ratingOptions = $derived(caps?.rating ?? []);
  const blockedAt = $derived(caps?.order_blocked_when ?? null);
  const orderBlocked = $derived(blockedAt !== null && q.trim().split(/\s+/).filter(Boolean).length >= blockedAt);
  const ratingKey = $derived(rating.join(","));
  // A blocked Order is off for the request and the chip; the URL keeps the pick for when the words shrink.
  const order = $derived(orderBlocked ? "" : rawOrder);
  // One Sort control: library lists use `sort`, web lists use `order`. stump_series has no caps row yet, so the library falls back to the fixed list.
  const sortOptions = $derived(isLibrary ? (caps?.sort?.length ? caps.sort : ["newest", "rating", "random"]) : orderOptions);
  const sortValue = $derived(isLibrary ? sort : order);
  const favoritesAvail = $derived(isLibrary && (caps?.favorite ?? true));

  // Web lists belong to the Discover batch that was current when they opened; library lists have no batch.
  const batchKey = $derived(sourceToKind(source) ? "" : String(searchBatch()));
  const listKey = $derived(
    [batchKey, source, q, sort, favorite ? "1" : "0", order, ratingKey, seed ?? "", String(vs.per_page), infinite ? "inf" : "pg", sfw?.on ? "safe" : "open"].join("|"),
  );

  $effect(() => {
    if (!viewSettings.ready || !options.ready) return;
    if (pendingCloseQuery !== null) return;
    const inf = infinite;
    const k = sourceToKind(source);
    const src = source;
    const qq = q;
    const srt = sort;
    const fav = favorite;
    const sd = seed;
    const ord = order;
    const rat = ratingKey ? ratingKey.split(",") : [];
    const pp = vs.per_page;
    const adopt = untrack(() => grid.listKey === listKey && grid.status === "done" && grid.takeCrossed());
    // Infinite mode has no pager. A web list starts at the URL page (read once, untracked: a URL write must not reopen
    // the list) unless the grid is kept, which wins; other lists start at page 1 (the URL sync below drops ?page=).
    const web = !k && src !== "merged" && src !== "";
    const kept = untrack(() => grid.listKey === listKey);
    const place = inf && web && !kept ? untrack(() => readPlace(match.query)) : null;
    if (!kept) pendingAt = place?.at ? src + ":" + place.at : null;
    const pg = inf ? (web ? (kept ? untrack(() => grid.page) : (place?.page ?? 1)) : 1) : adopt ? untrack(() => grid.page) : page;

    if (k) {
      const loader = async (p: number, signal: AbortSignal) => {
        const r = await api.list(
          k,
          {
            page: p,
            page_size: pp,
            q: qq || undefined,
            sort: (srt || undefined) as "newest" | "rating" | "random" | undefined,
            favorite: fav ? true : undefined,
            seed: srt === "random" && sd && Number.isFinite(Number(sd)) ? Number(sd) : undefined,
          },
          signal,
        );
        if (!signal.aborted) notice = r.notice?.message ?? null;
        return { items: r.items, total: r.total ?? null, next_page: r.next_page ?? null, page: r.page ?? null, pages: r.pages ?? null, page_size: r.page_size ?? null, stats: r.stats ?? null };
      };
      untrack(() => { grid.setAccumulate(inf); grid.open(listKey, loader, pg); });
    } else if (src === "merged") {
      notice = null;
      const loader = async (p: number, signal: AbortSignal) => {
        const r = await api.mergedList({ page: p }, signal);
        return { items: r.items ?? [], total: null, next_page: r.next_page ?? null, pages: null, page_size: null, stats: null };
      };
      untrack(() => { grid.setAccumulate(true); grid.open(listKey, loader, 1); });
    } else {
      notice = null;
      const loader = async (p: number, signal: AbortSignal) => {
        const r = await cachedSearch(api, { q: qq, sources: [src], page: p, page_size: pp, order: ord || undefined, rating: rat.length ? rat : undefined }, signal);
        const s = r.sections?.find((x: { id: string }) => x.id === src);
        const err = s?.error;
        // A source failure has no usable page: let the grid show its error and Retry. filter_dropped
        // still comes with results, so it rides along as a notice.
        if (err && err.code !== "filter_dropped") throw new Error(err.message);
        if (!signal.aborted) notice = [err?.message, s?.notice?.message].filter(Boolean).join(". ") || null;
        return {
          items: s?.items ?? [],
          total: s?.total ?? null,
          next_page: s?.next_page ?? null,
          pages: s?.pages ?? null,
          page_size: s?.page_size ?? null,
          stats: s?.stats ?? null,
          hidden: s?.hidden ?? null,
        };
      };
      untrack(() => { grid.setAccumulate(inf); grid.open(listKey, loader, pg); });
    }
  });

  // Infinite scroll: ask for the next page once the end marker comes near. One page ahead only;
  // loadMore ignores the call while a request runs, after the last page and after an error.
  $effect(() => {
    const el = sentinelEl;
    void grid.lastPage; // re-observe after each page: a short page leaves the marker in view
    if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) void grid.loadMore();
      },
      { rootMargin: "400px 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  });

  // Sync URL page param to served page
  $effect(() => {
    if (placeList) return;
    if (grid.status !== "done") return;
    if (pendingCloseQuery !== null) return;
    const gp = grid.page;
    if (typeof gp !== "number" || gp < 1) return;
    if (gp === page) return;
    const qs = new SvelteURLSearchParams(match.query);
    if (gp === 1) qs.delete("page");
    else qs.set("page", String(gp));
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  });

  // The browser would put its own saved Y back after ours (a layout that grew since is another place); the grid restores by tile.
  // Leaving for a tile keeps it manual: a browser that restores after popstate (a phone) would undo ours on Back.
  $effect(() => {
    baseRestoration ??= history.scrollRestoration;
    history.scrollRestoration = "manual";
    return () => {
      if (!leftByLink) history.scrollRestoration = baseRestoration ?? "auto";
    };
  });

  // The tile the user opened by a tap or click; Back must land on it, whatever the header or screen height is by then.
  let openedKey: string | null = null;
  let leftByLink = false;
  function noteOpened(e: Event) {
    const link = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
    // A link that stays on this page opens an overlay, not another page.
    leftByLink = !!link && link.pathname !== location.pathname;
    openedKey = leftByLink ? (gridEl?.keyOfNode(link) ?? null) : null;
  }

  // Replace the URL's `page` and `at` with the place of the top tile. No new history entry; nothing while an overlay is open.
  function writePlaceNow() {
    if (!placeList || grid.status !== "done" || pendingAt !== null || openId !== null || pendingCloseQuery !== null) return;
    const a = gridEl?.getAnchor();
    if (!a) return;
    const p = grid.pageOf(a.key);
    if (p === null) return;
    const at = p > 1 ? atOfKey(a.key, source) : null;
    const cur = readPlace(match.query);
    if (cur.page === p && cur.at === at) return;
    const search = writePlace(match.query, p, at);
    try {
      router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
    } catch {
      // replaceState is rate-limited by some browsers; the next change tries again.
    }
  }

  // Leaving for a tile and coming back reuses the kept grid; remember the scroll place for it.
  $effect(() => {
    let y = 0;
    let anchor: { key: string; offset: number; sig: string } | null = null;
    let raf = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onScroll = () => {
      y = window.scrollY;
      // 250 ms after the last scroll event, write the place of the top tile into the URL.
      clearTimeout(timer);
      timer = setTimeout(writePlaceNow, 250);
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        anchor = gridEl?.getAnchor() ?? null;
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      clearTimeout(timer);
      if (raf) cancelAnimationFrame(raf);
      // The grid may be gone already; then the last anchor seen on scroll stands.
      const a = gridEl?.getAnchor() ?? anchor;
      untrack(() => grid.setScroll({ y, key: a?.key ?? null, offset: a?.offset ?? 0, sig: a?.sig ?? "", opened: openedKey }));
    };
  });

  // The results grid is ready once its layout is built for the real width; a scroll restore waits for that.
  let gridEl = $state<ReturnType<typeof ResultsGrid>>();
  let readyWaiters: Array<() => void> = [];
  function whenGridReady(fn: () => void) {
    if (gridEl?.isReady()) fn();
    else readyWaiters.push(fn);
  }
  function onGridReady() {
    const run = readyWaiters;
    readyWaiters = [];
    run.forEach((fn) => fn());
  }
  $effect(() => () => { readyWaiters = []; });

  // The sticky header and a changing screen height (phone address bar) can leave the opened tile hidden after the
  // restore. Check now and once more after the layout settles; any scroll by the user ends the checks.
  function keepOpenedInView(key: string) {
    const check = () => { gridEl?.ensureInView(key, headerEl?.getBoundingClientRect().bottom ?? 0); };
    check();
    const vv = window.visualViewport;
    const timer = setTimeout(() => { stop(); check(); }, 500);
    const onResize = () => { check(); };
    const stop = () => {
      clearTimeout(timer);
      vv?.removeEventListener("resize", onResize);
      window.removeEventListener("wheel", stop);
      window.removeEventListener("touchstart", stop);
      window.removeEventListener("keydown", stop);
    };
    vv?.addEventListener("resize", onResize);
    window.addEventListener("wheel", stop, { passive: true });
    window.addEventListener("touchstart", stop, { passive: true });
    window.addEventListener("keydown", stop);
  }

  // Scroll to top and focus pager after a page finishes loading
  let lastFocusedKey = "";
  $effect(() => {
    const status = grid.status;
    const gp = grid.page;
    if (status !== "done") return;
    if (untrack(() => openId) !== null) return;
    const pg = untrack(() => page);
    // An infinite web list serves from its start page on; its URL page follows the scroll, so it is no gate.
    if (!untrack(() => placeList) && gp !== pg) return;
    const key = untrack(() => listKey) + "|" + String(gp);
    if (lastFocusedKey === key) return;
    lastFocusedKey = key;
    untrack(() => {
      if (grid.scrollY > 0) {
        const y = grid.scrollY;
        const key = grid.scrollKey;
        const offset = grid.scrollOffset;
        const opened = grid.scrollOpened;
        grid.setScrollY(0);
        whenGridReady(() => {
          // By tile, not by Y: the remounted layout lacks the aspect fix-ups of loaded images, so the same Y is another place.
          if (!key || !gridEl?.scrollToKey(key, offset)) window.scrollTo(0, y);
          if (opened) keepOpenedInView(opened);
        });
        return;
      }
      // Reload or new tab at ?page=N&at=<id>: land on that tile; a tile that is gone leaves the top of page N.
      if (pendingAt) {
        const at = pendingAt;
        pendingAt = null;
        whenGridReady(() => {
          if (gridEl?.scrollToKey(at, 0)) keepOpenedInView(at);
          else window.scrollTo(0, 0);
        });
        return;
      }
      pendingAt = null;
      window.scrollTo(0, 0);
      (async () => {
        await tick();
        pagerEl?.focus();
      })();
    });
  });

  // --- save state for web items ---
  let saveStates = $state<Record<string, "queued" | "in_library">>({});

  const jobsStore = findJobs();
  $effect(() => {
    if (!jobsStore) return;
    const jobs = jobsStore.items;
    const queued = Object.keys(untrack(() => saveStates)).filter((k) => saveStates[k] === "queued");
    for (const [key, next] of Object.entries(settleQueued(queued, jobs))) {
      if (next === "idle") delete saveStates[key];
      else saveStates[key] = "in_library";
    }
  });

  async function handleSave(item: WebItem) {
    const key = item.source + ":" + item.post_id;
    const answer = await placement.ask(item);
    if (answer === null) return;
    saveStates[key] = "queued";
    clearSearchAnswers();
    try {
      await api.save({ source: item.source, post_id: item.post_id, ...answer });
      toasts.push({ kind: "info", message: "Added to queue", actionLabel: "View", href: "/queue" });
    } catch (e) {
      if (e instanceof ApiErrorClass && e.status === 409 && e.code === "in_trash") {
        delete saveStates[key];
        const token = e.trashToken;
        toasts.push({
          kind: "info",
          message: "Already saved, in the Trash",
          ...(token ? { actionLabel: "Restore", onAction: restoreSaved({ api, navigate: (h) => router.navigate(h), toast: (t) => toasts.push(t) }).bind(null, token) } : {}),
        });
      } else if (e instanceof ApiErrorClass && e.status === 409) {
        saveStates[key] = "in_library";
      } else {
        delete saveStates[key];
        toasts.push({ kind: "error", message: "Could not save. Try again." });
      }
    }
  }

  // --- web lightbox ---
  let lightboxKey = $state<string | null>(null);
  const webKey = (w: WebItem) => w.source + ":" + w.post_id;
  const webItems = $derived(grid.items.filter((i): i is WebItem => "post_id" in i));
  // A post from the address that is not in the loaded grid: fetched by id, shown without prev/next.
  let extraWeb = $state<WebItem | null>(null);
  const lightboxIdx = $derived(lightboxKey ? webItems.findIndex((w) => webKey(w) === lightboxKey) : -1);
  const lightboxItem = $derived(
    lightboxIdx >= 0 ? webItems[lightboxIdx] : extraWeb && lightboxKey === webKey(extraWeb) ? extraWeb : null,
  );

  // The address names the open post (replace, no history entries); a new tab opens it from there.
  function setWebParam(key: string | null) {
    const qs = withWeb(match.query, key);
    if (qs !== match.query.toString()) router.navigate(match.path + (qs ? `?${qs}` : ""), { replace: true });
  }
  function openWeb(w: WebItem) {
    lightboxKey = webKey(w);
    setWebParam(lightboxKey);
  }
  function closeWeb() {
    lightboxKey = null;
    extraWeb = null;
    setWebParam(null);
  }
  function stepLightbox(d: 1 | -1) {
    const next = webItems[lightboxIdx + d];
    if (next) openWeb(next);
  }

  const rawWeb = $derived(parseWeb(match.query));
  let webTried: string | null = null;
  $effect(() => {
    const ref = rawWeb;
    if (!ref) { webTried = null; return; }
    if (grid.status !== "done") return;
    const key = webRefKey(ref.source, ref.postId);
    if (untrack(() => lightboxKey) === key) return;
    const hit = webItems.find((w) => webKey(w) === key);
    if (hit) { lightboxKey = key; return; }
    if (webTried === key) return;
    webTried = key;
    fetchWebPost(api, ref).then((w) => {
      if (parseWeb(match.query)?.postId !== ref.postId) return;
      if (w) { extraWeb = w; lightboxKey = key; }
      else {
        toasts.push({ kind: "error", message: "Post not available" });
        setWebParam(null);
      }
    });
  });

  // --- URL query updates ---
  function setPage(p: number) {
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("at");
    if (p === 1) qs.delete("page");
    else qs.set("page", String(p));
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  // One toolbar change (or one sheet Apply) is one navigation, so one request.
  function onToolbar(next: { sort: string; rating: string[] }) {
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("page");
    qs.delete("at");
    if (isLibrary) {
      if (next.sort) {
        qs.set("sort", next.sort);
        if (next.sort === "random") {
          if (sort !== "random") qs.set("seed", String(Math.floor(Math.random() * 1e8)));
        } else qs.delete("seed");
      } else {
        qs.delete("sort");
        qs.delete("seed");
      }
    } else {
      if (next.sort) qs.set("order", next.sort);
      else qs.delete("order");
      if (next.rating.length) qs.set("rating", next.rating.join(","));
      else qs.delete("rating");
    }
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  function setQuery(next: string) {
    const text = next.trim();
    if (text === q.trim()) return;
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("page");
    qs.delete("at");
    if (text) qs.set("q", text);
    else qs.delete("q");
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  const filtersSet = $derived(sort !== "" || rawOrder !== "" || rating.length > 0 || favorite);

  function clearFilters() {
    const qs = new SvelteURLSearchParams(match.query);
    for (const k of ["sort", "order", "rating", "favorite", "seed", "page", "at"]) qs.delete(k);
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  function onFavToggle() {
    const qs = new SvelteURLSearchParams(match.query);
    qs.delete("page");
    qs.delete("at");
    if (favorite) qs.delete("favorite");
    else qs.set("favorite", "true");
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
  }

  async function onPerPage(n: number) {
    const first = (grid.page - 1) * vs.per_page + 1;
    if (!Number.isInteger(n) || n < 1 || n > vs.per_page_max) return;
    // URL and store change in the same tick so the grid effect sees the new pair once
    const qs = new SvelteURLSearchParams(match.query);
    const pg = remapPage(first, n);
    qs.delete("at");
    if (pg === 1) qs.delete("page");
    else qs.set("page", String(pg));
    const search = qs.toString();
    router.navigate(match.path + (search ? `?${search}` : ""), { replace: true });
    await viewSettings.set(source, { per_page: n });
  }

  function onMode(m: Mode) {
    viewSettings.set(source, { mode: m });
  }

  function onZoom(z: number) {
    viewSettings.set(source, { zoom: z });
  }

  function onZoomPreview(z: number) {
    viewSettings.preview(source, { zoom: z });
  }

  function onKey(e: KeyboardEvent) {
    if (openId !== null || lightboxKey !== null || e.defaultPrevented) return;
    const t = e.target as HTMLElement | null;
    if (t) {
      const tag = t.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (t.isContentEditable) return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    if (infinite) return;
    if (e.key === "ArrowLeft") {
      const gp = grid.page;
      if (gp > 1) setPage(gp - 1);
    } else if (e.key === "ArrowRight") {
      const gp = grid.page;
      const hasNext = grid.pages !== null ? gp < grid.pages : grid.hasNext;
      if (hasNext) setPage(gp + 1);
    }
  }

  // Hide the sticky header on scroll down, show on scroll up. Never while a menu or sheet is open.
  let barHidden = $state(false);
  let headerEl: HTMLElement | undefined = $state();
  let lastY = 0;

  function onScrollBar() {
    const blocked = !!headerEl?.querySelector('[aria-expanded="true"], [role="dialog"]');
    const next = nextAutohide(barHidden, lastY, window.scrollY, blocked);
    lastY = next.lastY;
    if (next.hidden !== barHidden) barHidden = next.hidden;
  }

  const siteLetter = (w: WebItem) => SITE_ORDER.find((d) => d.id === w.source)?.label[0] ?? w.source[0]?.toUpperCase();

  function onNav(e: MouseEvent) {
    linkClick(e, router);
  }

</script>

<svelte:window onkeydown={onKey} onscroll={onScrollBar} bind:innerWidth={vw} />

<div class="min-w-0 bg-background px-[var(--gutter)] text-foreground" inert={openId !== null} onclickcapture={noteOpened}>
  <h1 class="sr-only" tabindex="-1" bind:this={h1}>{title}</h1>

  
    <header class={"sticky top-12 z-10 bg-background py-3 transition-transform duration-200 motion-reduce:transition-none " + (barHidden ? "-translate-y-full" : "")} bind:this={headerEl} onfocusin={() => (barHidden = false)}>
      <!-- Desktop (720 px and wider): one row. Phone: title and buttons, then the search row. -->
      <div class="flex flex-wrap items-center gap-2 min-[720px]:flex-nowrap">
        <IconButton class="hidden lg:inline-flex" variant="outline" icon="arrow-left" label="Back" onclick={() => history.back()} />
        <h2 class="m-0 min-w-0 flex-1 truncate text-xl font-bold min-[720px]:flex-none"><span class="hidden lg:inline">{title}</span>{#if !wide && grid.total != null}<span class="font-normal text-muted-foreground lg:ml-2">{grid.total}</span>{/if}</h2>
        {#if !wide && grid.status === "done" && grid.items.length > 0 && (rangeLine || (!isLibrary && grid.total == null))}
          <span class="flex flex-col items-end text-sm leading-tight text-muted-foreground">
            {#if rangeLine}<span data-testid="range">{rangeLine}</span>{/if}
            {#if !isLibrary && grid.total == null}<span data-testid="shown">{grid.items.length} shown</span>{/if}
          </span>
        {/if}
        {#if caps?.search !== false && !merged}
          <div class="order-last w-full min-[720px]:order-none min-[720px]:ml-auto min-[720px]:w-auto min-[720px]:min-w-[240px] min-[720px]:flex-1"><SeeAllSearch value={q} web={!isLibrary} onsubmit={setQuery} /></div>
        {:else}
          <span class="hidden min-[720px]:ml-auto min-[720px]:block"></span>
        {/if}
        {#if !merged}<Toolbar sort={sortValue} {rating} sorts={sortOptions} ratings={isLibrary ? [] : ratingOptions} {orderBlocked} favorites={favoritesAvail} {favorite} onapply={onToolbar} onfavorite={onFavToggle} />{/if}
        {#if viewSettings.ready}
          <ViewBar modes={vs.modes as Mode[]} mode={vs.mode as Mode} perPage={vs.per_page} zoom={vs.zoom} options={vs.per_page_options} max={vs.per_page_max} onmode={onMode} onperpage={onPerPage} onzoom={onZoom} onzoompreview={onZoomPreview} />
        {/if}
        <!-- Right end on desktop: the item count, or SelectBar while picking. -->
        <div class={"flex items-center justify-end whitespace-nowrap max-[719px]:order-last max-[719px]:empty:hidden " + (isLibrary ? "min-[720px]:w-[136px]" : "")}>
          {#if isLibrary && selection.active}
            <SelectBar onchanged={() => void grid.goTo(grid.page)} />
          {:else if wide}
            <div class="flex flex-col items-end text-sm leading-tight text-muted-foreground">
              {#if grid.status === "done" && rangeLine}<span data-testid="range">{rangeLine}</span>{/if}
              {#if grid.total != null}<span data-testid="count">{grid.total}</span>
              {:else if !isLibrary && grid.status === "done" && grid.items.length > 0}<span data-testid="shown">{grid.items.length} shown</span>{/if}
            </div>
          {/if}
        </div>
      </div>
    </header>
  

  {#if notice}<p class="m-0 text-sm text-muted-foreground" role="status">{notice}</p>{/if}

  {#if viewSettings.ready}
    {#if !infinite && grid.status !== "error" && grid.status !== "idle"}
      <Pager page={grid.page} pages={grid.pages} hasNext={grid.hasNext} perPage={vs.per_page} shown={grid.items.length} total={grid.total} onpage={setPage} showStats={false} spaced bind:selectEl={pagerEl} />
    {/if}

    {#if grid.status === "loading" || grid.status === "idle"}
      <div class="contents" aria-busy="true">
        <ResultsGrid items={[]} mode={vs.mode as Mode} zoom={vs.zoom} loading={true} skeletons={vs.per_page} saveStates={saveStates} onsave={handleSave} onnavigate={onNav} />
      </div>
    {:else if grid.status === "error"}
      <div class="my-4 rounded-lg bg-destructive/15 p-4 text-center text-foreground" role="alert">
        <p class="m-0">Could not load this list.</p>
        {#if !isLibrary && grid.error?.message}<p class="m-0 mt-1 text-muted-foreground">{grid.error.message}</p>{/if}
        <Button class="mt-3" onclick={() => grid.retry()}>Retry</Button>
      </div>
    {:else if grid.items.length === 0}
      <div class="px-4 py-10 text-center text-foreground" data-testid="empty">
        {#if q.trim()}
          <p class="m-0 mb-2">No results for “{q.trim()}”</p>
        {:else if filtersSet}
          <p class="m-0 mb-2">Nothing matches these filters</p>
        {:else}
          <p class="m-0 mb-2">Nothing here.</p>
        {/if}
        {#if grid.hidden > 0}<p class="m-0 mb-2 text-muted-foreground" data-testid="hidden-note">{grid.hidden} hidden by rules or Safe mode</p>{/if}
        <div class="flex flex-wrap justify-center gap-2">
          {#if q.trim()}<Button onclick={() => setQuery("")}>Clear search</Button>{/if}
          {#if filtersSet}<Button onclick={clearFilters}>Clear filters</Button>{/if}
        </div>
      </div>
    {:else}
      <div class="contents">
        <ResultsGrid bind:this={gridEl} onready={onGridReady} items={grid.items} holdTail={infinite && grid.hasNext && grid.more !== "error"} mode={vs.mode as Mode} zoom={vs.zoom} loading={false} skeletons={vs.per_page} saveStates={saveStates} onsave={handleSave} onnavigate={onNav} onopenitem={wallMode ? openItem : undefined} onopenweb={(w) => { const h = webItemHref(w.source, w.post_id); if (h) router.navigate(h); else openWeb(w); }} webHref={(w) => webTileHref(match.path, match.query, w)} badge={merged ? siteLetter : undefined} badgeIcon={merged ? (w) => w.source : undefined} landscape={source === "stash_videos"} selectable={isLibrary} />
      </div>
    {/if}

    {#if infinite && grid.status === "done"}
      {#if grid.more === "error"}
        <div class="min-h-11 p-4 text-center text-foreground" role="alert">
          <p class="m-0">Could not load more.</p>
          <Button class="mt-3" onclick={() => grid.loadMore(true)}>Retry</Button>
        </div>
      {:else if grid.hasNext}
        <div class="min-h-11 p-4 text-center" data-testid="more-sentinel" bind:this={sentinelEl}>
          {#if grid.more === "loading"}<span class="inline-block size-6 animate-spin rounded-full border-[3px] border-muted-foreground/30 border-t-muted-foreground motion-reduce:animate-none" data-testid="more-spinner" aria-hidden="true"></span>{/if}
          <span class="sr-only" role="status">{grid.more === "loading" ? "Loading more" : ""}</span>
        </div>
      {:else if grid.items.length > 0}
        <p class="m-0 p-4 text-center text-sm text-muted-foreground" data-testid="end-note">{notice?.includes("page limit") ? "Site page limit reached" : "End of results"}</p>
      {/if}
    {:else if !infinite && grid.status !== "error" && grid.status !== "idle"}
      <Pager page={grid.page} pages={grid.pages} hasNext={grid.hasNext} perPage={vs.per_page} shown={grid.items.length} total={grid.total} onpage={setPage} showStats={false} spaced />
    {/if}
  {/if}
</div>

{#if openId !== null}
  <WallOverlay id={openId} grid={grid} perPage={vs.per_page} api={api} toasts={toasts} onstep={onStep} onclose={closeOverlay} />
{/if}

{#if lightboxItem}
  <WallOverlay
    id=""
    grid={grid}
    perPage={vs.per_page}
    api={api}
    toasts={toasts}
    onstep={() => {}}
    onclose={closeWeb}
    web={{
      item: lightboxItem,
      saveState: saveStates[webKey(lightboxItem)] ?? (lightboxItem.saved ? "in_library" : "idle"),
      onsave: () => { if (lightboxItem) handleSave(lightboxItem); },
      onprev: lightboxIdx > 0 ? () => stepLightbox(-1) : undefined,
      onnext: lightboxIdx >= 0 && lightboxIdx < webItems.length - 1 ? () => stepLightbox(1) : undefined,
    }}
  />
{/if}

<style>
  .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
  .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: calc(16px * var(--bar-scale)); }

  @media (min-width: 640px) { .controls { flex-wrap: nowrap; } }
  .shown { font-size: 0.875rem; color: var(--muted); }
  .end-note { margin: 0; padding: 16px; text-align: center; color: var(--muted); font-size: 0.875rem; }
  .empty { text-align: center; padding: 0; color: var(--legacy-text); }

  .notice { margin: 0; font-size: 0.875rem; color: var(--muted); }
</style>
