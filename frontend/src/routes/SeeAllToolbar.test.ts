// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, cleanup, fireEvent } from "@testing-library/svelte";
import App from "../App.svelte";
import { options } from "../lib/stores/options.svelte";
import toolbarSrc from "../lib/browse/Toolbar.svelte?raw";
import sheetSrc from "../lib/browse/FilterSheet.svelte?raw";
import seeAllSrc from "./SeeAll.svelte?raw";

function web(id: string) {
  return { source: "danbooru", post_id: id, title: `post ${id}`, thumb_url: `/t/${id}`, preview_url: `/p/${id}`, width: 100, height: 100, tags: [] };
}

let n = 0; // the grid store outlives a test: a fresh query per test avoids adopting the last one

describe("SeeAll toolbar", () => {
  let searches: URLSearchParams[];
  let lists: URLSearchParams[];
  let caps: Record<string, unknown> | null;
  let filtersMode: "ok" | "fail" | "hold";
  let sectionNotice: unknown;
  let sectionError: unknown;
  let sectionEmpty: boolean;
  let infiniteScroll: boolean;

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
    Object.defineProperty(window, "innerWidth", { value: 1024, configurable: true, writable: true });
    n += 1;
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}`);
    searches = [];
    lists = [];
    caps = { danbooru: { order: ["newest", "score"], rating: ["g", "s", "q", "e"], order_blocked_when: null } };
    filtersMode = "ok";
    sectionNotice = null;
    sectionError = null;
    sectionEmpty = false;
    infiniteScroll = false;
    const json = (body: unknown, status = 200) =>
      Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      if (url.pathname === "/api/view-settings") return json({}, 404);
      if (url.pathname === "/api/options") return json({ sfw: false, sfw_set: true, player_rate: 1, player_rate_set: true, source_pace: {}, infinite_scroll: infiniteScroll });
      if (url.pathname === "/api/search/filters") {
        if (filtersMode === "hold") return new Promise(() => {});
        return filtersMode === "fail" ? json({}, 500) : json({ sources: caps });
      }
      if (url.pathname === "/api/search") {
        searches.push(url.searchParams);
        return json({ sections: [{ id: "danbooru", items: sectionEmpty ? [] : [web("1"), web("2")], next_page: null, page_size: 60, notice: sectionNotice, error: sectionError }] });
      }
      if (url.pathname.startsWith("/api/library/")) {
        lists.push(url.searchParams);
        return json({ items: [], page: 1, page_size: 60, total: 0, pages: 1, next_page: null });
      }
      return json({});
    });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  async function ready(toolbar = true) {
    const r = render(App);
    await vi.waitFor(() => expect(r.container.querySelectorAll(".tile.web").length).toBe(2));
    if (toolbar) await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Filters" })).not.toBeNull());
    return r;
  }

  async function openFilters() {
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await screen.findByRole("radiogroup", { name: "Sort", hidden: true }).catch(() => null);
  }
  const radio = (name: string) => screen.getByRole("radio", { name, hidden: true });
  const check = (name: string) => screen.getByRole("checkbox", { name, hidden: true });

  it("shows N shown for a web list with no total", async () => {
    await ready();
    expect(screen.getByTestId("shown").textContent).toBe("2 shown");
  });

  it("shows the range on top and N shown under it, none under the pager", async () => {
    await ready();
    const range = screen.getByTestId("range");
    const shown = screen.getByTestId("shown");
    expect(range.textContent).toBe("1-2");
    expect(range.parentElement).toBe(shown.parentElement);
    expect(range.nextElementSibling).toBe(shown);
    expect(range.closest("header")).not.toBeNull();
    expect(screen.getAllByText("1-2").length).toBe(1);
  });

  it("infinite scroll shows no range", async () => {
    await ready();
    await vi.waitFor(() => expect(options.values).not.toBeNull());
    expect(screen.queryByTestId("range")).not.toBeNull();
    options.set({ infinite_scroll: true });
    try {
      await vi.waitFor(() => expect(screen.queryByTestId("range")).toBeNull());
    } finally {
      options.set({ infinite_scroll: false });
    }
  });

  it("desktop: Sort radio is one request with order=score", async () => {
    await ready();
    expect(searches.length).toBe(1);
    expect(searches[0].has("order")).toBe(false);
    await openFilters();
    await fireEvent.click(radio("Top score"));
    await vi.waitFor(() => expect(searches.length).toBe(2));
    expect(searches[1].get("order")).toBe("score");
    expect(location.search).toContain("order=score");
  });

  it("desktop: Rating checks commit one request each and send a csv", async () => {
    await ready();
    await openFilters();
    await fireEvent.click(check("Sensitive"));
    await vi.waitFor(() => expect(searches.length).toBe(2));
    await fireEvent.click(check("General"));
    await vi.waitFor(() => expect(searches.length).toBe(3));
    expect(searches[2].get("rating")).toBe("g,s");
    expect(location.search).toContain("rating=g%2Cs");
  });

  it("no filter pills render; the panel shows the chosen Sort and Rating, badge counts both", async () => {
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}&order=score&rating=g,s`);
    const { container } = await ready();
    expect(searches[0].get("order")).toBe("score");
    expect(searches[0].get("rating")).toBe("g,s");
    expect(container.querySelector(".f-chips, .f-chip")).toBeNull();
    expect(screen.getByTestId("filter-badge").textContent).toBe("2");
    await openFilters();
    expect(radio("Top score").getAttribute("aria-checked")).toBe("true");
    expect((check("General") as HTMLInputElement).checked).toBe(true);
    expect((check("Explicit") as HTMLInputElement).checked).toBe(false);
  });

  it("there is no Reset button anywhere", async () => {
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}&order=score&rating=g`);
    await ready();
    await openFilters();
    expect(screen.queryByRole("button", { name: "Reset", hidden: true })).toBeNull();
  });

  it("web: Favorites is hidden", async () => {
    await ready();
    expect(screen.queryByRole("button", { name: "Favorites" })).toBeNull();
  });

  it("web: the Filters panel has no Only favorites row", async () => {
    await ready();
    await openFilters();
    expect(screen.queryByRole("checkbox", { name: "Only favorites", hidden: true })).toBeNull();
  });

  it("an unknown sort value from the site shows its name capitalised", async () => {
    caps = { danbooru: { order: ["newest", "popular-week", "weird-new"], rating: [], order_blocked_when: null } };
    await ready();
    await openFilters();
    const labels = screen.getAllByRole("radio", { hidden: true }).map((o) => o.textContent?.trim());
    expect(labels).toEqual(["Newest", "Popular this week", "Weird new"]);
  });

  it("phone: sheet batches changes into one request on Apply", async () => {
    Object.defineProperty(window, "innerWidth", { value: 400, configurable: true, writable: true });
    await ready();
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await fireEvent.click(screen.getByRole("button", { name: "Top score" }));
    await fireEvent.click(screen.getByRole("button", { name: "Explicit" }));
    await fireEvent.click(screen.getByRole("button", { name: "General" }));
    expect(searches.length).toBe(1);
    await fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await vi.waitFor(() => expect(searches.length).toBe(2));
    expect(searches[1].get("order")).toBe("score");
    expect(searches[1].get("rating")).toBe("g,e");
    expect(screen.getByTestId("filter-badge").textContent).toBe("2");
    expect(screen.queryByRole("dialog", { name: "Filters" })).toBeNull();
  });

  it("phone: Apply with nothing changed sends nothing", async () => {
    Object.defineProperty(window, "innerWidth", { value: 400, configurable: true, writable: true });
    await ready();
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await fireEvent.click(screen.getByRole("button", { name: "Apply" }));
    await new Promise((r) => setTimeout(r, 30));
    expect(searches.length).toBe(1);
  });

  it("library: Sort radios and Only favorites; no Rating, no Reset", async () => {
    history.replaceState({}, "", `/library/stash/images?q=lib${n}`);
    render(App);
    await vi.waitFor(() => expect(lists.length).toBe(1));
    await openFilters();
    expect(screen.getAllByRole("radio", { hidden: true }).map((o) => o.textContent?.trim())).toEqual(["Newest", "Rating", "Random"]);
    expect(screen.queryByRole("group", { name: "Rating", hidden: true })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reset", hidden: true })).toBeNull();
    expect(lists[0].has("order")).toBe(false);
    await fireEvent.click(check("Only favorites"));
    await vi.waitFor(() => expect(lists.length).toBe(2));
    expect(lists[1].get("favorite")).toBe("true");
    expect(screen.getByTestId("filter-badge").textContent).toBe("1");
    await fireEvent.click(radio("Rating"));
    await vi.waitFor(() => expect(lists.length).toBe(3));
    expect(lists[2].get("sort")).toBe("rating");
  });

  it("desktop: Sort is disabled with a hint once the words reach order_blocked_when", async () => {
    caps = { danbooru: { order: ["newest", "score"], rating: ["g", "s", "q", "e"], order_blocked_when: 2 } };
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}+dog`);
    await ready();
    await openFilters();
    await vi.waitFor(() => expect((radio("Top score") as HTMLButtonElement).disabled).toBe(true));
    expect(screen.getByRole("radiogroup", { name: "Sort", hidden: true }).getAttribute("title")).toMatch(/tag limit/);
  });

  it("Sort stays enabled below order_blocked_when", async () => {
    caps = { danbooru: { order: ["newest", "score"], rating: ["g", "s", "q", "e"], order_blocked_when: 2 } };
    await ready();
    await vi.waitFor(() => expect(searches.length).toBe(1));
    await openFilters();
    expect((radio("Top score") as HTMLButtonElement).disabled).toBe(false);
  });

  it("rating options come from the site's list (no Sensitive)", async () => {
    caps = { danbooru: { order: ["newest", "score"], rating: ["g", "q", "e"], order_blocked_when: null } };
    await ready();
    await openFilters();
    expect(screen.queryByRole("checkbox", { name: "Sensitive", hidden: true })).toBeNull();
    expect(check("Questionable")).toBeTruthy();
  });

  it("hides the toolbar when the site lists no order or rating", async () => {
    caps = { danbooru: { order: [], rating: [] } };
    await ready(false);
    await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Filters" })).toBeNull());
  });

  it("shows no filter controls while /api/search/filters is loading", async () => {
    filtersMode = "hold";
    await ready(false);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByRole("button", { name: "Filters" })).toBeNull();
    expect(searches.length).toBe(1);
  });

  it("hides the toolbar and keeps the plain list when /api/search/filters fails", async () => {
    filtersMode = "fail";
    await ready(false);
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.queryByRole("button", { name: "Filters" })).toBeNull();
    expect(screen.getByTestId("shown").textContent).toBe("2 shown");
  });

  it("shows the section's filter_notice", async () => {
    sectionNotice = { code: "filter_notice", message: "Rating filtered on this page only" };
    const { container } = await ready();
    expect(container.querySelector("p[role=\"status\"]")?.textContent).toBe("Rating filtered on this page only");
  });

  it("a failed section shows the error with Retry, not Nothing here", async () => {
    sectionError = { code: "upstream_error", message: "Danbooru is down" };
    sectionEmpty = true;
    render(App);
    expect(await screen.findByText(/Danbooru is down/)).toBeTruthy();
    expect(screen.queryByText(/^No results for/)).toBeNull();
    sectionError = null;
    await fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await vi.waitFor(() => expect(screen.getByText(/^No results for/)).toBeTruthy());
  });

  it("filter_dropped shows as a notice next to the results", async () => {
    sectionError = { code: "filter_dropped", message: "Ignored: dog (Danbooru allows 2 tags)" };
    const { container } = await ready();
    expect(container.querySelector("p[role=\"status\"]")?.textContent).toContain("Ignored: dog");
  });

  it("Filters panel closes on outside click and Escape", async () => {
    await ready();
    await openFilters();
    expect(screen.queryByRole("radiogroup", { name: "Sort", hidden: true })).not.toBeNull();
    await fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    await vi.waitFor(() => expect(screen.queryByRole("radiogroup", { name: "Sort", hidden: true })).toBeNull());
    await openFilters();
    await fireEvent.pointerDown(document.body);
    await vi.waitFor(() => expect(screen.queryByRole("radiogroup", { name: "Sort", hidden: true })).toBeNull());
  });

  it("blocked Sort sends no order=score", async () => {
    caps = { danbooru: { order: ["newest", "score"], rating: ["g", "s", "q", "e"], order_blocked_when: 2 } };
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}+dog&order=score`);
    await ready();
    await vi.waitFor(() => expect(searches.length).toBeGreaterThan(0));
    expect(searches[searches.length - 1].has("order")).toBe(false);
  });

  it("ignores an order or rating the site does not list", async () => {
    caps = { danbooru: { order: ["newest"], rating: ["g", "q"], order_blocked_when: null } };
    history.replaceState({}, "", `/see-all?source=danbooru&q=cat${n}&order=score&rating=g,s`);
    await ready(false);
    await vi.waitFor(() => expect(searches.length).toBeGreaterThan(1));
    const last = searches[searches.length - 1];
    expect(last.has("order")).toBe(false);
    expect(last.get("rating")).toBe("g");
  });

  it("desktop: Back, title, search, Filters, View and count share one row", async () => {
    await ready();
    const rows = document.querySelectorAll('header.sticky div[class~="min-[720px]:flex-nowrap"]');
    expect(rows.length).toBe(1);
    const row = rows[0];
    expect(row.querySelector('[aria-label="Filters"]')).toBeTruthy();
    expect(row.querySelector('[aria-label^="View"]')).toBeTruthy();
    expect(row.querySelector('[data-testid="shown"], [data-testid="count"]')).toBeTruthy();
  });

  it("header hides on scroll down, shows on scroll up and on focus", async () => {
    await ready();
    const header = document.querySelector("header.sticky") as HTMLElement;
    const scrollTo = async (y: number) => {
      Object.defineProperty(window, "scrollY", { value: y, configurable: true, writable: true });
      await fireEvent.scroll(window);
    };
    await scrollTo(600);
    await scrollTo(700);
    expect(header.classList.contains("-translate-y-full")).toBe(true);
    await scrollTo(650);
    expect(header.classList.contains("-translate-y-full")).toBe(false);
    await scrollTo(800);
    expect(header.classList.contains("-translate-y-full")).toBe(true);
    await fireEvent.focusIn(header);
    expect(header.classList.contains("-translate-y-full")).toBe(false);
    await scrollTo(0);
  });

  it("header stays visible while the Filters panel is open", async () => {
    await ready();
    const header = document.querySelector("header.sticky") as HTMLElement;
    await openFilters();
    Object.defineProperty(window, "scrollY", { value: 900, configurable: true, writable: true });
    await fireEvent.scroll(window);
    expect(header.classList.contains("-translate-y-full")).toBe(false);
    Object.defineProperty(window, "scrollY", { value: 0, configurable: true, writable: true });
  });

  it("touch targets are at least 44px", () => {
    // Toolbar controls come from the shared 44 px Button, Checkbox and PanelPopover (checked in touchTargets.test).
    expect(toolbarSrc).toMatch(/import Button from "\.\.\/ui\/Button\.svelte"/);
    expect(toolbarSrc).toMatch(/import PanelPopover from "\.\/PanelPopover\.svelte"/);
    expect(sheetSrc).toMatch(/import Button from "\.\.\/ui\/Button\.svelte"/);
    expect(sheetSrc.match(/<Button variant="chip"/g)?.length).toBeGreaterThanOrEqual(2);
  });

  it("phone keeps a wrapping toolbar row; nowrap only from 720px", () => {
    expect(seeAllSrc).toMatch(/class="flex flex-wrap items-center gap-2 min-\[720px\]:flex-nowrap"/);
  });
});
