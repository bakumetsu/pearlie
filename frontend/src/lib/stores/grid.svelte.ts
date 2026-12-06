import { SvelteMap, SvelteSet } from "svelte/reactivity";

export type PageResult<T> = {
  items: T[];
  total: number | null;
  next_page: number | null;
  page?: number | null;
  pages?: number | null;
  page_size?: number | null;
  stats?: { megapixels?: number | null; size_bytes?: number | null } | null;
  hidden?: number | null;
};

export type Loader<T> = (page: number, signal: AbortSignal) => Promise<PageResult<T>>;

export type GridSnapshot<T> = {
  key: string;
  items: T[];
  page: number;
  pages: number | null;
  total: number | null;
  scrollY: number;
  scrollKey?: string | null;
  scrollOffset?: number;
  scrollSig?: string;
  scrollOpened?: string | null;
};

// Where the page was: window scroll `y`, plus the first visible item (`key`, `offset` px above its top).
// `sig` = `mode|zoom|width`; the same sig means `y` is still exact, else the key is used.
// `opened` = the tile the user opened when leaving (null when the list was left another way).
export type ScrollPlace = { y: number; key: string | null; offset: number; sig: string; opened?: string | null };

type Status = "idle" | "loading" | "done" | "error";

export function createGrid<T>(keyOf: (t: T) => string, visible?: (t: T) => boolean) {
  const state = $state({
    items: [] as T[],
    total: null as number | null,
    page: 1 as number,
    lastPage: 1 as number,
    requested: 1 as number,
    pages: null as number | null,
    perPage: null as number | null,
    stats: null as { megapixels?: number | null; size_bytes?: number | null } | null,
    hidden: 0 as number,
    hasNext: false as boolean,
    status: "idle" as Status,
    more: "idle" as "idle" | "loading" | "error",
    error: null as Error | null,
    listKey: "" as string,
    scrollY: 0 as number,
    scrollKey: null as string | null,
    scrollOffset: 0 as number,
    scrollSig: "" as string,
    scrollOpened: null as string | null,
  });

  let requestToken = 0;
  let crossed = false;
  let controller: AbortController | null = null;
  let currentLoader: Loader<T> | null = null;
  let accumulate = false;
  // Keys of state.items, kept in step with it so loadMore never rescans the list.
  const seenKeys = new SvelteSet<string>();
  // The page each item came from; a key seen twice keeps its first page.
  const pageOfKey = new SvelteMap<string, number>();

  function resync() {
    seenKeys.clear();
    for (const t of state.items) seenKeys.add(keyOf(t));
  }

  function tagPage(items: T[], page: number) {
    for (const t of items) {
      const k = keyOf(t);
      if (!pageOfKey.has(k)) pageOfKey.set(k, page);
    }
  }

  function abortInFlight() {
    if (controller) {
      controller.abort();
      controller = null;
    }
  }

  function resetState() {
    requestToken++;
    abortInFlight();
    currentLoader = null;
    state.items = [];
    seenKeys.clear();
    pageOfKey.clear();
    state.total = null;
    state.page = 1;
    state.lastPage = 1;
    state.requested = 1;
    state.pages = null;
    state.perPage = null;
    state.stats = null;
    state.hidden = 0;
    state.hasNext = false;
    state.status = "idle";
    state.more = "idle";
    state.error = null;
    state.listKey = "";
    clearScroll();
    crossed = false;
  }

  async function fetchPage(page: number) {
    const loader = currentLoader;
    if (!loader) return;

    const token = requestToken;
    const abortController = new AbortController();
    controller = abortController;
    state.requested = page;
    state.more = "idle";
    state.status = "loading";
    state.error = null;

    try {
      const result = await loader(page, abortController.signal);
      if (token !== requestToken) return;
      state.items = result.items;
      resync();
      state.total = result.total;
      state.page = result.page ?? page;
      pageOfKey.clear();
      tagPage(result.items, state.page);
      state.lastPage = state.page;
      state.pages = result.pages ?? null;
      state.perPage = result.page_size ?? null;
      state.stats = result.stats ?? null;
      state.hidden = result.hidden ?? 0;
      state.hasNext = result.next_page != null;
      state.status = "done";
    } catch (err) {
      if (token !== requestToken) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      state.status = "error";
      state.error = err instanceof Error ? err : new Error(String(err));
    } finally {
      if (controller === abortController) {
        controller = null;
      }
    }
  }

  async function open(listKey: string, loader: Loader<T>, page = 1) {
    if (state.listKey === listKey && state.status === "done" && state.page === page) return;
    requestToken++;
    abortInFlight();
    currentLoader = loader;
    state.listKey = listKey;
    state.items = [];
    seenKeys.clear();
    pageOfKey.clear();
    state.page = page;
    state.lastPage = page;
    state.total = null;
    state.pages = null;
    state.perPage = null;
    state.stats = null;
    state.hidden = 0;
    state.hasNext = false;
    clearScroll();
    state.error = null;
    await fetchPage(page);
  }

  // Start a list from items already in hand (a row). Later pages come from the loader, appended.
  function seed(listKey: string, items: T[], loader: Loader<T>, meta: { total?: number | null; pageSize?: number | null; hasNext: boolean }) {
    requestToken++;
    abortInFlight();
    currentLoader = loader;
    accumulate = true;
    state.listKey = listKey;
    state.items = [...items];
    resync();
    pageOfKey.clear();
    tagPage(state.items, 1);
    state.page = 1;
    state.lastPage = 1;
    state.requested = 1;
    state.total = meta.total ?? null;
    state.pages = null;
    state.perPage = meta.pageSize ?? null;
    state.stats = null;
    state.hidden = 0;
    state.hasNext = meta.hasNext;
    state.status = "done";
    state.more = "idle";
    state.error = null;
    clearScroll();
    crossed = false;
  }

  // Infinite scroll: fetch the page after the last loaded one and append it. One request at a
  // time, never past the last page, and a failure waits for an explicit retry.
  async function loadMore(force = false) {
    const loader = currentLoader;
    if (!loader || !accumulate) return;
    if (state.status !== "done" || !state.hasNext || state.more === "loading") return;
    if (state.more === "error" && !force) return;
    const token = requestToken;
    const abortController = new AbortController();
    controller = abortController;
    const next = state.lastPage + 1;
    state.more = "loading";
    try {
      const result = await loader(next, abortController.signal);
      if (token !== requestToken) return;
      const fresh: T[] = [];
      for (const t of result.items) {
        const k = keyOf(t);
        if (seenKeys.has(k)) continue;
        seenKeys.add(k);
        fresh.push(t);
      }
      if (fresh.length) state.items.push(...fresh);
      state.total = result.total;
      state.lastPage = result.page ?? next;
      tagPage(fresh, state.lastPage);
      state.pages = result.pages ?? state.pages;
      state.perPage = result.page_size ?? state.perPage;
      state.hidden += result.hidden ?? 0;
      state.hasNext = result.next_page != null;
      state.more = "idle";
    } catch (err) {
      if (token !== requestToken) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      state.more = "error";
    } finally {
      if (controller === abortController) {
        controller = null;
      }
    }
  }

  async function goTo(page: number) {
    if (!currentLoader) return;
    const p = Math.max(1, Math.floor(page));
    if (accumulate && p === state.lastPage + 1 && state.status === "done") {
      await loadMore(true);
      return;
    }
    requestToken++;
    abortInFlight();
    state.items = [];
    seenKeys.clear();
    pageOfKey.clear();
    await fetchPage(p);
  }

  async function retry() {
    if (!currentLoader) return;
    await fetchPage(state.requested);
  }

  function setAccumulate(on: boolean) {
    accumulate = on;
  }

  function setScrollY(y: number) {
    state.scrollY = y;
  }

  function setScroll(p: ScrollPlace) {
    state.scrollY = p.y;
    state.scrollKey = p.key;
    state.scrollOffset = p.offset;
    state.scrollSig = p.sig;
    state.scrollOpened = p.opened ?? null;
  }

  function clearScroll() {
    state.scrollY = 0;
    state.scrollKey = null;
    state.scrollOffset = 0;
    state.scrollSig = "";
    state.scrollOpened = null;
  }

  function markCrossed() {
    crossed = true;
  }

  function takeCrossed(): boolean {
    const c = crossed;
    crossed = false;
    return c;
  }

  // Items hidden by the caller's predicate stay in state (index ops use them) but are not served.
  function shown(): T[] {
    return visible ? state.items.filter(visible) : state.items;
  }

  // The page that served a tile (its first page); null for a key not in the list.
  function pageOf(key: string): number | null {
    return pageOfKey.get(key) ?? null;
  }

  function indexOf(id: string) {
    return state.items.findIndex((item) => keyOf(item) === id);
  }

  function neighbors(id: string) {
    const list = shown();
    const idx = list.findIndex((item) => keyOf(item) === id);
    if (idx === -1) return { prev: null, next: null };
    return {
      prev: idx > 0 ? list[idx - 1] : null,
      next: idx < list.length - 1 ? list[idx + 1] : null,
    };
  }

  function removeAt(index: number): T | undefined {
    if (index < 0 || index >= state.items.length) return undefined;
    const removed = state.items[index];
    state.items = state.items.filter((_, i) => i !== index);
    seenKeys.delete(keyOf(removed));
    if (typeof state.total === "number") {
      state.total--;
      if (state.pages !== null && typeof state.perPage === "number" && state.perPage > 0) {
        state.pages = Math.max(1, Math.ceil(state.total / state.perPage));
      }
    }
    return removed;
  }

  function insertAt(item: T, index: number) {
    if (seenKeys.has(keyOf(item))) return;
    seenKeys.add(keyOf(item));
    const clamped = Math.max(0, Math.min(index, state.items.length));
    state.items = [...state.items.slice(0, clamped), item, ...state.items.slice(clamped)];
    if (typeof state.total === "number") {
      state.total++;
      if (state.pages !== null && typeof state.perPage === "number" && state.perPage > 0) {
        state.pages = Math.max(1, Math.ceil(state.total / state.perPage));
      }
    }
  }

  function removeById(id: string): { item: T; index: number } | null {
    const index = indexOf(id);
    if (index === -1) return null;
    const item = removeAt(index);
    return item === undefined ? null : { item, index };
  }

  function updateById(id: string, patch: Partial<T>): boolean {
    const index = indexOf(id);
    if (index === -1) return false;
    state.items = state.items.map((item, i) => (i === index ? { ...item, ...patch } : item));
    return true;
  }

  function restore(entry: { item: T; index: number }) {
    insertAt(entry.item, entry.index);
  }

  function snapshot(): GridSnapshot<T> {
    return {
      key: `${state.listKey}|p${state.page}|n${state.perPage ?? 0}`,
      items: [...state.items],
      page: state.page,
      pages: state.pages,
      total: state.total,
      scrollY: state.scrollY,
      scrollKey: state.scrollKey,
      scrollOffset: state.scrollOffset,
      scrollSig: state.scrollSig,
      scrollOpened: state.scrollOpened,
    };
  }

  function restoreSnapshot(snap: GridSnapshot<T>) {
    state.items = [...snap.items];
    resync();
    pageOfKey.clear();
    tagPage(state.items, snap.page);
    state.page = snap.page;
    state.lastPage = snap.page;
    state.requested = snap.page;
    state.pages = snap.pages;
    state.hasNext = snap.pages != null && snap.page < snap.pages;
    state.total = snap.total;
    state.scrollY = snap.scrollY;
    state.scrollKey = snap.scrollKey ?? null;
    state.scrollOffset = snap.scrollOffset ?? 0;
    state.scrollSig = snap.scrollSig ?? "";
    state.scrollOpened = snap.scrollOpened ?? null;
    state.status = "done";
  }

  function reset() {
    resetState();
  }

  return {
    get items() { return shown(); },
    get total() { return state.total; },
    get page() { return state.page; },
    get lastPage() { return state.lastPage; },
    get nextPage() { return state.lastPage + 1; },
    get more() { return state.more; },
    get requested() { return state.requested; },
    get pages() { return state.pages; },
    get perPage() { return state.perPage; },
    get stats() { return state.stats; },
    get hidden() { return state.hidden; },
    get hasNext() { return state.hasNext; },
    get status() { return state.status; },
    get error() { return state.error; },
    get listKey() { return state.listKey; },
    get scrollY() { return state.scrollY; },
    get scrollKey() { return state.scrollKey; },
    get scrollOffset() { return state.scrollOffset; },
    get scrollSig() { return state.scrollSig; },
    get scrollOpened() { return state.scrollOpened; },
    get ids() { return shown().map(keyOf); },
    open,
    seed,
    goTo,
    loadMore,
    setAccumulate,
    retry,
    setScrollY,
    setScroll,
    markCrossed,
    takeCrossed,
    indexOf,
    pageOf,
    neighbors,
    removeAt,
    insertAt,
    removeById,
    restore,
    updateById,
    snapshot,
    restoreSnapshot,
    reset,
  };
}
