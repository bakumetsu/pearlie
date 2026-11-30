// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import Tile from "./Tile.svelte";
import type { LibraryItem } from "../api/client";
import src from "./SectionRow.svelte?raw";
import tileSrc from "./Tile.svelte?raw";

afterEach(() => {
  cleanup();
});

describe("Tile", () => {
  it.each(["image", "video", "series", "book"] as const)(
    "renders .media with aspect-ratio 2 / 3 for kind=%s",
    (kind) => {
      const item: LibraryItem = {
        kind,
        id: "1",
        title: "Test",
        thumb_url: "/t.jpg",
        added_at: "2025-01-01T00:00:00Z",
        favorite: false,
      };

      const { container } = render(Tile, { item, href: "/x" });
      const media = container.querySelector<HTMLElement>(".media")!;
      expect(media.style.aspectRatio).toBe("2 / 3");
    },
  );
});

describe("Tile landscape", () => {
  const video: LibraryItem = {
    kind: "video", id: "v", title: "V", thumb_url: "/t.jpg",
    added_at: "2025-01-01T00:00:00Z", favorite: false,
  };

  it("landscape video gets one fixed 16 / 9 box", () => {
    const { container } = render(Tile, { item: video, href: "/x", landscape: true });
    expect(container.querySelector<HTMLElement>(".media")!.style.aspectRatio).toBe("16 / 9");
  });

  it("landscape does not change non-video kinds", () => {
    const { container } = render(Tile, { item: { ...video, kind: "image" }, href: "/x", landscape: true });
    expect(container.querySelector<HTMLElement>(".media")!.style.aspectRatio).toBe("2 / 3");
  });
});

describe("SectionRow scrollbar", () => {
  it("hides the horizontal scrollbar while keeping arrow buttons", () => {
    expect(src).toContain("[scrollbar-width:none]");
    expect(src).toContain("[&::-webkit-scrollbar]:hidden");
    expect(src).toContain('aria-label="Scroll right"');
  });
});

describe("Tile onopenitem", () => {
  const item: LibraryItem = {
    kind: "image",
    id: "1",
    title: "T",
    thumb_url: "/t.jpg",
    added_at: "2025-01-01T00:00:00Z",
    favorite: false,
  };

  it("plain click on image tile calls onopenitem with item, not onnavigate, and prevents default", () => {
    const onopenitem = vi.fn();
    const onnavigate = vi.fn();
    const { container } = render(Tile, { item, href: "/x", onopenitem, onnavigate });
    const anchor = container.querySelector("a.tile")!;
    const evt = new MouseEvent("click", { bubbles: true, cancelable: true });
    anchor.dispatchEvent(evt);
    expect(onopenitem).toHaveBeenCalledWith(item);
    expect(onnavigate).not.toHaveBeenCalled();
    expect(evt.defaultPrevented).toBe(true);
  });

  it("ctrl-click calls onnavigate and not onopenitem", () => {
    const onopenitem = vi.fn();
    const onnavigate = vi.fn();
    const { container } = render(Tile, { item, href: "/x", onopenitem, onnavigate });
    const anchor = container.querySelector("a.tile")!;
    fireEvent.click(anchor, { ctrlKey: true });
    expect(onnavigate).toHaveBeenCalled();
    expect(onopenitem).not.toHaveBeenCalled();
  });

  it("video tile plain click calls onnavigate, not onopenitem", () => {
    const videoItem: LibraryItem = {
      kind: "video",
      id: "1",
      title: "T",
      thumb_url: "/t.jpg",
      added_at: "2025-01-01T00:00:00Z",
      favorite: false,
    };
    const onopenitem = vi.fn();
    const onnavigate = vi.fn();
    const { container } = render(Tile, { item: videoItem, href: "/x", onopenitem, onnavigate });
    const anchor = container.querySelector("a.tile")!;
    fireEvent.click(anchor);
    expect(onnavigate).toHaveBeenCalled();
    expect(onopenitem).not.toHaveBeenCalled();
  });

  it("without onopenitem, click calls onnavigate", () => {
    const onnavigate = vi.fn();
    const { container } = render(Tile, { item, href: "/x", onnavigate });
    const anchor = container.querySelector("a.tile")!;
    fireEvent.click(anchor);
    expect(onnavigate).toHaveBeenCalled();
  });

  it('anchor has data-key "image:1"', () => {
    const { container } = render(Tile, { item, href: "/x" });
    const anchor = container.querySelector("a.tile")!;
    expect(anchor.getAttribute("data-key")).toBe("image:1");
  });
});

describe("Tile web caption", () => {
  const webItem = { source: "danbooru", post_id: "7", thumb_url: "/t.jpg", preview_url: "/p.jpg", title: "Hello", tags: [], width: 1, height: 1, target: "stash" } as never;
  it("grid has no caption, id in aria-label", () => {
    const { container } = render(Tile, { item: webItem });
    expect(container.querySelector(".title")).toBeNull();
    expect(container.querySelector("button.open")!.getAttribute("aria-label")).toBe("danbooru #7");
  });
  it("list keeps its title", () => {
    const { container } = render(Tile, { item: webItem, variant: "list" });
    expect(container.querySelector(".title")!.textContent).toBe("Hello");
  });
  it("shows Save for a saveable item and hides it when saveable is false", () => {
    const on = render(Tile, { item: webItem });
    expect(on.container.querySelector("button.save-btn")).not.toBeNull();
    cleanup();
    const off = render(Tile, { item: { ...(webItem as object), source: "nhentai", target: "stump", saveable: false } as never });
    expect(off.container.querySelector("button.save-btn")).toBeNull();
  });
  it("save button is revealed on hover, on its own keyboard focus and on touch", () => {
    expect(tileSrc).toContain("@media (hover: none)");
    expect(tileSrc).toContain(".tile:hover .save-btn");
    expect(tileSrc).toContain(".save-btn:focus-visible");
  });
  it("tile focus alone does not reveal Save (focus returns to the tile after the detail view closes)", () => {
    expect(tileSrc).not.toContain(".tile:focus-within .save-btn");
  });
  it("select circle: a mouse click leaves no circle behind; keyboard focus and touch still show it", () => {
    expect(tileSrc).not.toContain(".tile.lib:focus-within .pick .chk");
    expect(tileSrc).toContain(".tile.lib:has(:focus-visible) .pick .chk");
    expect(tileSrc).toContain(".pick:focus-visible .chk");
    expect(tileSrc).toMatch(/@media \(hover: none\) \{\s*\.pick \.chk \{ opacity: 0\.55; \}/);
  });
  it("save button fades and slides in and out (0.18s ease-out) and skips motion when reduced", () => {
    expect(tileSrc).toContain("opacity 0.18s ease-out");
    expect(tileSrc).toContain("transform 0.18s ease-out");
    expect(tileSrc).toMatch(/prefers-reduced-motion: reduce\)[^]*\.save-btn \{\s*transition: none;/);
  });
});
describe("Tile warn-list", () => {
  it("a warn-list post renders blurred (hiding happens at list level)", () => {
    const warn = {
      source: "danbooru", post_id: "1", thumb_url: "/t.jpg", preview_url: "/p.jpg",
      title: null, tags: [], width: 1, height: 1, target: "stash", blur: { tag: "gore" },
    } as never;
    const { container } = render(Tile, { item: warn });
    expect(container.querySelector("img.blur-img")).not.toBeNull();
  });
});
