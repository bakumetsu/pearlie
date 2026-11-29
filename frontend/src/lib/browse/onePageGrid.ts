import type { LibraryItem, WebItem } from "../api/client";
import { keyOf } from "../stores/shared.svelte";

type Item = LibraryItem | WebItem;

// A one-page list for callers without a pager (Search rows, Library rows): the layer steps inside `items` only.
// It works on `items` itself, no copy.
export function onePageGrid(items: Item[]) {
  const list = items; // live: a delete or rating in the layer shows in the caller's row
  return {
    items: list,
    page: 1,
    pages: 1,
    hasNext: false,
    status: "done",
    get total(): number | null { return list.length; },
    stats: null,
    async goTo() {},
    markCrossed() {},
    // ids here are item keys ("image:<id>"), as the grid store takes them
    removeById(id: string) {
      const index = list.findIndex((i) => keyOf(i) === id);
      if (index < 0) return null;
      const [item] = list.splice(index, 1);
      return { item, index };
    },
    updateById(id: string, patch: Partial<LibraryItem>) {
      const item = list.find((i) => keyOf(i) === id);
      if (!item) return false;
      Object.assign(item, patch);
      return true;
    },
    restore(entry: { item: Item; index: number }) {
      list.splice(entry.index, 0, entry.item);
    },
  };
}
