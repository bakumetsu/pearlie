<script lang="ts">
  import type { LibraryItemDetail } from "../api/client";
  import { formatTime } from "../player/geometry";
  import RatingStars from "./RatingStars.svelte";
  import TagEditor from "./TagEditor.svelte";
  import { shellEnabled } from "../shell/nav";
  import type { Snippet } from "svelte";

  // Flag on (D-52): token look. Flag off: today's markup and CSS.
  const shell = shellEnabled();

  let { detail, tags, onrate, onaddtag, onremovetag, onrejecttag, action }: {
    detail: LibraryItemDetail;
    tags: string[];
    onrate: (n: number) => void;
    onaddtag: (text: string) => void;
    onremovetag: (tag: string) => void;
    onrejecttag?: (tag: string) => void;
    action?: Snippet;
  } = $props();

  type Row = { dt: string; dd: string };

  const rows = $derived<Row[]>((() => {
    const r: Row[] = [];
    if (typeof detail.width === "number" && typeof detail.height === "number") {
      r.push({ dt: "Dimensions", dd: `${detail.width} × ${detail.height}` });
    }
    if (typeof detail.duration_s === "number") {
      r.push({ dt: "Duration", dd: formatTime(detail.duration_s) });
    }
    if (typeof detail.page_count === "number") {
      r.push({ dt: "Pages", dd: String(detail.page_count) });
    }
    if (typeof detail.book_count === "number") {
      const dd =
        typeof detail.read_count === "number"
          ? `${detail.book_count} (Read ${detail.read_count})`
          : String(detail.book_count);
      r.push({ dt: "Books", dd });
    }
    r.push({ dt: "Added", dd: new Date(detail.added_at).toLocaleDateString() });
    if (detail.source_url_text) {
      r.push({ dt: "Source", dd: detail.source_url_text });
    }
    return r;
  })());
</script>

{#if shell}
  <div class="flex flex-col gap-4">
    <div class="flex items-start justify-between gap-2">
      <h1 class="m-0 text-xl font-semibold">{detail.title}</h1>
      {@render action?.()}
    </div>

    <p class="m-0 text-[13px] font-semibold text-muted-foreground">Rating</p>
    <RatingStars value={detail.rating ?? null} onrate={onrate} />

    <p class="m-0 text-[13px] font-semibold text-muted-foreground">Tags</p>
    <TagEditor tags={tags} onadd={onaddtag} onremove={onremovetag} onreject={onrejecttag} />

    <p class="m-0 text-[13px] font-semibold text-muted-foreground">Details</p>
    <dl class="m-0 grid grid-cols-[auto_1fr] gap-x-3 gap-y-2 text-sm">
      {#each rows as row (row.dt)}
        <dt class="text-muted-foreground">{row.dt}</dt>
        <dd class="m-0 text-right [overflow-wrap:anywhere]">{row.dd}</dd>
      {/each}
    </dl>
  </div>
{:else}
<div class="panel">
  <h1 class="title">{detail.title}</h1>

  <p class="label">Rating</p>
  <RatingStars value={detail.rating ?? null} onrate={onrate} />

  <p class="label">Tags</p>
  <TagEditor tags={tags} onadd={onaddtag} onremove={onremovetag} onreject={onrejecttag} />

  <dl class="details">
    {#each rows as row (row.dt)}
      <dt>{row.dt}</dt>
      <dd>{row.dd}</dd>
    {/each}
  </dl>
</div>
{/if}

<style>
  .panel {
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
  }
  .title {
    font-size: var(--t-20);
    color: var(--text);
    margin: 0;
  }
  .label {
    font-size: var(--t-12);
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin: 0;
  }
  .details {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--s-2) var(--s-3);
    margin: 0;
  }
  .details dt {
    color: var(--muted);
    font-size: var(--t-14);
  }
  .details dd {
    color: var(--text);
    font-size: var(--t-14);
    margin: 0;
  }
</style>
