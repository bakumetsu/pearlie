import { describe, it, expect, vi } from "vitest";
import { createGrid } from "./grid.svelte";

type Item = { id: string };
const mk = (page: number, ids: string[]) => ({ items: ids.map((id) => ({ id })), total: 6, next_page: page < 3 ? page + 1 : null, page, pages: 3, page_size: 2 });

describe("grid pageOf", () => {
  it("tags each key with the page that served it and keeps the first page on a duplicate", async () => {
    const pages: Record<number, string[]> = { 3: ["a", "b"], 4: ["b", "c"] };
    const loader = vi.fn(async (p: number) => ({ ...mk(p, pages[p] ?? []), next_page: p < 4 ? p + 1 : null }));
    const grid = createGrid<Item>((t) => t.id);
    grid.setAccumulate(true);
    await grid.open("k", loader, 3);
    await grid.loadMore();
    expect(loader).toHaveBeenCalledTimes(2);
    expect(grid.pageOf("a")).toBe(3);
    expect(grid.pageOf("b")).toBe(3);
    expect(grid.pageOf("c")).toBe(4);
    expect(grid.pageOf("zzz")).toBeNull();
  });

  it("clears the map on open", async () => {
    const grid = createGrid<Item>((t) => t.id);
    await grid.open("k1", async (p) => mk(p, ["a"]), 1);
    await grid.open("k2", async (p) => mk(p, ["x"]), 2);
    expect(grid.pageOf("a")).toBeNull();
    expect(grid.pageOf("x")).toBe(2);
  });
});
