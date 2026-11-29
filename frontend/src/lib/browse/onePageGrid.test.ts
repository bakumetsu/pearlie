// onePageGrid tests
import { describe, it, expect } from "vitest";
import { onePageGrid } from "./onePageGrid";
import type { LibraryItem } from "../api/client";

const make = () => ["a", "b"].map((id) => ({ kind: "image", id, title: id }) as unknown as LibraryItem);

describe("onePageGrid", () => {
  const items = make();
  it("is one finished page", () => {
    const g = onePageGrid(items);
    expect([g.page, g.pages, g.hasNext, g.status]).toEqual([1, 1, false, "done"]);
  });

  it("removes and restores an item at its index", () => {
    const g = onePageGrid(items);
    const entry = g.removeById("image:a");
    expect(g.items.map((i) => ("id" in i ? i.id : ""))).toEqual(["b"]);
    g.restore(entry!);
    expect(g.items).toHaveLength(2);
    expect(g.removeById("zz")).toBeNull();
    expect(g.total).toBe(2);
  });

  it("works on the caller's list: delete and rating show in the row", () => {
    const row = make();
    const g = onePageGrid(row);
    expect(g.updateById("image:b", { rating: 4 })).toBe(true);
    expect(row[1].rating).toBe(4);
    expect(g.updateById("image:zz", { rating: 1 })).toBe(false);
    g.removeById("image:a");
    expect(row.map((i) => i.id)).toEqual(["b"]);
  });
});
