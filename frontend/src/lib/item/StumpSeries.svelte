<script lang="ts">
  import { untrack } from "svelte";
  import { errorText, getApi } from "../api/client";
  import type { LibraryItem, LibraryItemDetail, WebItem } from "../api/client";
  import { createSelection } from "../library/selection.svelte";
  import { toasts } from "../stores/toasts.svelte";
  import SeriesEditBar from "./SeriesEditBar.svelte";
  import MoveDestination from "./MoveDestination.svelte";
  import type { Dest } from "./MoveDestination.svelte";
  import BookPage from "../book/BookPage.svelte";
  import Icon from "../components/Icon.svelte";
  import StumpBookSide from "./StumpBookSide.svelte";
  import SeriesGrid from "./SeriesGrid.svelte";
  import RatingStars from "./RatingStars.svelte";
  import { pickContinue } from "./seriesProgress";

  // The series list grid: its cards show book_count, so a move or Undo patches them in place.
  type CardGrid = {
    items: readonly (LibraryItem | WebItem)[];
    updateById(id: string, patch: Partial<LibraryItem>): boolean;
  };

  let {
    detail: detailProp,
    tags,
    backdropStrength = 1,
    onback,
    onopen,
    onfavorite,
    ondelete,
    onrate,
    onaddtag,
    onremovetag,
    onrejecttag,
    grid,
  }: {
    detail: LibraryItemDetail;
    tags: string[];
    backdropStrength?: number;
    onback: () => void;
    onopen: (book: LibraryItem) => void;
    onfavorite: () => void;
    ondelete: () => void;
    onrate: (n: number) => void;
    onaddtag: (text: string) => void;
    onremovetag: (tag: string) => void;
    onrejecttag?: (tag: string) => void;
    grid?: CardGrid;
  } = $props();

  const api = getApi();
  // Local copy of the detail: moves change tiles and counts at once, then the server value replaces them.
  let live = $state.raw<LibraryItemDetail>(untrack(() => detailProp));
  $effect(() => {
    live = detailProp;
  });
  const detail = $derived(live);
  const books = $derived(detail.books ?? []);
  // The book being read: the last book in list order with progress. If it is finished, the first unfinished book after it; else the first unfinished book.
  const next = $derived.by(() => {
    let last = -1;
    books.forEach((b, i) => {
      if ((b.read_page ?? 0) > 0) last = i;
    });
    if (last < 0) return pickContinue(books);
    return pickContinue(books.slice(last)) ?? pickContinue(books);
  });
  // Continue only when something was read (a finished or a partly read book) and an unfinished book is left; otherwise Read opens book 1.
  const resume = $derived(next !== null && books.some((b) => (b.read_page ?? 0) > 0));
  const target = $derived(resume ? next : (books[0] ?? null));

  let banOpen = $state(false);
  function reject(tag: string) {
    banOpen = false;
    onrejecttag?.(tag);
  }

  const UNDO_MS = 8000;
  const POLL_MS = 2000;
  const POLL_MAX_MS = 30000;
  const sel = createSelection();
  let editing = $state(false);
  let destOpen = $state(false);
  let busy = $state(false);
  let restoring = $state<Set<string>>(new Set());
  const canEdit = $derived(detail.can_edit === true && books.length > 0);
  const phone = $state({ on: typeof window !== "undefined" && !!window.matchMedia?.("(max-width: 599px)").matches });
  $effect(() => {
    const mq = window.matchMedia?.("(max-width: 599px)");
    if (!mq) return;
    const f = () => (phone.on = mq.matches);
    mq.addEventListener("change", f);
    return () => mq.removeEventListener("change", f);
  });
  $effect(() => () => sel.clear());

  function leaveEdit(): void {
    editing = false;
    destOpen = false;
    sel.clear();
    document.querySelector<HTMLElement>('button[aria-label="More actions"]')?.focus();
  }
  function back(): void {
    sel.clear();
    onback();
  }
  function open(book: LibraryItem): void {
    if (restoring.has(book.id)) toasts.push({ kind: "info", message: "Restoring... try again in a moment" });
    else onopen(book);
  }

  // Counts follow the click in the same tick; a failed call puts the old detail back.
  function without(before: LibraryItemDetail, ids: Set<string>): LibraryItemDetail {
    const rest = (before.books ?? []).filter((b) => !ids.has(b.id));
    const count = Math.max(0, (before.book_count ?? before.books?.length ?? 0) - ids.size);
    return { ...before, books: rest, book_count: count, pending_moves: Math.max(before.pending_moves ?? 0, 1) };
  }
  // A card the grid does not hold (another list page) is skipped quietly.
  function bumpCard(id: string, by: number): void {
    const card = grid?.items.find((i): i is LibraryItem => "kind" in i && i.id === id);
    if (!card || card.book_count == null) return;
    grid?.updateById(id, { book_count: Math.max(0, card.book_count + by) });
  }
  function bringBack(before: LibraryItemDetail, ids: Set<string>): void {
    const cur = live;
    const have = new Set((cur.books ?? []).map((b) => b.id));
    const rest = (before.books ?? []).filter((b) => have.has(b.id) || ids.has(b.id));
    const count = (cur.book_count ?? cur.books?.length ?? 0) + (rest.length - (cur.books?.length ?? 0));
    live = { ...cur, books: rest, book_count: count, pending_moves: Math.max(cur.pending_moves ?? 0, 1) };
    restoring = new Set([...restoring, ...ids]);
  }
  // Card counts follow a move (sign -1) or its Undo (sign +1); series_id is the destination, null for Oneshots or Trash.
  function bumpCards(n: number, sign: 1 | -1, destId: string | null): void {
    bumpCard(live.id, sign * n);
    if (destId) bumpCard(destId, -sign * n);
  }

  async function commit(dest: Dest): Promise<void> {
    if (busy) return;
    const ids = books.filter((b) => sel.has(b)).map((b) => b.id);
    if (ids.length === 0) return;
    const before = live;
    busy = true;
    live = without(before, new Set(ids));
    try {
      if (dest.kind === "trash") {
        const res = await api.trashItems(ids.map((id) => ({ kind: "book" as const, id })));
        const bad = new Set(res.failed.map((f) => f.id));
        const movedIds = new Set(ids.filter((id) => !bad.has(id)));
        if (movedIds.size === 0) {
          live = before;
          toasts.push({ kind: "error", message: "Could not move to Trash. Try again." });
          return;
        }
        live = without(before, movedIds);
        bumpCards(movedIds.size, -1, null);
        leaveEdit();
        const noun = movedIds.size === 1 ? "1 book" : `${movedIds.size} books`;
        toasts.push({
          kind: "undo",
          message: bad.size > 0 ? `Moved ${noun} to Trash, ${bad.size} failed` : `Moved ${noun} to Trash`,
          actionLabel: "Undo",
          durationMs: UNDO_MS,
          onAction: () => {
            api.restoreGroup(res.group).then(
              (r) => {
                bringBack(before, movedIds);
                bumpCards(movedIds.size, 1, null);
                if (r.failed.length > 0) toasts.push({ kind: "error", message: `${r.failed.length} could not be restored` });
              },
              (e) => toasts.push({ kind: "error", message: errorText(e) }),
            );
          },
        });
        return;
      }
      const to = dest.kind === "oneshot" ? { kind: "oneshot" as const } : { kind: "series" as const, series_id: dest.series_id };
      const res = await api.removeBooks(detail.id, { book_ids: ids, to });
      const movedIds = new Set(res.moved.map((m) => m.book_id));
      if (movedIds.size === 0) {
        live = before;
        toasts.push({ kind: "error", message: "Could not move the books. Try again." });
        return;
      }
      live = without(before, movedIds);
      const destId = dest.kind === "series" ? dest.series_id : null;
      bumpCards(movedIds.size, -1, destId);
      const emptied = res.series_emptied;
      leaveEdit();
      const noun = movedIds.size === 1 ? "1 book" : `${movedIds.size} books`;
      const where = dest.kind === "oneshot" ? "Oneshots" : dest.title;
      const bad = res.failed.length;
      toasts.push({
        kind: "undo",
        message: bad > 0 ? `Moved ${noun} to ${where}, ${bad} failed` : `Moved ${noun} to ${where}`,
        actionLabel: "Undo",
        durationMs: UNDO_MS,
        onAction: () => {
          api.undoMove(res.group).then(
            (r) => {
              const restored = new Set(r.restored.map((x) => x.book_id));
              bringBack(before, restored);
              bumpCards(restored.size, 1, destId);
              if (r.failed.length > 0) toasts.push({ kind: "error", message: `${r.failed.length} could not be restored` });
            },
            (e) => toasts.push({ kind: "error", message: errorText(e) }),
          );
        },
      });
      if (emptied) onback();
    } catch (e) {
      live = before;
      toasts.push({ kind: "error", message: errorText(e) });
    } finally {
      busy = false;
    }
  }

  // Until the rescan has seen the moved books (pending_moves 0) the server detail is refetched every 2 s, for at most 30 s.
  let pollSince = 0;
  async function refresh(): Promise<void> {
    const id = live.id;
    try {
      const d = await api.getItem("series", id);
      if (d.id !== id || live.id !== id) return;
      live = d;
      if ((d.pending_moves ?? 0) === 0) restoring = new Set();
    } catch {
      live = { ...live };
    }
  }
  // A destination whose count is ahead of its listed books is waiting for the rescan too.
  const isWaiting = (d: LibraryItemDetail) => (d.pending_moves ?? 0) > 0 || (d.book_count ?? 0) > (d.books?.length ?? 0);
  $effect(() => {
    if (!isWaiting(live)) {
      pollSince = 0;
      return;
    }
    if (pollSince === 0) pollSince = Date.now();
    if (Date.now() - pollSince > POLL_MAX_MS) return;
    const t = setTimeout(() => void refresh(), POLL_MS);
    return () => clearTimeout(t);
  });

  const VIEW_KEY = "pearlie.series.view";
  function loadView(): "grid" | "list" {
    try {
      return localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid";
    } catch {
      return "grid";
    }
  }
  let view = $state<"grid" | "list">(loadView());
  function toggleView(): void {
    view = view === "grid" ? "list" : "grid";
    try {
      localStorage.setItem(VIEW_KEY, view);
    } catch {
      // Not saved: the choice still holds for this visit.
    }
  }
</script>

<BookPage
  cover={detail.thumb_url}
  backdrop={detail.thumb_url}
  {backdropStrength}
  title={detail.title}
  by={detail.author || detail.studio || ""}
  onback={back}
>
  {#snippet meta()}
    <RatingStars value={detail.rating ?? null} {onrate} size={24} />
  {/snippet}
  {#snippet tools()}
    {#if editing && !phone.on}
      <SeriesEditBar count={sel.count} {busy} onleave={leaveEdit} onremove={() => (destOpen = true)} />
    {/if}
    <button class="ib" type="button" aria-label={view === "grid" ? "Switch to list view" : "Switch to grid view"} title={view === "grid" ? "List view" : "Grid view"} onclick={toggleView}>
      <Icon name={view === "grid" ? "list" : "grid"} size={20} />
    </button>
  {/snippet}
  {#snippet read()}
    {#if target}
      <button class="btn primary" type="button" onclick={() => onopen(target)}>
        <Icon name="book" size={20} />{resume ? "Continue" : "Read"}
      </button>
    {/if}
  {/snippet}
  {#snippet actions()}
    <button class="mi" role="menuitem" type="button" onclick={onfavorite}>
      <Icon name={detail.favorite ? "heart-filled" : "heart"} size={20} />{detail.favorite ? "Unfavorite" : "Favorite"}
    </button>
    {#if canEdit}
      <button class="mi" role="menuitem" type="button" onclick={() => (editing = true)}>
        <Icon name="pencil" size={20} />Edit
      </button>
    {/if}
    {#if onrejecttag}
      <button class="mi" role="menuitem" type="button" aria-expanded={banOpen} onclick={() => (banOpen = !banOpen)}><Icon name="ban" size={20} />Reject a tag</button>
    {/if}
    <button class="mi" role="menuitem" type="button" onclick={ondelete}>
      <Icon name="trash" size={20} />Delete
    </button>
  {/snippet}
  {#snippet side()}
    <StumpBookSide {detail} {tags} {onaddtag} {onremovetag} />
  {/snippet}

  {#if banOpen}
    <div class="ban" role="group" aria-label="Reject a tag">
      {#each tags as t (t)}
        <button type="button" class="chip" onclick={() => reject(t)}>{t}</button>
      {/each}
    </div>
  {/if}
  {#if detail.notice}<p class="notice" role="status">{detail.notice.message}</p>{/if}
  {#if editing && phone.on}
    <div class="ph"><SeriesEditBar count={sel.count} {busy} onleave={leaveEdit} onremove={() => (destOpen = true)} /></div>
  {/if}
  <SeriesGrid
    {books}
    {view}
    continueId={resume && next ? next.id : null}
    selectMode={editing}
    picked={(b) => sel.has(b)}
    ontoggle={(b) => sel.toggle(b)}
    onopen={open}
  />
  {#if editing}
    <MoveDestination
      bind:open={destOpen}
      seriesId={detail.id}
      seriesTitle={detail.title}
      bookIds={books.filter((b) => sel.has(b)).map((b) => b.id)}
      all={sel.count > 0 && sel.count === books.length}
      onpick={(d) => void commit(d)}
    />
  {/if}
</BookPage>

<style>
  .ph { display: flex; justify-content: flex-end; margin-top: 8px; }
  .ban { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 12px; }
  .chip { min-height: 44px; padding: 0 12px; border: 1px solid var(--legacy-line-strong); border-radius: 999px; background: transparent; color: var(--legacy-text); font: inherit; cursor: pointer; }
  .notice { margin: 12px 0 0; font-size: 14px; color: var(--muted); }
  /* Flag on (D-52): reject chip in the D-07 chip look, under .d52 from BookPage. */
  :global(.d52) .chip { border-color: var(--border-strong); background: var(--card); color: var(--foreground); font-size: 13px; }
  :global(.d52) .notice { color: var(--muted-foreground); }
  :global(.d52) .chip:hover { background: var(--muted); }
</style>
