// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, cleanup, fireEvent, within, waitFor } from "@testing-library/svelte";
import App from "../App.svelte";
import { filterChips, DEFAULT_SITES, toggleSiteIn } from "../lib/query";

function mockMedia(matching: string[]) {
  vi.stubGlobal(
    "matchMedia",
    (q: string) => ({
      matches: matching.includes(q),
      media: q,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  );
}

async function openSites() {
  await fireEvent.click(screen.getByRole("button", { name: /^Sites:/ }));
  return screen.findByRole("menu", { name: "Sites" });
}
const siteRow = (menu: HTMLElement, id: string) => menu.querySelector<HTMLElement>(`[data-site="${id}"]`)!;

describe("filterChips", () => {
  const base = { chips: [], pill: "all" as const, sites: DEFAULT_SITES };

  it("is empty for the defaults", () => {
    expect(filterChips(base)).toEqual([]);
  });

  it("lists a non-default scope and sites, each with its clearing change", () => {
    const chips = filterChips({ ...base, pill: "images", sites: ["danbooru", "nhentai"] });
    expect(chips.map((c) => c.label)).toEqual(["Images", "Danbooru", "nhentai"]);
    expect(chips[0].remove).toEqual({ pill: "all" });
    expect(chips[2].remove).toEqual({ sites: ["danbooru"] });
  });

  it("shows no chip when no sites are selected", () => {
    expect(filterChips({ ...base, sites: [] })).toEqual([]);
  });

  it("toggleSiteIn keeps the canonical order", () => {
    expect(toggleSiteIn(["nhentai"], "danbooru")).toEqual(["danbooru", "nhentai"]);
  });
});

describe("Discover header", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", {
      getItem: () => null,
      setItem: () => {},
      removeItem: () => {},
      clear: () => {},
    });
    vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} unobserve() {} });
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    window.scrollTo = vi.fn();
    history.replaceState({}, "", "/?q=cat");
    globalThis.fetch = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ sections: [] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("names every site mark", async () => {
    render(App);
    const menu = await openSites();
    expect(siteRow(menu, "danbooru").textContent).toContain("Danbooru");
    expect(siteRow(menu, "gelbooru").textContent).toContain("Gelbooru");
  });

  it("has no Active filters row; the filter button shows the count", async () => {
    render(App);
    await fireEvent.click(siteRow(await openSites(), "gelbooru"));
    expect(await screen.findByRole("button", { name: "Filters (2 set)" })).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Active filters" })).toBeNull();
  });

  it("All clears the query and filter chips and shows the merged row", async () => {
    history.replaceState({}, "", "/?q=cat&src=images&sites=danbooru");
    render(App);
    expect(location.search).toMatch(/q=cat/);
    await fireEvent.click((await openSites()).querySelector<HTMLElement>("[data-all]")!);
    await waitFor(() => expect(location.search).not.toMatch(/q=cat/));
    expect(location.search).not.toMatch(/src=/);
    expect(location.search).toMatch(/all=1/);
    expect(screen.getByRole("button", { name: "Filters" })).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Active filters" })).toBeNull();
  });

  it("opens and closes the filter panel with an equal 2-column grid", async () => {
    render(App);
    expect(screen.queryByRole("dialog", { name: "Filters" })).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    const panel = screen.getByRole("dialog", { name: "Filters" });
    const scope = within(panel).getByTestId("scope-opts");
    const sites = within(panel).getByTestId("site-opts");
    expect(scope.querySelectorAll("button")).toHaveLength(5);
    expect(sites.querySelectorAll("button")).toHaveLength(4);
    const src = (await import("../lib/components/FilterPanel.svelte?raw")).default as string;
    expect(src).toMatch(/data-testid="scope-opts"/);
    expect(src).toMatch(/data-testid="site-opts"/);

    await fireEvent.click(within(panel).getByRole("button", { name: "Images" }));
    expect(screen.getByRole("button", { name: "Filters (1 set)" })).toBeTruthy();
    await fireEvent.click(within(panel).getByRole("button", { name: "Clear all" }));
    expect(screen.queryByRole("group", { name: "Active filters" })).toBeNull();

    await fireEvent.click(within(panel).getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("dialog", { name: "Filters" })).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await fireEvent.keyDown(document.activeElement ?? window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Filters" })).toBeNull();
  });

  it("moves focus into the panel, keeps Tab inside, and returns it to the filter button", async () => {
    render(App);
    const fib = screen.getByRole("button", { name: "Filters" });
    await fireEvent.click(fib);
    const panel = screen.getByRole("dialog", { name: "Filters" });
    await waitFor(() => expect(panel.contains(document.activeElement)).toBe(true));

    const done = within(panel).getByRole("button", { name: "Done" });
    done.focus();
    await fireEvent.keyDown(document.activeElement ?? panel, { key: "Tab" });
    expect(panel.contains(document.activeElement)).toBe(true);
    await fireEvent.keyDown(document.activeElement ?? panel, { key: "Tab", shiftKey: true });
    expect(panel.contains(document.activeElement)).toBe(true);

    await fireEvent.keyDown(document.activeElement ?? window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Filters" })).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "Filters" })));
  });

  it("uses the bottom bar layout on a portrait phone", async () => {
    mockMedia(["(max-width: 719px)"]);
    const { container } = render(App);
    const header = container.querySelector("h1")!.closest("header")!;
    const root = header.parentElement!;
    expect(header.classList.contains("contents")).toBe(true);
    expect(root.querySelector(".fixed.inset-x-0")).not.toBeNull();
    expect(root.querySelector("div.sticky.top-12.border-b")).toBeNull();
  });

  it("uses the landscape layout when the height is short", async () => {
    mockMedia(["(max-width: 719px)", "(max-height: 500px)"]);
    const { container } = render(App);
    const header = container.querySelector("h1")!.closest("header")!;
    const root = header.parentElement!;
    expect(header.classList.contains("contents")).toBe(true);
    expect(root.querySelector("div.sticky.top-12.border-b")).not.toBeNull();
    expect(root.querySelector(".fixed.inset-x-0")).toBeNull();
  });

  it("uses neither class on a desktop screen", async () => {
    mockMedia([]);
    const { container } = render(App);
    const header = container.querySelector("h1")!.closest("header")!;
    const root = header.parentElement!;
    expect(header.classList.contains("contents")).toBe(false);
    expect(root.querySelector(".fixed.inset-x-0")).toBeNull();
    expect(root.querySelector("div.sticky.top-12.border-b")).toBeNull();
  });
});
