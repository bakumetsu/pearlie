// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, cleanup, fireEvent } from "@testing-library/svelte";
import App from "../App.svelte";

function web(id: string) {
  return { source: "danbooru", post_id: id, title: `post ${id}`, thumb_url: `/t/${id}`, preview_url: `/p/${id}`, width: 100, height: 100, tags: [] };
}

let n = 0;

describe("SeeAll Filters open keeps the list", () => {
  let searches: URLSearchParams[];

  beforeEach(() => {
    vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {}, clear: () => {} });
    const obs = class {
      observe() {}
      disconnect() {}
      unobserve() {}
    };
    vi.stubGlobal("IntersectionObserver", obs);
    vi.stubGlobal("ResizeObserver", obs);
    window.scrollTo = vi.fn();
    n += 1;
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}`);
    searches = [];
    const json = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      if (url.pathname === "/api/options") return json({ sfw: false, sfw_set: true, player_rate: 1, player_rate_set: true, source_pace: {}, infinite_scroll: true });
      if (url.pathname === "/api/search/filters") return json({ sources: { danbooru: { order: ["newest", "score"], rating: ["g", "s"], order_blocked_when: null } } });
      if (url.pathname === "/api/search") {
        searches.push(url.searchParams);
        return json({ sections: [{ id: "danbooru", items: [web("1"), web("2")], next_page: 2, page_size: 60 }] });
      }
      return json({});
    });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  // T-526: the panel mounts at the end of the page before it is placed; a plain focus() scrolls to it.
  it("opening the desktop panel focuses without scrolling the page", async () => {
    Object.defineProperty(window, "innerWidth", { value: 1440, configurable: true, writable: true });
    const r = render(App);
    await vi.waitFor(() => expect(r.container.querySelectorAll(".tile.web").length).toBe(2));
    await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Filters" })).not.toBeNull());
    const focus = vi.spyOn(HTMLElement.prototype, "focus");
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await vi.waitFor(() => expect(document.querySelector("[data-popover-content]")).not.toBeNull());
    await new Promise((res) => setTimeout(res, 50));
    const inPanel = focus.mock.calls.filter((_c, i) => document.querySelector("[data-popover-content]")?.contains(focus.mock.contexts[i] as Node));
    expect(inPanel.length).toBeGreaterThan(0);
    for (const c of inPanel) expect(c[0]).toEqual({ preventScroll: true });
    focus.mockRestore();
  });

  for (const width of [500, 1024]) {
    it(`opening the sheet alone sends no new request (width ${width})`, async () => {
      Object.defineProperty(window, "innerWidth", { value: width, configurable: true, writable: true });
      const r = render(App);
      await vi.waitFor(() => expect(r.container.querySelectorAll(".tile.web").length).toBe(2));
      await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Filters" })).not.toBeNull());
      const before = searches.length;
      const urlBefore = location.search;
      await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
      await new Promise((res) => setTimeout(res, 50));
      expect(location.search).toBe(urlBefore);
      expect(searches.length).toBe(before);
    });
  }
});
