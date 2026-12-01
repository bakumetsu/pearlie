<script lang="ts">
  import type { LibraryItem, LibraryItemDetail } from "../api/client";
  import BookPage from "../book/BookPage.svelte";
  import Icon from "../components/Icon.svelte";
  import StumpBookSide from "./StumpBookSide.svelte";
  import SeriesGrid from "./SeriesGrid.svelte";
  import RatingStars from "./RatingStars.svelte";
  import { pickContinue } from "./seriesProgress";

  let {
    detail,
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
  } = $props();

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
  {onback}
>
  {#snippet meta()}
    <RatingStars value={detail.rating ?? null} {onrate} size={24} />
  {/snippet}
  {#snippet tools()}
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
  <SeriesGrid {books} {view} continueId={resume && next ? next.id : null} {onopen} />
</BookPage>

<style>
  .ban { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 12px; }
  .chip { min-height: 44px; padding: 0 12px; border: 1px solid var(--legacy-line-strong); border-radius: 999px; background: transparent; color: var(--legacy-text); font: inherit; cursor: pointer; }
  .notice { margin: 12px 0 0; font-size: 14px; color: var(--muted); }
  /* Flag on (D-52): reject chip in the D-07 chip look, under .d52 from BookPage. */
  :global(.d52) .chip { border-color: var(--border-strong); background: var(--card); color: var(--foreground); font-size: 13px; }
  :global(.d52) .notice { color: var(--muted-foreground); }
  :global(.d52) .chip:hover { background: var(--muted); }
</style>
