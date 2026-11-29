import type { LibraryItem, WebItem } from "../api/client";

type Item = LibraryItem | WebItem;

// A one-page list for callers without a pager (Search rows, Library rows): the layer steps inside `items` only.
export function onePageGrid(items: Item[]) {
  const list = [...items];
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
    removeById(id: string) {
      const index = list.findIndex((i) => "id" in i && String(i.id) === id);
      if (index < 0) return null;
      const [item] = list.splice(index, 1);
      return { item, index };
    },
    restore(entry: { item: Item; index: number }) {
      list.splice(entry.index, 0, entry.item);
    },
  };
}
