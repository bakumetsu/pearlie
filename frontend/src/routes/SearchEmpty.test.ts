// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup, fireEvent, screen } from "@testing-library/svelte";
import App from "../App.svelte";

const OPTIONS = {
  sfw: false, sfw_set: true, player_rate: 1, player_rate_set: true, profile: "desktop",
  backdrop_strength: 60, backdrop_wall: true, backdrop_item: true, backdrop_lightbox: true,
  allow_blurred_tags: false, trash_retention_days: 7, images_per_site: 10, stump_scan_wait_s: 10,
  source_pace: {}, tapped_first: false, hidden_sites: [], site_order: ["danbooru", "gelbooru", "rule34", "nhentai"],
};

function post(source: string, i: number) {
  return { source, post_id: String(i), thumb_url: `/t/${i}`, preview_url: `/p/${i}`, media_kind: "image", title: `${source} ${i}`, tags: [], target: "stash", saveable: true, owned: false };
}

async function openSites() {
  await fireEvent.click(screen.getByRole("button", { name: /^Sites:/ }));
  return screen.findByRole("menu", { name: "Sites" });
}
const siteRow = (menu: HTMLElement, id: string) => menu.querySelector<HTMLElement>(`[data-site="${id}"]`)!;

describe("Discover with no site selected", () => {
  let searches: string[][];
  let merged: number;
  let store: Map<string, string>;

  beforeEach(() => {
    store = new Map();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: () => {},
      clear: () => {},
    });
    vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} unobserve() {} });
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    window.scrollTo = vi.fn();
    history.replaceState({}, "", "/");
    searches = [];
    merged = 0;
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      let body: unknown = { sections: [] };
      if (url.pathname === "/api/search") {
        const sources = (url.searchParams.get("sources") ?? "").split(",");
        searches.push(sources);
        body = { sections: sources.map((id) => ({ id, title: id, items: [] })) };
      } else if (url.pathname === "/api/discover/merged") {
        merged++;
        body = { items: [post("danbooru", 1), post("gelbooru", 2)], sites: [{ id: "danbooru", state: "ok" }, { id: "gelbooru", state: "ok" }], hidden: 0, pending: false };
      } else if (url.pathname === "/api/options") {
        body = OPTIONS;
      }
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
    });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  const settle = () => new Promise((r) => setTimeout(r, 450));

  it("shows the empty state with no site and no All, and sends no search", async () => {
    history.replaceState({}, "", "/?q=cat&all=0&sites=");
    render(App);
    await settle();
    expect(screen.getByText("No site selected")).toBeTruthy();
    expect(searches).toEqual([]);
    expect(merged).toBe(0);
  });

  it("keeps the empty state after a reload of a ?sites= address (no fall back to All)", async () => {
    history.replaceState({}, "", "/?q=cat&sites=");
    render(App);
    await settle();
    expect(screen.getByText("No site selected")).toBeTruthy();
    expect(new URL(location.href).searchParams.get("sites")).toBe("");
    expect(searches).toEqual([]);
    expect(merged).toBe(0);
  });

  it("unticking the last site gives the empty state", async () => {
    history.replaceState({}, "", "/?q=cat&sites=danbooru");
    render(App);
    await settle();
    const before = searches.length;
    await fireEvent.click(siteRow(await openSites(), "danbooru"));
    await settle();
    expect(screen.getByText("No site selected")).toBeTruthy();
    expect(searches.length).toBe(before);
  });

  it("a site tick while All is on keeps the chips", async () => {
    history.replaceState({}, "", "/?q=cat&all=1");
    render(App);
    await settle();
    await fireEvent.click(siteRow(await openSites(), "gelbooru"));
    await settle();
    expect(new URL(location.href).searchParams.get("q")).toBe("cat");
    expect(searches.at(-1)).toContain("gelbooru");
  });
});
