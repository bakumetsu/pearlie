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
