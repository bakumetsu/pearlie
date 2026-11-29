// onePageGrid tests
import { describe, it, expect } from "vitest";
import { onePageGrid } from "./onePageGrid";
import type { LibraryItem } from "../api/client";

const items = ["a", "b"].map((id) => ({ kind: "image", id, title: id }) as unknown as LibraryItem);

describe("onePageGrid", () => {
  it("is one finished page", () => {
    const g = onePageGrid(items);
    expect([g.page, g.pages, g.hasNext, g.status]).toEqual([1, 1, false, "done"]);
  });

  it("removes and restores an item at its index", () => {
    const g = onePageGrid(items);
    const entry = g.removeById("a");
    expect(g.items.map((i) => ("id" in i ? i.id : ""))).toEqual(["b"]);
    g.restore(entry!);
    expect(g.items).toHaveLength(2);
    expect(g.removeById("zz")).toBeNull();
    expect(g.total).toBe(2);
  });
});
