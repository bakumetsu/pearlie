<script lang="ts">
  import { trapFocus } from "./focus";
  import type { LibraryItem } from "../api/client";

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
  class="d54-bk"
  onkeydown={(e: KeyboardEvent) => {
    if (e.key === "Escape") onclose();
  }}
>
  {#if notice}
    <p class="d54-notice">{notice}</p>
  {/if}

  <ul class="d54-list" role="list">
    {#each books as b (b.id)}
      <li>
        <button
          type="button"
          class="d54-row"
          class:on={b.id === currentId}
          aria-current={b.id === currentId}
          onclick={() => onpick(b)}
        >
          {#if b.thumb_url}
            <img src={b.thumb_url} alt="" loading="lazy" width={36} height={54} />
          {:else}
            <span class="d54-ph" aria-hidden="true"></span>
          {/if}
          <span class="d54-meta">
            <span class="d54-ttl">{b.title}</span>
            <span class="d54-prog">{b.read_page ?? 0} / {b.page_count ?? "–"}</span>
          </span>
        </button>
      </li>
    {:else}
      <li class="d54-empty">No books</li>
    {/each}
  </ul>
</div>

<style>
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
