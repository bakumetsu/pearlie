<script lang="ts">
  import { onMount } from "svelte";
  import type { LibraryItem } from "../api/client";
  import Icon from "../components/Icon.svelte";
  import { isFinished } from "./seriesProgress";

  // continueId marks the Continue book (outline and scroll); null when the primary button says Read.
  // selectMode (Edit): a click toggles the pick instead of opening the book.
  let { books, continueId = null, view = "grid", selectMode = false, picked = () => false, ontoggle, onopen }: {
    books: LibraryItem[];
    view?: "grid" | "list";
    continueId?: string | null;
    selectMode?: boolean;
    picked?: (book: LibraryItem) => boolean;
    ontoggle?: (book: LibraryItem) => void;
    onopen: (book: LibraryItem) => void;
  } = $props();
  const click = (book: LibraryItem): void => (selectMode ? ontoggle?.(book) : onopen(book));
  const pct = (b: LibraryItem): number =>
    typeof b.page_count === "number" && b.page_count > 0 && (b.read_page ?? 0) > 0
      ? Math.min(100, ((b.read_page ?? 0) / b.page_count) * 100)
      : 0;
  let gridEl = $state<HTMLElement | null>(null);

  // Long series: bring the Continue book into view once after load.
  onMount(() => {
    gridEl?.querySelector<HTMLElement>("[data-cont]")?.scrollIntoView?.({ block: "nearest" });
  });
</script>

{#if books.length === 0}
  <p class="empty">No books</p>
{:else}
  <div class={view === "grid" ? "grid" : "lv"} bind:this={gridEl}>
    {#each books as book, i (book.id)}
      {@const done = isFinished(book)}
      {@const cont = continueId !== null && continueId === book.id}
      {@const p = pct(book)}
      {@const on = selectMode && picked(book)}
      <button
        type="button"
        class={view === "grid" ? "tile" : "row"}
        class:cont
        class:sel={selectMode}
        class:on
        aria-label={done ? book.title + ", read" : book.title}
        aria-pressed={selectMode ? on : undefined}
        onclick={() => click(book)}
        data-cont={cont ? "1" : undefined}
      >
        {#if view === "grid"}
          <div class="th">
            <img src={book.thumb_url} alt="" loading="lazy" />
            <span class="num">{i + 1}</span>
            {#if selectMode}<span class="chk" aria-hidden="true">{#if on}<Icon name="check" size={14} />{/if}</span>{/if}
            {#if done}<span class="tick" aria-hidden="true"><Icon name="check" size={14} /></span>{/if}
            {#if p > 0 && !done}<div class="pb"><i style="width: {p}%"></i></div>{/if}
          </div>
          <span class="tn">{book.title}</span>
        {:else}
          {#if selectMode}<span class="chk" aria-hidden="true">{#if on}<Icon name="check" size={14} />{/if}</span>{/if}
          <span class="rn">{i + 1}</span>
          <img class="rt" src={book.thumb_url} alt="" loading="lazy" />
          <span class="tn">{book.title}</span>
          {#if done}<span class="tick" aria-hidden="true"><Icon name="check" size={14} /></span>{/if}
        {/if}
      </button>
    {/each}
  </div>
{/if}

<style>
  .empty { color: var(--muted); font-size: 14px; margin: 12px 0 0; }
  .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 16px; }
  .lv { display: flex; flex-direction: column; gap: 4px; margin-top: 16px; }
  @media (min-width: 900px) { .grid { grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); } }
  .tile { display: flex; flex-direction: column; gap: 8px; padding: 0; min-width: 0; min-height: 44px; background: transparent; border: 0; border-radius: 12px; color: var(--legacy-text); font: inherit; text-align: left; cursor: pointer; }
  .tile:focus-visible, .row:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  .th { position: relative; aspect-ratio: 2 / 3; overflow: hidden; border-radius: 12px; background: var(--legacy-surface); }
  .tile:hover .th { box-shadow: 0 0 0 2px var(--legacy-line-strong); }
  .tile.cont .th { box-shadow: 0 0 0 2px var(--progress); }
  .th img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .num { position: absolute; left: 6px; top: 6px; min-width: 22px; height: 22px; padding: 0 6px; border-radius: 999px; background: rgb(0 0 0 / .65); color: #fff; font-size: 12px; display: grid; place-items: center; }
  @media (hover: hover) {
    .num { opacity: 0; transition: opacity .15s; }
    .tile:hover .num, .tile:focus-visible .num { opacity: 1; }
  }
  .tick { position: absolute; right: 6px; top: 6px; width: 22px; height: 22px; border-radius: 50%; background: rgb(0 0 0 / .65); color: #fff; display: grid; place-items: center; }
  .pb { position: absolute; left: 0; right: 0; bottom: 0; height: 4px; background: rgb(0 0 0 / .5); }
  .pb i { display: block; height: 100%; background: var(--progress); }
  .tn { font-size: 12px; display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; min-width: 0; }
  .row { position: relative; display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 4px; background: transparent; border: 0; border-radius: 8px; color: var(--legacy-text); font: inherit; text-align: left; cursor: pointer; }
  .row:hover { background: var(--legacy-surface); }
  .row.cont { box-shadow: inset 0 0 0 2px var(--progress); }
  .rn { width: 28px; text-align: right; color: var(--muted); font-size: 13px; flex: none; }
  .rt { width: 36px; aspect-ratio: 2 / 3; object-fit: cover; border-radius: 4px; background: var(--legacy-surface); flex: none; }
  .row .tn { flex: 1; font-size: 14px; }
  .row .tick { position: static; flex: none; }
  /* Edit mode: select circle top-left (as Library Tile .chk); the number badge moves to bottom-left. */
  .chk { position: absolute; left: 6px; top: 6px; width: 24px; height: 24px; border-radius: 50%; border: 2px solid #fff; background: rgb(0 0 0 / .45); color: var(--primary-foreground, #111); display: grid; place-items: center; }
  .chk::before { content: ""; position: absolute; inset: -10px; }
  .tile.on .chk, .row.on .chk { background: var(--primary, var(--accent)); border-color: var(--primary, var(--accent)); }
  .tile.on .th { box-shadow: 0 0 0 3px var(--primary, var(--accent)); }
  .row.on { background: var(--legacy-surface); }
  .tile.sel .num { top: auto; bottom: 6px; opacity: 1; }
  .row .chk { position: relative; left: auto; top: auto; flex: none; }
  /* Flag on (D-52): Tile look and read tick, under .d52 from BookPage. */
  :global(.d52) .empty, :global(.d52) .rn { color: var(--muted-foreground); }
  :global(.d52) .tile { color: var(--foreground); }
  :global(.d52) .th { border-radius: 12px; background: var(--card); }
  :global(.d52) .tile:hover .th { box-shadow: 0 0 0 2px var(--border-strong); }
  :global(.d52) .tile.cont .th { box-shadow: 0 0 0 2px var(--progress); }
  :global(.d52) .tile.on .th { box-shadow: 0 0 0 3px var(--primary, var(--accent)); }
  :global(.d52) .tile:focus-visible, :global(.d52) .row:focus-visible { outline-color: var(--ring); }
  :global(.d52) .tick { background: var(--primary); color: var(--primary-foreground); }
  :global(.d52) .row { color: var(--foreground); }
  :global(.d52) .row:hover { background: var(--muted); }
  :global(.d52) .rt { background: var(--card); }
</style>
