// @vitest-environment jsdom
import { describe, it, expect, beforeAll, beforeEach, afterEach, vi } from "vitest";

function tile(id: string) {
  return { kind: "image", id, title: `img ${id}`, thumb_url: `/t/${id}`, source: "stash", tags: [] };
}

type Entries = { isIntersecting: boolean }[];

describe("SeeAll infinite scroll", () => {
  let requested: number[];
  let infinite: boolean;
  let failPage: number | null;
  let blurPage1: boolean;
  let limitNotice: boolean;
  let holdPage2: ((v: void) => void) | null;
  let gate: Promise<void> | null;
  let tl: typeof import("@testing-library/svelte");
  let observers: { cb: (e: Entries) => void; live: boolean }[];

  // Tell every live observer that the end marker is near
  function nearEnd() {
    for (const o of observers.filter((x) => x.live)) o.cb([{ isIntersecting: true }]);
  }

  // The first import of App.svelte compiles the whole app. Do it here so no test pays for it.
  beforeAll(async () => {
    await import("@testing-library/svelte");
    await import("../App.svelte");
  }, 60_000);

  beforeEach(() => {
    vi.resetModules();
    vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {}, clear: () => {} });
    observers = [];
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        entry: { cb: (e: Entries) => void; live: boolean };
        constructor(cb: (e: Entries) => void) {
          this.entry = { cb, live: false };
          observers.push(this.entry);
        }
        observe() { this.entry.live = true; }
        disconnect() { this.entry.live = false; }
        unobserve() { this.entry.live = false; }
      },
    );
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    window.scrollTo = vi.fn();
    history.replaceState({}, "", "/see-all?source=stash_images");
    requested = [];
    infinite = true;
    failPage = null;
    blurPage1 = false;
    limitNotice = false;
    holdPage2 = null;
    gate = null;
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      const json = (body: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
      if (url.pathname === "/api/options") {
        return json({ sfw: blurPage1, sfw_set: true, player_rate: 1, player_rate_set: true, source_pace: {}, infinite_scroll: infinite });
      }
      if (url.pathname.startsWith("/api/library/")) {
        const p = Number(url.searchParams.get("page") ?? "1");
        requested.push(p);
        if (p === 2 && gate) return gate.then(() => json({ items: [tile("2a"), tile("2b")], page: 2, page_size: 60, total: 6, pages: 3, next_page: 3 }));
        if (p === failPage) {
          failPage = null;
          return json({ error: { code: "boom", message: "boom" } }, 500);
        }
        return json({
          items: blurPage1 && p === 1 ? [] : [tile(`${p}a`), tile(`${p}b`)],
          page: p,
          page_size: 60,
          total: 6,
          pages: 3,
          next_page: p < 3 ? p + 1 : null,
          notice: limitNotice && p === 3 ? { code: "notice", message: "Site page limit reached" } : undefined,
        });
      }
      return json({}, 404);
    });
  });

  afterEach(() => {
    tl?.cleanup();
    vi.unstubAllGlobals();
  });

  async function firstPage() {
    tl = await import("@testing-library/svelte");
    const { default: App } = await import("../App.svelte");
    const r = tl.render(App);
    await vi.waitFor(() => expect(r.container.querySelectorAll("a.tile").length).toBe(2));
    return r;
  }

  it("off: pager as before, no end marker", async () => {
    infinite = false;
    const { container } = await firstPage();
    expect(tl.screen.getAllByRole("combobox", { name: "Page" })[0]).toBeTruthy();
    expect(container.querySelector('[data-testid="more-sentinel"]')).toBeNull();
    expect(requested).toEqual([1]);
  });

  it("on: no pager, next page loads once near the end and stops at the last page", async () => {
    const { container } = await firstPage();
    expect(tl.screen.queryByRole("combobox", { name: "Page" })).toBeNull();
    expect(container.querySelector('[data-testid="more-sentinel"]')).toBeTruthy();
    expect(requested).toEqual([1]);

    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(4));
    expect(requested).toEqual([1, 2]);

    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(6));
    expect(requested).toEqual([1, 2, 3]);

    // Last page: the marker is gone and nothing more is asked
    await vi.waitFor(() => expect(container.querySelector('[data-testid="more-sentinel"]')).toBeNull());
    nearEnd();
    await new Promise((r) => setTimeout(r, 20));
    expect(requested).toEqual([1, 2, 3]);
    expect(location.search).not.toContain("page=");
    // The list ends with a quiet note, never silently and never with Retry
    expect(tl.screen.getByTestId("end-note").textContent).toBe("End of results");
    expect(tl.screen.queryByText("Retry")).toBeNull();
  });

  it("on: a visible spinner shows while the next page loads and goes when it lands", async () => {
    gate = new Promise<void>((r) => { holdPage2 = r; });
    const { container } = await firstPage();
    expect(container.querySelector('[data-testid="more-spinner"]')).toBeNull();
    nearEnd();
    await vi.waitFor(() => expect(container.querySelector('[data-testid="more-spinner"]')).toBeTruthy());
    holdPage2?.();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(4));
    expect(container.querySelector('[data-testid="more-spinner"]')).toBeNull();
  });

  it("on: a site page limit ends the list with a limit note, no Retry", async () => {
    limitNotice = true;
    const { container } = await firstPage();
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(4));
    nearEnd();
    await vi.waitFor(() => expect(tl.screen.getByTestId("end-note").textContent).toBe("Site page limit reached"));
    expect(tl.screen.queryByText("Retry")).toBeNull();
  });

  it("on: an error shows Retry, does not repeat by itself, Retry asks once more", async () => {
    failPage = 2;
    const { container } = await firstPage();
    nearEnd();
    await tl.screen.findByText("Could not load more.");
    nearEnd();
    await new Promise((r) => setTimeout(r, 20));
    expect(requested).toEqual([1, 2]);
    expect(container.querySelectorAll("a.tile").length).toBe(2);

    await tl.fireEvent.click(tl.screen.getByRole("button", { name: "Retry" }));
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(4));
    expect(requested).toEqual([1, 2, 2]);
  });

  it("on: a first page the server left empty (all hidden) still loads the next page", async () => {
    blurPage1 = true;
    const tlm = (tl = await import("@testing-library/svelte"));
    const { default: App } = await import("../App.svelte");
    const { container } = tlm.render(App);
    await vi.waitFor(() => expect(container.querySelector('[data-testid="more-sentinel"]')).toBeTruthy());
    expect(container.querySelectorAll("a.tile").length).toBe(0);
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(2));
    expect(requested).toEqual([1, 2]);
  });

  it("on: ?page=2 opens at page 1 and drops page from the URL", async () => {
    history.replaceState({}, "", "/see-all?source=stash_images&page=2");
    await firstPage();
    expect(requested).toEqual([1]);
    await vi.waitFor(() => expect(location.search).not.toContain("page="));
  });
  it("on: back from another page reuses the loaded tiles, no new request", async () => {
    const { container } = await firstPage();
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(4));
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(6));
    expect(requested).toEqual([1, 2, 3]);
    const seeAll = location.pathname + location.search;
    Object.defineProperty(window, "scrollY", { value: 1234, configurable: true });
    window.dispatchEvent(new Event("scroll"));

    history.pushState({}, "", "/queue");
    window.dispatchEvent(new PopStateEvent("popstate"));
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(0));
    history.pushState({}, "", seeAll);
    window.dispatchEvent(new PopStateEvent("popstate"));
    await vi.waitFor(() => expect(container.querySelectorAll("a.tile").length).toBe(6));
    await new Promise((r) => setTimeout(r, 50));
    expect(requested).toEqual([1, 2, 3]);
    expect(window.scrollTo).toHaveBeenLastCalledWith(0, 1234);
  });
  it("on: the browser's own scroll restore is off while the list is shown, back on after", async () => {
    history.scrollRestoration = "auto";
    const { container, unmount } = await firstPage();
    expect(container.querySelectorAll("a.tile").length).toBe(2);
    expect(history.scrollRestoration).toBe("manual");
    unmount();
    expect(history.scrollRestoration).toBe("auto");
  });
  it("on: opening a tile keeps the browser's own scroll restore off, so Back is not undone by it", async () => {
    history.replaceState({}, "", "/see-all?source=nhentai&q=cat");
    const base = globalThis.fetch;
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      if (url.pathname === "/api/search") {
        const items = [1, 2].map((n) => ({ source: "nhentai", post_id: `1${n}`, title: `p1${n}`, thumb_url: `/t/1${n}`, tags: [] }));
        return Promise.resolve(new Response(JSON.stringify({ sections: [{ id: "nhentai", items, next_page: null, pages: 1 }] }), { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      return (base as typeof fetch)(input, init);
    });
    history.scrollRestoration = "auto";
    tl = await import("@testing-library/svelte");
    const { default: App } = await import("../App.svelte");
    const { container } = tl.render(App);
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(2));
    expect(history.scrollRestoration).toBe("manual");
    container.querySelector<HTMLElement>("a.open")!.click();
    await vi.waitFor(() => expect(location.pathname).toMatch(/^\/web\/nhentai\//));
    expect(history.scrollRestoration).toBe("manual");
    history.back();
    await vi.waitFor(() => expect(location.pathname).toBe("/see-all"));
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(2));
    expect(history.scrollRestoration).toBe("manual");
  });
  it("on: nhentai, open a tile and go back, no new search request", async () => {
    history.replaceState({}, "", "/see-all?source=nhentai&q=cat");
    const searched: number[] = [];
    const base = globalThis.fetch;
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      if (url.pathname === "/api/search") {
        const p = Number(url.searchParams.get("page") ?? "1");
        searched.push(p);
        const items = [1, 2].map((n) => ({ source: "nhentai", post_id: `${p}${n}`, title: `p${p}${n}`, thumb_url: `/t/${p}${n}`, tags: [] }));
        return Promise.resolve(new Response(JSON.stringify({ sections: [{ id: "nhentai", items, next_page: p < 3 ? p + 1 : null, pages: 3 }] }), { status: 200, headers: { "Content-Type": "application/json" } }));
      }
      return (base as typeof fetch)(input, init);
    });
    tl = await import("@testing-library/svelte");
    const { default: App } = await import("../App.svelte");
    const { container } = tl.render(App);
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(2));
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(4));
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(6));
    expect(searched).toEqual([1, 2, 3]);
    const seeAll = location.pathname + location.search;

    container.querySelector<HTMLElement>("a.open")!.click();
    await vi.waitFor(() => expect(location.pathname).toMatch(/^\/web\/nhentai\//));
    history.back();
    await vi.waitFor(() => expect(location.pathname + location.search).toBe(seeAll));
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(6));
    await new Promise((r) => setTimeout(r, 50));
    expect(searched).toEqual([1, 2, 3]);
  });
  it("on: nhentai Popular mode, open a tile and go back, the kept list stays (no new search request)", async () => {
    history.replaceState({}, "", "/see-all?source=nhentai&order=popular-today");
    const searched: string[] = [];
    const base = globalThis.fetch;
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      const ok = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
      if (url.pathname === "/api/search/filters") return ok({ sources: { nhentai: { order: ["newest", "popular-today"], rating: [], order_blocked_when: null } } });
      if (url.pathname === "/api/search") {
        const p = Number(url.searchParams.get("page") ?? "1");
        searched.push(`${p}:${url.searchParams.get("order") ?? ""}`);
        const items = [1, 2].map((n) => ({ source: "nhentai", post_id: `${p}${n}`, title: `p${p}${n}`, thumb_url: `/t/${p}${n}`, tags: [] }));
        return ok({ sections: [{ id: "nhentai", items, next_page: p < 3 ? p + 1 : null, pages: 3 }] });
      }
      return (base as typeof fetch)(input, init);
    });
    tl = await import("@testing-library/svelte");
    const { default: App } = await import("../App.svelte");
    const { container } = tl.render(App);
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(2));
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(4));
    nearEnd();
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(6));
    expect(searched).toEqual(["1:popular-today", "2:popular-today", "3:popular-today"]);
    const seeAll = location.pathname + location.search;

    container.querySelector<HTMLElement>("a.open")!.click();
    await vi.waitFor(() => expect(location.pathname).toMatch(/^\/web\/nhentai\//));
    history.back();
    await vi.waitFor(() => expect(location.pathname + location.search).toBe(seeAll));
    await vi.waitFor(() => expect(container.querySelectorAll(".tile.web").length).toBe(6));
    await new Promise((r) => setTimeout(r, 50));
    expect(searched).toEqual(["1:popular-today", "2:popular-today", "3:popular-today"]);
  });
});
