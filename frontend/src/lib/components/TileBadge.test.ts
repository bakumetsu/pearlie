// @vitest-environment jsdom
import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import Tile from "./Tile.svelte";
import type { WebItem } from "../api/client";

afterEach(() => {
  cleanup();
});

describe("Tile badgeIcon", () => {
  const item = {
    source: "danbooru", post_id: "1", thumb_url: "/t.jpg", preview_url: "/p.jpg",
    width: 800, height: 400, tags: [], target: "stash", saved: false,
  } as unknown as WebItem;

  it("shows the site icon, then the letter after an image error", async () => {
    const { container } = render(Tile, { item, href: "/x", badge: "D", badgeIcon: "danbooru" });
    const img = container.querySelector<HTMLImageElement>(".site-badge img")!;
    expect(img.getAttribute("src")).toBe("/api/site-icons/danbooru");
    await fireEvent.error(img);
    expect(container.querySelector(".site-badge img")).toBeNull();
    expect(container.querySelector(".site-badge")?.textContent).toBe("D");
  });

  it("keeps the letter when no badgeIcon is given", () => {
    const { container } = render(Tile, { item, href: "/x", badge: "D" });
    expect(container.querySelector(".site-badge img")).toBeNull();
    expect(container.querySelector(".site-badge")?.textContent).toBe("D");
  });
});

describe("Tile play badge", () => {
  const web = (kind: "image" | "video") => ({
    source: "danbooru", post_id: "1", thumb_url: "/t.jpg", preview_url: "/p.jpg", media_kind: kind,
    width: 800, height: 400, tags: [], target: "stash", saved: false,
  }) as unknown as WebItem;

  it("shows the badge on a web video only", () => {
    const v = render(Tile, { item: web("video"), href: "/x" });
    expect(v.container.querySelector(".play-badge")).not.toBeNull();
    cleanup();
    const i = render(Tile, { item: web("image"), href: "/x" });
    expect(i.container.querySelector(".play-badge")).toBeNull();
  });

  it("shows the badge on a library video, also when blurred", () => {
    const lib = { kind: "video", id: "v1", title: "V", thumb_url: "/t.jpg", height: 1080, blur: { tag: "x" } };
    const { container } = render(Tile, { item: lib as never, href: "/v" });
    expect(container.querySelector(".play-badge")).not.toBeNull();
    expect(container.querySelector(".warn-overlay")).not.toBeNull();
  });
});
