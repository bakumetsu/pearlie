<script lang="ts">
  import { trapFocus } from "./focus";
  import type { LibraryItem } from "../api/client";
  import { shellEnabled } from "../shell/nav";

  // Flag on (D-54): v13 menu surface; current row = accent bg + border.
  const shell = shellEnabled();

  let {
    books,
    currentId,
    notice,
    onpick,
    onclose,
  }: {
    books: LibraryItem[];
    currentId: string;
    notice: string | null;
    onpick: (book: LibraryItem) => void;
    onclose: () => void;
  } = $props();
</script>

<div
  role="dialog"
  aria-label="Books"
  tabindex="-1"
  use:trapFocus
  class={shell ? "d54-bk" : "bk"}
  onkeydown={(e: KeyboardEvent) => {
    if (e.key === "Escape") onclose();
  }}
>
  {#if notice}
    <p class={shell ? "d54-notice" : "notice"}>{notice}</p>
  {/if}

  <ul class={shell ? "d54-list" : "list"} role="list">
    {#each books as b (b.id)}
      <li>
        <button
          type="button"
          class={shell ? "d54-row" : "row"}
          class:on={b.id === currentId}
          aria-current={b.id === currentId}
          onclick={() => onpick(b)}
        >
          {#if b.thumb_url}
            <img src={b.thumb_url} alt="" loading="lazy" width={36} height={54} />
          {:else}
            <span class={shell ? "d54-ph" : "ph"} aria-hidden="true"></span>
          {/if}
          <span class={shell ? "d54-meta" : "meta"}>
            <span class={shell ? "d54-ttl" : "title"}>{b.title}</span>
            <span class={shell ? "d54-prog" : "prog"}>{b.read_page ?? 0} / {b.page_count ?? "–"}</span>
          </span>
        </button>
      </li>
    {:else}
      <li class={shell ? "d54-empty" : "empty"}>No books</li>
    {/each}
  </ul>
</div>

<style>
  .bk {
    position: absolute;
    top: 72px;
    right: 16px;
    width: 320px;
    max-height: 60vh;
    overflow: auto;
    background: rgb(20 20 24 / 0.82);
    border: 1px solid var(--line-strong);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border-radius: var(--r-lg, 12px);
    padding: var(--s-2, 8px);
    font-size: var(--t-13);
    z-index: 40;
    box-shadow: 0 8px 30px rgb(0 0 0 / 0.5);
  }

  .bk :focus-visible {
    outline: 2px solid var(--accent);
  }

  .notice {
    margin: 0;
    padding: var(--s-2, 8px);
    font-size: 12px;
    color: var(--muted);
  }

  .list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .empty {
    padding: var(--s-3, 12px);
    color: var(--muted);
    font-size: 12px;
  }

  .row {
    display: flex;
    align-items: center;
    gap: var(--s-3, 12px);
    width: 100%;
    min-width: 44px;
    min-height: 44px;
    padding: 6px var(--s-2, 8px);
    background: none;
    border: 1px solid transparent;
    border-radius: var(--r-md, 10px);
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .row:hover {
    background: var(--line, #26262b);
  }

  .row.on {
    background: var(--accent-bg);
    border-color: var(--accent);
  }

  .row img,
  .ph {
    width: 36px;
    height: 54px;
    flex: none;
  }

  .row img {
    object-fit: cover;
    border-radius: 4px;
  }

  .ph {
    border-radius: 4px;
    background: var(--line, #26262b);
  }

  .meta {
    display: flex;
    flex-direction: column;
    flex: 1;
    min-width: 0;
    line-height: 1.25;
  }

  .title {
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .prog {
    font-size: 12px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }

  .d54-bk {
    position: absolute;
    top: 72px;
    right: calc(16px + env(safe-area-inset-right, 0px));
    width: 320px;
    max-width: calc(100vw - 32px);
    max-height: 60vh;
    overflow: auto;
    background: color-mix(in oklab, var(--card) 92%, transparent);
    border: 1px solid var(--border-strong);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border-radius: 10px;
    padding: 6px;
    font-size: 13px;
    color: var(--foreground);
    z-index: 40;
    box-shadow: var(--shadow-float);
  }

  .d54-notice {
    margin: 0;
    padding: 8px;
    font-size: 12px;
    color: var(--muted-foreground);
  }

  .d54-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .d54-empty {
    padding: 12px;
    color: var(--muted-foreground);
    font-size: 12px;
  }

  .d54-row {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-width: 44px;
    min-height: 44px;
    padding: 6px 8px;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: var(--foreground);
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .d54-row:hover {
    background: var(--border);
  }

  .d54-row.on {
    background: var(--accent);
    border-color: var(--primary);
  }

  .d54-row:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }

  .d54-row img,
  .d54-ph {
    width: 36px;
    height: 54px;
    flex: none;
  }

  .d54-row img {
    object-fit: cover;
    border-radius: 4px;
  }

  .d54-ph {
    border-radius: 4px;
    background: var(--muted);
  }

  .d54-meta {
    display: flex;
    flex-direction: column;
    flex: 1;
    min-width: 0;
    line-height: 1.25;
  }

  .d54-ttl {
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .d54-prog {
    font-size: 12px;
    color: var(--muted-foreground);
    font-variant-numeric: tabular-nums;
  }
</style>
