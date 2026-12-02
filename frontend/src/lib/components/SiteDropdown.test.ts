// @vitest-environment jsdom
import { describe, it, expect, afterEach } from "vitest";
import { vi } from "vitest";
import { render, screen, cleanup, fireEvent, within, waitFor } from "@testing-library/svelte";
import SiteDropdown from "./SiteDropdown.svelte";
import { effectiveSites, orderedSites, moveSite } from "../query";

afterEach(cleanup);

type Props = Record<string, unknown>;
const noop = () => {};
async function mount(props: Props = {}) {
  const r = render(SiteDropdown, { sites: [], onsites: noop, ...props } as never);
  await fireEvent.click(screen.getByRole("button", { name: /^Sites:/ }));
  const menu = await screen.findByRole("menu", { name: "Sites" });
  return { ...r, menu };
}
const rowNames = (menu: HTMLElement) => within(menu).getAllByRole("menuitemcheckbox").map((r) => r.textContent?.trim().replace(/⠿$/, ""));
const pill = () => screen.getByRole("button", { name: /^Sites:/ });

describe("SiteDropdown pill", () => {
  it("shows the one site's name", () => {
    render(SiteDropdown, { sites: ["gelbooru"], onsites: noop });
    expect(pill().getAttribute("aria-label")).toBe("Sites: Gelbooru");
    expect(pill().textContent).toContain("Gelbooru");
    expect(pill().getAttribute("aria-haspopup")).toBe("menu");
  });

  it("shows stacked icons, a count and N sites for 2 or more", () => {
    render(SiteDropdown, { sites: ["danbooru", "gelbooru"], onsites: noop });
    expect(pill().getAttribute("aria-label")).toBe("Sites: Danbooru, Gelbooru");
    expect(pill().querySelectorAll("[data-stack] img")).toHaveLength(2);
    expect(pill().querySelector("[data-count]")?.textContent).toBe("2");
    expect(pill().querySelector("[data-label]")?.textContent).toBe("2 sites");
  });

  it("draws no outline ring or overlap on the stacked icons", () => {
    render(SiteDropdown, { sites: ["danbooru", "gelbooru", "rule34"], onsites: noop });
    const stack = pill().querySelector("[data-stack]")!;
    expect(stack.outerHTML).not.toMatch(/ring-|-ml-/);
  });

  it("stacks at most 3 icons for 4 sites", () => {
    render(SiteDropdown, { sites: ["danbooru", "gelbooru", "rule34", "nhentai"], onsites: noop });
    expect(pill().querySelectorAll("[data-stack] img")).toHaveLength(3);
    expect(pill().querySelector("[data-label]")?.textContent).toBe("4 sites");
  });

  it("names the sites in the saved order", () => {
    render(SiteDropdown, { sites: ["danbooru", "gelbooru"], onsites: noop, order: ["gelbooru", "danbooru"] });
    expect(pill().getAttribute("aria-label")).toBe("Sites: Gelbooru, Danbooru");
  });

  it("shows All with the layers icon", () => {
    render(SiteDropdown, { sites: [], all: true, onsites: noop, onall: noop });
    expect(pill().getAttribute("aria-label")).toBe("Sites: All");
    expect(pill().textContent).toContain("All");
    expect(pill().querySelector("svg")).not.toBeNull();
  });

  it("shows No site when nothing is ticked", () => {
    render(SiteDropdown, { sites: [], onsites: noop });
    expect(pill().getAttribute("aria-label")).toBe("Sites: none");
    expect(pill().querySelector("[data-empty-icon]")).not.toBeNull();
    expect(pill().textContent).toContain("No site");
  });

  it("hides the name with names={false} but keeps the count for 2+", () => {
    const { unmount } = render(SiteDropdown, { sites: ["danbooru"], onsites: noop, names: false });
    expect(pill().querySelector("[data-label]")).toBeNull();
    unmount();
    render(SiteDropdown, { sites: ["danbooru", "gelbooru"], onsites: noop, names: false });
    expect(pill().querySelector("[data-label]")).toBeNull();
    expect(pill().querySelector("[data-count]")?.className).not.toContain("@min-[900px]:hidden");
  });

  it("scales by width: label hidden below 480, N sites only from 900", () => {
    render(SiteDropdown, { sites: ["danbooru", "gelbooru"], onsites: noop });
    const label = pill().querySelector("[data-label]")!;
    expect(label.className).toContain("@max-[479px]:hidden");
    expect(label.className).toContain("@min-[900px]:inline");
    expect(pill().querySelector("[data-count]")?.className).toContain("@min-[900px]:hidden");
  });

  it("an icon-only pill is capped at 72 px", () => {
    render(SiteDropdown, { sites: ["danbooru"], onsites: noop, phone: true });
    expect(pill().className).toContain("@max-[479px]:max-w-[72px]");
  });
});

describe("SiteDropdown menu", () => {
  it("is closed first, then lists All, then one row per site", async () => {
    render(SiteDropdown, { sites: [], onsites: noop, all: false, onall: noop });
    expect(screen.queryByRole("menu")).toBeNull();
    await fireEvent.click(pill());
    const menu = await screen.findByRole("menu", { name: "Sites" });
    expect(rowNames(menu)).toEqual(["All", "Danbooru", "Gelbooru", "Rule34", "nhentai"]);
    expect(menu.querySelector("hr")).not.toBeNull();
  });

  it("has no All row unless asked", async () => {
    const { menu } = await mount();
    expect(menu.querySelector("[data-all]")).toBeNull();
  });

  it("follows the saved order", async () => {
    const { menu } = await mount({ order: ["rule34", "danbooru"] });
    expect(rowNames(menu)).toEqual(["Rule34", "Danbooru", "Gelbooru", "nhentai"]);
  });

  it("ticks the sites by aria-checked", async () => {
    const { menu } = await mount({ sites: ["gelbooru"] });
    const checked = within(menu).getAllByRole("menuitemcheckbox").filter((r) => r.getAttribute("aria-checked") === "true");
    expect(checked.map((r) => r.getAttribute("data-site"))).toEqual(["gelbooru"]);
  });

  it("shows the backend icon for each site row", async () => {
    const { menu } = await mount();
    const imgs = Array.from(menu.querySelectorAll("img")).map((i) => i.getAttribute("src"));
    expect(imgs).toEqual(["/api/site-icons/danbooru", "/api/site-icons/gelbooru", "/api/site-icons/rule34", "/api/site-icons/nhentai"]);
    menu.querySelectorAll("img").forEach((img) => expect(img.getAttribute("data-sfw-shown")).toBe("1"));
  });

  it("falls back to the letter when the icon fails", async () => {
    const { menu } = await mount();
    const row = menu.querySelector<HTMLElement>('[data-site="gelbooru"]')!;
    await fireEvent.error(row.querySelector("img")!);
    expect(row.querySelector("img")).toBeNull();
    expect(row.textContent).toContain("G");
    expect(menu.querySelectorAll("img")).toHaveLength(3);
  });

  it("leaves a hidden site out", async () => {
    const { menu } = await mount({ sites: ["danbooru"], hidden: ["gelbooru", "rule34"] });
    expect(rowNames(menu)).toEqual(["Danbooru", "nhentai"]);
  });

  it("a tick calls ontap then onsites with the site added, and the menu stays open", async () => {
    const calls: string[] = [];
    const onsites = vi.fn(() => calls.push("sites"));
    const ontap = vi.fn(() => calls.push("tap"));
    const { menu } = await mount({ sites: ["danbooru"], onsites, ontap });
    await fireEvent.click(menu.querySelector('[data-site="rule34"]')!);
    expect(ontap).toHaveBeenCalledWith("rule34");
    expect(onsites).toHaveBeenCalledWith(["danbooru", "rule34"]);
    expect(calls).toEqual(["tap", "sites"]);
    expect(screen.queryByRole("menu")).not.toBeNull();
  });

  it("a tick while All is on gives only that site", async () => {
    const onsites = vi.fn();
    const { menu } = await mount({ sites: [], all: true, onall: noop, onsites });
    await fireEvent.click(menu.querySelector('[data-site="gelbooru"]')!);
    expect(onsites).toHaveBeenCalledWith(["gelbooru"]);
  });

  it("unticking the last site sends an empty list", async () => {
    const onsites = vi.fn();
    const { menu } = await mount({ sites: ["danbooru"], onsites });
    await fireEvent.click(menu.querySelector('[data-site="danbooru"]')!);
    expect(onsites).toHaveBeenCalledWith([]);
  });

  it("the All row calls onall when All is off", async () => {
    const onall = vi.fn();
    const { menu } = await mount({ sites: ["danbooru"], all: false, onall });
    const row = menu.querySelector("[data-all]")!;
    expect(row.getAttribute("aria-checked")).toBe("false");
    await fireEvent.click(row);
    expect(onall).toHaveBeenCalledTimes(1);
  });

  it("a tap on All while All is ticked does nothing", async () => {
    const onall = vi.fn();
    const onsites = vi.fn();
    const { menu } = await mount({ sites: [], all: true, onall, onsites });
    const row = menu.querySelector("[data-all]")!;
    expect(row.getAttribute("aria-checked")).toBe("true");
    expect(row.getAttribute("aria-disabled")).toBe("true");
    await fireEvent.click(row);
    await fireEvent.keyDown(row, { key: "Enter" });
    expect(onall).not.toHaveBeenCalled();
    expect(onsites).not.toHaveBeenCalled();
  });

  it("closes on Escape", async () => {
    await mount();
    await fireEvent.keyDown(document.activeElement ?? document.body, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("closes on an outside click", async () => {
    await mount();
    const out = document.createElement("div");
    document.body.appendChild(out);
    await fireEvent.pointerDown(out);
    await fireEvent.pointerUp(out);
    await fireEvent.click(out);
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("moves the focus with the arrow keys and ticks with Space", async () => {
    const onsites = vi.fn();
    const { menu } = await mount({ sites: ["danbooru"], onsites });
    const rows = within(menu).getAllByRole("menuitemcheckbox");
    await waitFor(() => expect(document.activeElement).toBe(rows[0]));
    await fireEvent.keyDown(rows[0], { key: "ArrowDown" });
    expect(document.activeElement).toBe(rows[1]);
    await fireEvent.keyDown(rows[1], { key: "End" });
    expect(document.activeElement).toBe(rows[3]);
    await fireEvent.keyDown(rows[3], { key: " " });
    expect(onsites).toHaveBeenCalledWith(["danbooru", "nhentai"]);
  });
});

describe("effectiveSites", () => {
  it("drops hidden sites", () => {
    expect(effectiveSites(["danbooru", "nhentai"], ["nhentai"])).toEqual(["danbooru"]);
  });

  it("moves a hidden active site to the first visible one", () => {
    expect(effectiveSites(["danbooru"], ["danbooru"])).toEqual(["gelbooru"]);
    expect(effectiveSites(["danbooru"], ["danbooru", "gelbooru"])).toEqual(["rule34"]);
  });

  it("keeps an empty selection and handles everything hidden", () => {
    expect(effectiveSites([], ["danbooru"])).toEqual([]);
    expect(effectiveSites(["danbooru"], ["danbooru", "gelbooru", "rule34", "nhentai"])).toEqual([]);
  });
});

describe("orderedSites / moveSite", () => {
  it("appends unknown sites and drops invalid names", () => {
    expect(orderedSites(["rule34", "bogus", "rule34", "danbooru"])).toEqual(["rule34", "danbooru", "gelbooru", "nhentai"]);
    expect(orderedSites(undefined)).toEqual(["danbooru", "gelbooru", "rule34", "nhentai"]);
  });

  it("moves a site to where another sits", () => {
    const o = orderedSites(undefined);
    expect(moveSite(o, "nhentai", "danbooru")).toEqual(["nhentai", "danbooru", "gelbooru", "rule34"]);
    expect(moveSite(o, "danbooru", "rule34")).toEqual(["gelbooru", "rule34", "danbooru", "nhentai"]);
    expect(moveSite(o, "danbooru", "danbooru")).toEqual(o);
  });
});

describe("SiteDropdown reorder", () => {
  // jsdom has no layout: each row is 50 px high, in menu order.
  function layout() {
    const rows = Array.from(document.querySelectorAll<HTMLElement>("[data-site]"));
    rows.forEach((b, i) => {
      b.getBoundingClientRect = () => ({ left: 0, right: 200, top: i * 50, bottom: i * 50 + 50, width: 200, height: 50, x: 0, y: i * 50, toJSON() {} }) as DOMRect;
    });
  }
  const ptr = (type: string, y: number, pointerType: string) => {
    const e = new Event(type, { bubbles: true }) as Event & Record<string, unknown>;
    Object.assign(e, { clientX: 10, clientY: y, pointerType, button: 0 });
    window.dispatchEvent(e);
  };
  const down = (el: Element, y: number, pointerType: string) =>
    fireEvent(el, Object.assign(new Event("pointerdown", { bubbles: true }), { clientX: 10, clientY: y, pointerType, button: 0 }));
  const row = (id: string) => document.querySelector<HTMLElement>(`[data-site="${id}"]`)!;

  it("drags with the mouse and saves once on release", async () => {
    const onreorder = vi.fn();
    const onsites = vi.fn();
    await mount({ onsites, onreorder });
    layout();
    await down(row("danbooru"), 25, "mouse");
    ptr("pointermove", 60, "mouse");
    ptr("pointermove", 125, "mouse");
    expect(onreorder).not.toHaveBeenCalled();
    ptr("pointerup", 125, "mouse");
    expect(onreorder).toHaveBeenCalledTimes(1);
    expect(onreorder).toHaveBeenCalledWith(["gelbooru", "rule34", "danbooru", "nhentai"]);
    // The click that ends a drag does not toggle the site
    await fireEvent.click(row("danbooru"));
    expect(onsites).not.toHaveBeenCalled();
  });

  it("a drag released off the menu does not eat the next click", async () => {
    const onsites = vi.fn();
    await mount({ onsites, onreorder: () => {} });
    layout();
    await down(row("danbooru"), 25, "mouse");
    ptr("pointermove", 125, "mouse");
    ptr("pointerup", 900, "mouse");
    await new Promise((r) => setTimeout(r, 5));
    await fireEvent.click(row("rule34"));
    expect(onsites).toHaveBeenCalledWith(["rule34"]);
  });

  it("a tap still ticks and saves no order", async () => {
    const onreorder = vi.fn();
    const onsites = vi.fn();
    await mount({ onsites, onreorder });
    layout();
    const b = row("gelbooru");
    await down(b, 75, "touch");
    ptr("pointerup", 75, "touch");
    await fireEvent.click(b);
    expect(onsites).toHaveBeenCalledWith(["gelbooru"]);
    expect(onreorder).not.toHaveBeenCalled();
  });

  it("a touch drag starts only after a long press", async () => {
    const onreorder = vi.fn();
    await mount({ onreorder });
    layout();
    vi.useFakeTimers();
    try {
      // Moving before the hold is a scroll
      await down(row("danbooru"), 25, "touch");
      ptr("pointermove", 125, "touch");
      vi.advanceTimersByTime(500);
      ptr("pointerup", 125, "touch");
      expect(onreorder).not.toHaveBeenCalled();
      // Hold, then drag
      await down(row("danbooru"), 25, "touch");
      vi.advanceTimersByTime(500);
      ptr("pointermove", 125, "touch");
      ptr("pointerup", 125, "touch");
      expect(onreorder).toHaveBeenCalledWith(["gelbooru", "rule34", "danbooru", "nhentai"]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("reorders from the keyboard with Alt+arrow, skipping hidden sites in the move", async () => {
    const onreorder = vi.fn();
    await mount({ onreorder, hidden: ["gelbooru"] });
    const b = row("danbooru");
    expect(b.getAttribute("aria-keyshortcuts")).toBe("Alt+ArrowUp Alt+ArrowDown");
    await fireEvent.keyDown(b, { key: "ArrowDown", altKey: true });
    // Hidden Gelbooru keeps its place: Danbooru lands where Rule34 sat
    expect(onreorder).toHaveBeenCalledWith(["gelbooru", "rule34", "danbooru", "nhentai"]);
    await waitFor(() => expect(document.activeElement).toBe(b));
  });

  it("Alt+ArrowUp on the first row does nothing; plain Left/Right do nothing", async () => {
    const onreorder = vi.fn();
    await mount({ onreorder });
    const b = row("danbooru");
    await fireEvent.keyDown(b, { key: "ArrowUp", altKey: true });
    await fireEvent.keyDown(b, { key: "ArrowRight", altKey: true });
    expect(onreorder).not.toHaveBeenCalled();
  });

  it("does not drag when no reorder handler is given", async () => {
    const { menu } = await mount();
    layout();
    await down(row("danbooru"), 25, "mouse");
    ptr("pointermove", 125, "mouse");
    expect(rowNames(menu)).toEqual(["Danbooru", "Gelbooru", "Rule34", "nhentai"]);
  });
});
