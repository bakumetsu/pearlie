// @vitest-environment jsdom
import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import type { MockInstance } from "vitest";
import { render, cleanup, fireEvent, waitFor, screen } from "@testing-library/svelte";
import StumpSeries from "./StumpSeries.svelte";
import { API_CONTEXT_KEY, ApiError } from "../api/client";
import type { Api, LibraryItem, LibraryItemDetail } from "../api/client";
import { toasts } from "../stores/toasts.svelte";

vi.mock("../ctx", () => ({ getRouter: () => ({ navigate: vi.fn() }) }));

const store = new Map<string, string>();
vi.stubGlobal("localStorage", {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
});

type Pushed = { kind: string; message: string; onAction?: () => void };
let spy: MockInstance<typeof toasts.push>;
const pushed = (): Pushed[] => spy.mock.calls.map((c) => c[0] as Pushed);

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  spy = vi.spyOn(toasts, "push");
});
afterEach(() => {
  cleanup();
  store.clear();
  vi.useRealTimers();
  spy.mockRestore();
});

const book = (id: string) =>
  ({ kind: "book", id, title: "Book " + id, thumb_url: "/t/" + id, page_count: 10 }) as LibraryItem;

function detailOf(over: Partial<LibraryItemDetail> = {}): LibraryItemDetail {
  return {
    kind: "series", id: "s1", title: "Series", thumb_url: "/cover", added_at: "2026-01-01T00:00:00Z",
    book_count: 3, read_count: 0, books: [book("b1"), book("b2"), book("b3")], inherited_tags: [],
    can_edit: true, pending_moves: 0, ...over,
  } as unknown as LibraryItemDetail;
}

function setup(over: Partial<LibraryItemDetail> = {}, apiOver: Record<string, unknown> = {}, grid?: unknown) {
  const api = {
    recommend: vi.fn(async () => ({ items: [] })),
    recommendRandom: vi.fn(async () => ({ items: [] })),
    moveTargets: vi.fn(async () => ({
      oneshots: { available: true, name: "Oneshots" },
      series: [{ id: "s9", title: "Dragon Tales", thumb_url: null, book_count: 4, matched: true }],
      suggested: true,
      pending_moves: 0,
    })),
    removeBooks: vi.fn(async (_id: string, body: { book_ids: string[] }) => ({
      group: "g1", moved: body.book_ids.map((b) => ({ book_id: b, new_series_id: "s9", title: b })), failed: [], series_emptied: false,
    })),
    undoMove: vi.fn(async () => ({ restored: [{ book_id: "b1", series_id: "s1" }], failed: [] })),
    trashItems: vi.fn(async (items: { id: string }[]) => ({ group: "t1", results: items, failed: [] })),
    restoreGroup: vi.fn(async () => ({ failed: [] })),
    getItem: vi.fn(async () => detailOf()),
    ...apiOver,
  };
  const fns = {
    onback: vi.fn(), onopen: vi.fn(), onfavorite: vi.fn(), ondelete: vi.fn(),
    onrate: vi.fn(), onaddtag: vi.fn(), onremovetag: vi.fn(),
  };
  const context = new Map<unknown, unknown>([[API_CONTEXT_KEY, api as unknown as Api]]);
  const r = render(StumpSeries, { props: { detail: detailOf(over), tags: [], ...fns, grid: grid as never }, context });
  return { ...r, api, ...fns };
}

async function enterEdit() {
  await fireEvent.click(screen.getByLabelText("More actions"));
  await fireEvent.click(screen.getByText("Edit"));
}

describe("StumpSeries edit mode", () => {
  it("shows Edit only when can_edit is true", async () => {
    setup({ can_edit: false });
    await fireEvent.click(screen.getByLabelText("More actions"));
    expect(screen.queryByText("Edit")).toBeNull();
  });

  it("a tile click toggles the pick and does not open the book", async () => {
    const { onopen } = setup();
    await enterEdit();
    const tile = screen.getByLabelText("Book b1");
    await fireEvent.click(tile);
    expect(tile.getAttribute("aria-pressed")).toBe("true");
    expect(onopen).not.toHaveBeenCalled();
    expect(screen.getByRole("status").textContent).toContain("1");
    await fireEvent.click(tile);
    expect(tile.getAttribute("aria-pressed")).toBe("false");
  });

  it("Remove is disabled at 0 picked and Escape leaves edit mode", async () => {
    setup();
    await enterEdit();
    expect((screen.getByLabelText("Remove from series") as HTMLButtonElement).disabled).toBe(true);
    await fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByLabelText("Leave edit mode")).toBeNull();
  });

  it("moves to Oneshots: tiles and count change in the same tick, Undo calls undoMove", async () => {
    const { api } = setup();
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b1"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await waitFor(() => expect(api.moveTargets).toHaveBeenCalled());
    await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
    await fireEvent.click(screen.getByText("Oneshots"));
    await waitFor(() => expect(api.removeBooks).toHaveBeenCalledWith("s1", { book_ids: ["b1"], to: { kind: "oneshot" } }));
    await waitFor(() => expect(screen.queryByLabelText("Book b1")).toBeNull());
    const t = pushed()[0];
    expect(t.message).toBe("Moved 1 book to Oneshots");
    t.onAction?.();
    await waitFor(() => expect(api.undoMove).toHaveBeenCalledWith("g1"));
    await waitFor(() => expect(screen.getByLabelText("Book b1")).toBeTruthy());
  });

  it("moves to a series picked from the suggestions", async () => {
    const { api } = setup();
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b2"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await waitFor(() => expect(api.moveTargets).toHaveBeenCalled());
    await fireEvent.click(screen.getByText("Another series..."));
    await waitFor(() => expect(screen.getByText("Suggested")).toBeTruthy());
    await fireEvent.click(screen.getByText("Dragon Tales"));
    await waitFor(() => expect(api.removeBooks).toHaveBeenCalledWith("s1", { book_ids: ["b2"], to: { kind: "series", series_id: "s9" } }));
    await waitFor(() => expect(pushed()[0].message).toBe("Moved 1 book to Dragon Tales"));
  });

  it("Trash uses trashItems and Undo uses restoreGroup", async () => {
    const { api } = setup();
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b3"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await fireEvent.click(screen.getByText("Trash"));
    await waitFor(() => expect(api.trashItems).toHaveBeenCalledWith([{ kind: "book", id: "b3" }]));
    await waitFor(() => expect(pushed()[0].message).toBe("Moved 1 book to Trash"));
    pushed()[0].onAction?.();
    await waitFor(() => expect(api.restoreGroup).toHaveBeenCalledWith("t1"));
    expect(api.undoMove).not.toHaveBeenCalled();
  });

  it("rolls the tiles back and stays in edit mode when the call fails", async () => {
    const removeBooks = vi.fn(async () => { throw new ApiError(409, "move_busy", "busy"); });
    setup({}, { removeBooks });
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b1"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
    await fireEvent.click(screen.getByText("Oneshots"));
    await waitFor(() => expect(removeBooks).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByLabelText("Book b1")).toBeTruthy());
    expect(pushed()[0].kind).toBe("error");
    expect(screen.getByLabelText("Leave edit mode")).toBeTruthy();
  });

  it("an all-failed batch rolls back with an error toast", async () => {
    const removeBooks = vi.fn(async () => ({ group: "g", moved: [], failed: [{ book_id: "b1", code: "exists" }], series_emptied: false }));
    setup({}, { removeBooks });
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b1"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
    await fireEvent.click(screen.getByText("Oneshots"));
    await waitFor(() => expect(pushed()[0]?.kind).toBe("error"));
    expect(screen.getByLabelText("Book b1")).toBeTruthy();
  });

  it("calls onback when the series was emptied", async () => {
    const removeBooks = vi.fn(async (_id: string, body: { book_ids: string[] }) => ({
      group: "g", moved: body.book_ids.map((b) => ({ book_id: b, new_series_id: "x", title: b })), failed: [], series_emptied: true,
    }));
    const { onback } = setup({}, { removeBooks });
    await enterEdit();
    for (const id of ["b1", "b2", "b3"]) await fireEvent.click(screen.getByLabelText("Book " + id));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    expect(screen.getByRole("note").textContent).toContain("disappears");
    await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
    await fireEvent.click(screen.getByText("Oneshots"));
    await waitFor(() => expect(onback).toHaveBeenCalled());
  });

  it("polls the series every 2 s while pending_moves is above 0, then stops at 0", async () => {
    const getItem = vi.fn()
      .mockResolvedValueOnce(detailOf({ pending_moves: 1 }))
      .mockResolvedValue(detailOf({ pending_moves: 0 }));
    setup({ pending_moves: 1 }, { getItem });
    await vi.advanceTimersByTimeAsync(2100);
    expect(getItem).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(2100);
    expect(getItem).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(10000);
    expect(getItem).toHaveBeenCalledTimes(2);
  });

  it("opening a restored tile before the refetch shows the restoring notice", async () => {
    const getItem = vi.fn(async () => detailOf({ pending_moves: 1 }));
    const { onopen } = setup({}, { getItem });
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b1"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
    await fireEvent.click(screen.getByText("Oneshots"));
    await waitFor(() => expect(pushed()[0]?.kind).toBe("undo"));
    pushed()[0].onAction?.();
    await waitFor(() => expect(screen.getByLabelText("Book b1")).toBeTruthy());
    await fireEvent.click(screen.getByLabelText("Book b1"));
    expect(onopen).not.toHaveBeenCalled();
    expect(pushed().some((t) => t.message.startsWith("Restoring"))).toBe(true);
  });

  function cards() {
    const items = [
      { kind: "series", id: "s1", book_count: 3 },
      { kind: "series", id: "s9", book_count: 4 },
    ];
    const grid = {
      items,
      updateById: vi.fn((id: string, patch: { book_count: number }) => {
        const c = items.find((i) => i.id === id);
        if (c) c.book_count = patch.book_count;
        return !!c;
      }),
    };
    return { grid, count: (id: string) => items.find((i) => i.id === id)?.book_count };
  }
  async function moveFirst(label: string, pick: () => Promise<void>) {
    await enterEdit();
    await fireEvent.click(screen.getByLabelText("Book b1"));
    await fireEvent.click(screen.getByLabelText("Remove from series"));
    await pick();
    await waitFor(() => expect(pushed().length).toBeGreaterThan(0));
    expect(pushed()[0].message).toContain(label);
  }

  it("series move patches the source and destination cards, Undo puts them back", async () => {
    const { grid, count } = cards();
    const { api } = setup({}, {}, grid);
    await moveFirst("Dragon Tales", async () => {
      await waitFor(() => expect(api.moveTargets).toHaveBeenCalled());
      await fireEvent.click(screen.getByText("Another series..."));
      await fireEvent.click(await screen.findByText("Dragon Tales"));
    });
    expect([count("s1"), count("s9")]).toEqual([2, 5]);
    pushed()[0].onAction?.();
    await waitFor(() => expect(api.undoMove).toHaveBeenCalled());
    await waitFor(() => expect([count("s1"), count("s9")]).toEqual([3, 4]));
  });

  it("oneshot move lowers the source card and skips a missing destination card", async () => {
    const { grid, count } = cards();
    const { api } = setup({}, {}, grid);
    await moveFirst("Oneshots", async () => {
      await waitFor(() => expect((screen.getByText("Oneshots").closest("button") as HTMLButtonElement).disabled).toBe(false));
      await fireEvent.click(screen.getByText("Oneshots"));
    });
    expect([count("s1"), count("s9")]).toEqual([2, 4]);
    pushed()[0].onAction?.();
    await waitFor(() => expect(api.undoMove).toHaveBeenCalled());
    await waitFor(() => expect(count("s1")).toBe(3));
  });

  it("a destination card missing from the grid is skipped quietly", async () => {
    const grid = { items: [] as { id: string; book_count: number }[], updateById: vi.fn(() => false) };
    const { api } = setup({}, {}, grid);
    await moveFirst("Dragon Tales", async () => {
      await waitFor(() => expect(api.moveTargets).toHaveBeenCalled());
      await fireEvent.click(screen.getByText("Another series..."));
      await fireEvent.click(await screen.findByText("Dragon Tales"));
    });
    expect(grid.updateById).not.toHaveBeenCalled();
    expect(pushed().some((t) => t.kind === "error")).toBe(false);
  });

  it("polls while book_count is ahead of the listed books, stops 30 s after open", async () => {
    const getItem = vi.fn(async () => detailOf({ pending_moves: 0, book_count: 4 }));
    setup({ pending_moves: 0, book_count: 4 }, { getItem });
    await vi.advanceTimersByTimeAsync(2100);
    expect(getItem).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(40000);
    const n = getItem.mock.calls.length;
    expect(n).toBeGreaterThan(5);
    expect(n).toBeLessThanOrEqual(16);
    await vi.advanceTimersByTimeAsync(10000);
    expect(getItem.mock.calls.length).toBe(n);
  });
});
