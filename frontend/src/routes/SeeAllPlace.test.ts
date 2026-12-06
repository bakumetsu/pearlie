// @vitest-environment jsdom
import { describe, it, expect, beforeAll, beforeEach, afterEach, vi } from "vitest";

// D-62: an infinite web list keeps ?page=N&at=<post id> in the URL. Mocked /api/search, no real site.
function post(page: number, i: number) {
  return {
    source: "nhentai",
    post_id: String(page * 1000 + i),
    thumb_url: `/t/${page}/${i}`,
    preview_url: `/p/${page}/${i}`,
    media_kind: "image",
    title: `Book ${page}-${i}`,
    tags: [],
    target: "stump",
    saveable: true,
    owned: false,
    width: 350,
    height: 500,
  };
}

describe("SeeAll URL place (infinite web list)", () => {
  let requested: number[];
  let tl: typeof import("@testing-library/svelte");

  beforeAll(async () => {
    await import("@testing-library/svelte");
    await import("../App.svelte");
  }, 60_000);

  beforeEach(() => {
    vi.resetModules();
    vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {}, clear: () => {} });
    vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} unobserve() {} });
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    window.scrollTo = vi.fn();
    requested = [];
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      const json = (body: unknown, status = 200) =>
        Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
      if (url.pathname === "/api/options") {
        return json({ sfw: false, sfw_set: true, player_rate: 1, player_rate_set: true, source_pace: {}, infinite_scroll: true });
      }
      if (url.pathname === "/api/search") {
        const p = Number(url.searchParams.get("page") ?? "1");
        requested.push(p);
        return json({
          q: "",
          sections: [{ id: "nhentai", title: "nhentai", items: [0, 1, 2].map((i) => post(p, i)), total: 90, next_page: p < 3 ? p + 1 : null, page: p, pages: 3, page_size: 3 }],
        });
      }
      return json({}, 404);
    });
  });

  afterEach(() => {
    tl?.cleanup();
    vi.unstubAllGlobals();
  });

  async function open(url: string) {
    history.replaceState({}, "", url);
    tl = await import("@testing-library/svelte");
    const { default: App } = await import("../App.svelte");
    const r = tl.render(App);
    await vi.waitFor(() => expect(r.container.querySelectorAll(".tile").length).toBe(3));
    return r;
  }

  it("reload at ?page=2&at=<id> fetches page 2 only and keeps the URL", async () => {
    const r = await open("/see-all?source=nhentai&page=2&at=2001");
    expect(requested).toEqual([2]);
    expect(r.container.querySelector('a.open[href$="/2001"]')).toBeTruthy();
    expect(location.search).toContain("page=2");
    expect(location.search).toContain("at=2001");
  });

  it("a tile that is gone opens the top of page N, no error", async () => {
    const r = await open("/see-all?source=nhentai&page=2&at=99999");
    expect(requested).toEqual([2]);
    expect(r.container.querySelector('a.open[href$="/2000"]')).toBeTruthy();
    expect(tl.screen.queryByText("Retry")).toBeNull();
  });

  it("page 1 and a missing page start at page 1 and write no params", async () => {
    await open("/see-all?source=nhentai&at=1001");
    expect(requested).toEqual([1]);
    expect(location.search).not.toContain("page=");
  });

  it("a scroll write replaces the entry: history.length unchanged", async () => {
    await open("/see-all?source=nhentai&page=2&at=2001");
    const before = history.length;
    window.dispatchEvent(new Event("scroll"));
    await new Promise((res) => setTimeout(res, 400));
    expect(history.length).toBe(before);
    expect(requested).toEqual([2]);
  });
});
