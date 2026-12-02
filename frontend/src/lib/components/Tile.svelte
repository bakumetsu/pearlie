<script lang="ts">
  import Icon from "./Icon.svelte";
  import VideoCard from "./VideoCard.svelte";
  import type { LibraryItem, WebItem } from "../api/client";
  import { formatDuration } from "../format";
  import FavBadge from "./FavBadge.svelte";
  import { inView } from "../inView";
  import { preloadGif, takeSlot } from "../gifSlots";
  import { options } from "../stores/options.svelte";
  import { selection } from "../library/selection.svelte";

  let { item, href, onnavigate, saveState = "idle", savedHref, onsave, onopen, onopenitem, variant = "grid", aspect, onaspect, landscape = false, selectable = false, revealed: revealedProp = false, onreveal, badge, badgeIcon, rowRatio }: {
    item: LibraryItem | WebItem;
    href?: string;
    onnavigate?: (e: MouseEvent) => void;
    saveState?: "idle" | "queued" | "in_library";
    savedHref?: string;
    onsave?: () => void;
    onopen?: () => void;
    onopenitem?: (item: LibraryItem) => void;
    variant?: "grid" | "wall" | "masonry" | "list";
    aspect?: number;
    // Reports the real picture shape when it differs from `aspect` by more than 3 %.
    onaspect?: (aspect: number) => void;
    landscape?: boolean;
    /** Library strip (flag on): one thumb ratio per row kind, so tiles in a row are even. */
    rowRatio?: string;
    // Shows the select circle and lets a click toggle in select mode; only where a SelectBar exists.
    selectable?: boolean;
    // A grid that unmounts tiles keeps the reveal for them: it passes the state and hears the change.
    revealed?: boolean;
    onreveal?: () => void;
    // Web tile: the site letter (as on the pill), top left. Decorative; the open link names the source.
    badge?: string;
    /** Site id: the badge shows the site icon (letter on load error). */
    badgeIcon?: string;
  } = $props();

  const isWeb = $derived("post_id" in item);
  // Direct web thumbs fall back thumb_url -> preview_url -> placeholder with Retry;
  // proxied ones (/api/media/web/) go straight to the placeholder with Retry.
  let stage = $state<0 | 1 | 2>(0);
  let badgeBroken = $state(false);
  let lastThumb = "";
  $effect(() => {
    const t = isWeb ? (item as WebItem).thumb_url : "";
    if (t !== lastThumb) {
      lastThumb = t;
      stage = 0;
    }
  });
  function webSrc(w: WebItem): string {
    return stage === 1 ? w.preview_url : w.thumb_url || w.preview_url;
  }
  function onWebError() {
    // The GIF failed after the preload: back to the still, keep the stage.
    if (gifReady) {
      gifReady = false;
      return;
    }
    const w = item as WebItem;
    // A proxied thumb never falls back to preview_url (the full file): placeholder + Retry.
    const proxied = w.thumb_url.startsWith("/api/media/web/");
    if (!proxied && stage === 0 && w.preview_url && w.preview_url !== w.thumb_url) stage = 1;
    else stage = 2;
  }
  let revealedLocal = $state(false);
  const blurred = $derived(!revealedLocal && !revealedProp && item.blur != null);
  function reveal() {
    revealedLocal = true;
    onreveal?.();
  }

  // Animated GIF in the grid: the backend sets gif_url only for a small GIF. The still stays
  // until the GIF has loaded; off screen, blurred, reduced motion or the setting off: still.
  let visible = $state(false);
  let reduced = $state(false);
  let gifReady = $state(false);
  const gifUrl = $derived(item.gif_url ?? null);
  const wantGif = $derived(
    visible && !!gifUrl && (options.values?.gif_grid ?? true) && !reduced && !blurred && stage !== 2,
  );
  $effect(() => {
    if (typeof matchMedia !== "function") return;
    const mq = matchMedia("(prefers-reduced-motion: reduce)");
    reduced = mq.matches;
    const on = () => (reduced = mq.matches);
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  });
  $effect(() => {
    if (!wantGif || !gifUrl) return;
    let release: (() => void) | null = null;
    const cancel = preloadGif(gifUrl, () => {
      release = takeSlot(() => (gifReady = false));
      gifReady = true;
    });
    return () => {
      cancel();
      release?.();
      gifReady = false;
    };
  });
  const track = (visibleNow: boolean) => (visible = visibleNow);

  function onImgLoad(e: Event) {
    const img = e.currentTarget as HTMLImageElement;
    if (!onaspect || aspect == null || !(aspect > 0) || !img.naturalWidth || !img.naturalHeight) return;
    const real = img.naturalWidth / img.naturalHeight;
    if (Math.abs(real - aspect) / aspect > 0.03) onaspect(real);
  }

  function handleMediaClick(e: MouseEvent) {
    if (blurred) {
      e.preventDefault();
      e.stopPropagation();
      reveal();
    }
  }

  function handleMediaKeydown(e: KeyboardEvent) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      e.stopPropagation();
      if (blurred) {
        reveal();
      }
    }
  }

  function handleOpenClick(e: MouseEvent) {
    if (blurred) {
      e.preventDefault();
      reveal();
      return;
    }
    // A plain click keeps the in-page open; middle or Ctrl+click follows the link into a new tab.
    const plain = e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
    if (href && !plain) return;
    e.preventDefault();
    onopen?.();
  }

  function handleLibClick(e: MouseEvent) {
    const l = item as LibraryItem;
    // In select mode a tile click toggles the pick.
    if (selectable && selection.active) {
      e.preventDefault();
      selection.toggle(l);
      return;
    }
    const plain = e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
    if (onopenitem && l.kind === "image" && plain && !e.defaultPrevented) {
      e.preventDefault();
      onopenitem(l);
      return;
    }
    onnavigate?.(e);
  }

  function getProgress(): number {
    if (isWeb) return 0;
    const lib = item as LibraryItem;
    if (lib.kind === "book" && lib.page_count && lib.read_page != null)
      return (lib.read_page / lib.page_count) * 100;
    if (lib.kind === "series" && lib.book_count && lib.read_count != null)
      return (lib.read_count / lib.book_count) * 100;
    return 0;
  }
  const progressPct = $derived(getProgress());

  const aspectRatio = $derived.by(() => {
    if (variant === "list") return "1 / 1";
    if (rowRatio && !isWeb) return rowRatio;
    if (landscape && !isWeb && (item as LibraryItem).kind === "video") return "16 / 9";
    if (variant === "wall" || variant === "masonry") {
      if (aspect != null && Number.isFinite(aspect) && aspect > 0) return `${aspect}`;
    }
    if (isWeb) {
      const w = item as WebItem;
      if (w.source === "nhentai") return "2 / 3";
      // Booru posts keep their native shape, like the library image card.
      if (w.width > 0 && w.height > 0) return `${w.width} / ${w.height}`;
      return "1 / 1";
    }
    return "2 / 3";
  });

  function metaLine(): string {
    const l = item as LibraryItem;
    const parts: string[] = [];
    if (l.width != null && l.height != null) parts.push(`${l.width}x${l.height}`);
    if (l.kind === "video" && l.duration_s != null) parts.push(formatDuration(l.duration_s));
    if (l.kind === "book" && l.page_count != null) parts.push(`${l.page_count} pages`);
    if (l.kind === "series" && l.book_count != null) parts.push(`${l.book_count} books`);
    if (l.rating != null) parts.push(`Rating ${l.rating}`);
    return parts.join(" - ");
  }
</script>

{#if isWeb}
  {@const w = item as WebItem}
  <div class="tile web {variant}" class:cv={variant !== "list"} style:aspect-ratio={variant !== "list" ? aspectRatio : undefined}>
    <div class="media" style:aspect-ratio={aspectRatio} use:inView={track}>
      {#if !w.thumb_url && !w.preview_url}
        <div class="thumb-fail">
          <Icon name="image" size={24} />
          <span class="no-preview">No preview</span>
        </div>
      {:else if stage === 2}
        <div class="thumb-fail">
          <Icon name="image" size={24} />
          <button class="retry" onclick={(e) => { e.stopPropagation(); stage = 0; }}>Retry</button>
        </div>
      {:else}
        <img src={gifReady && gifUrl ? gifUrl : webSrc(w)} alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" class:blur-img={blurred} onerror={onWebError} onload={onImgLoad} />
      {/if}
      {#if href}
        <a class="open" {href} onclick={handleOpenClick} aria-label={`${w.source} #${w.post_id}`} title={`${w.source} #${w.post_id}`}></a>
      {:else}
        <button class="open" onclick={handleOpenClick} aria-label={`${w.source} #${w.post_id}`} title={`${w.source} #${w.post_id}`}></button>
      {/if}
      {#if blurred}
        <div class="warn-overlay">Warn: {w.blur!.tag}</div>
      {/if}
      {#if badge}
        <span class="site-badge" aria-hidden="true">{#if badgeIcon && !badgeBroken}<img class="site-badge-img" src={`/api/site-icons/${badgeIcon}`} alt="" width="22" height="22" onerror={() => (badgeBroken = true)} />{:else}{badge}{/if}</span>
      {/if}
      {#if w.media_kind === "video"}
        <span class="play-badge" aria-hidden="true"><Icon name="play" size={18} /></span>
      {/if}
      {#if saveState === "in_library" || w.saved}
        {#if savedHref}
          <a class="badge" class:with-site={!!badge} href={savedHref} onclick={onnavigate}><Icon name="check" size={12} />In library</a>
        {:else}
          <span class="badge" class:with-site={!!badge}><Icon name="check" size={12} />In library</span>
        {/if}
      {/if}
      {#if saveState === "idle" && !w.saved && w.saveable !== false}
        <button class="save-btn" onclick={onsave} aria-label="Save"><Icon name="download" size={18} /></button>
      {:else if saveState === "queued"}
        <button class="save-btn" disabled aria-label="Queued"><span class="spin"><Icon name="loader" size={18} /></span></button>
      {/if}
    </div>
    {#if variant === "list"}
      <div class="info">
        <div class="title">{w.title ?? `${w.source} #${w.post_id}`}</div>
        {#if w.title}<div class="meta">{w.source} #{w.post_id}</div>{/if}
      </div>
    {/if}
  </div>
{:else}
  {@const l = item as LibraryItem}
  <a class="tile lib {variant}" class:picked={selectable && selection.has(l)} class:selecting={selectable && selection.active} class:cv={variant !== "list" && l.kind === "image"} style:aspect-ratio={variant !== "list" && l.kind === "image" ? aspectRatio : undefined} href={href} data-key={`${l.kind}:${l.id}`} onclick={handleLibClick}>
    {#if l.kind === "video"}
      <VideoCard item={l} {variant} {aspectRatio} {blurred} {landscape} meta={metaLine()} onmediaclick={handleMediaClick} onmediakeydown={handleMediaKeydown} />
    {:else}
    <div class="media" style:aspect-ratio={aspectRatio} onclick={handleMediaClick} role="button" tabindex="0" onkeydown={handleMediaKeydown} use:inView={track}>
      <img src={gifReady && gifUrl ? gifUrl : l.thumb_url} alt="" loading="lazy" decoding="async" class:blur-img={blurred} onload={onImgLoad} />
      {#if variant !== "list" && l.favorite}
        <FavBadge />
      {/if}

      {#if l.kind === "series" || l.kind === "book"}
        <div class="progress" style:width="{progressPct}%"></div>
      {/if}
      {#if blurred}
        <div class="warn-overlay">Warn: {l.blur!.tag}</div>
      {/if}
    </div>
    {#if variant === "list"}
      <div class="info">
        <div class="title">{l.title}</div>
        {#if metaLine()}
          <div class="meta">{metaLine()}</div>
        {/if}
      </div>
    {:else if l.kind !== "image"}
      <div class="title">{l.title}</div>
    {/if}
    {/if}
    {#if selectable}
    <button
      type="button"
      class="pick"
      aria-label={`Select ${l.title}`}
      aria-pressed={selection.has(l)}
      onclick={(e) => { e.preventDefault(); e.stopPropagation(); selection.toggle(l); }}
    >
      <span class="chk"><Icon name="check" size={14} /></span>
    </button>
    {/if}
  </a>
{/if}

<style>
  .tile {
    display: block;
    cursor: pointer;
    text-decoration: none;
    color: inherit;
  }
  /* Off-screen tiles skip layout and paint; aspect-ratio keeps their height stable. */
  .tile.cv {
    content-visibility: auto;
    contain-intrinsic-size: auto 200px;
  }
  .tile.lib {
    display: block;
    min-width: 0;
    position: relative;
  }
  .pick {
    position: absolute;
    top: 0;
    left: 0;
    width: 44px;
    height: 44px;
    z-index: 2;
    display: flex;
    align-items: flex-start;
    justify-content: flex-start;
    padding: 8px;
    border: none;
    background: none;
    cursor: pointer;
  }
  .pick .chk {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 2px solid rgb(255 255 255 / 0.85);
    background: rgb(0 0 0 / 0.5);
    display: flex;
    align-items: center;
    justify-content: center;
    color: transparent;
    opacity: 0;
    transition: opacity 0.12s;
  }
  .tile.lib:hover .pick .chk,
  .pick:focus-visible .chk,
  .tile.lib:has(:focus-visible) .pick .chk,
  .tile.selecting .pick .chk {
    opacity: 1;
  }
  @media (hover: none) {
    .pick .chk { opacity: 0.55; }
  }
  .pick:focus-visible {
    outline: 2px solid var(--tk-accent, var(--primary));
    outline-offset: -2px;
    border-radius: var(--tk-r-md, 8px);
  }
  .tile.picked .pick .chk {
    opacity: 1;
    background: var(--tk-accent, var(--primary));
    border-color: var(--tk-accent, var(--primary));
    color: var(--tk-on-accent, var(--primary-foreground));
  }
  .tile.picked .media {
    outline: 2px solid var(--tk-accent, var(--primary));
    outline-offset: -2px;
  }
  .media {
    position: relative;
    overflow: hidden;
    border-radius: var(--tk-r-md, 8px);
    background: var(--tk-surface, var(--card));
  }
  .media img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
  .thumb-fail {
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    color: var(--tk-muted, var(--muted-foreground));
  }
  .retry {
    position: relative;
    z-index: 1;
    min-height: 44px;
    padding: 0 12px;
    background: var(--tk-surface, var(--card));
    border: 1px solid var(--tk-line, var(--border));
    border-radius: var(--tk-r-sm, 6px);
    color: var(--tk-text, var(--foreground));
    font-size: 13px;
    cursor: pointer;
  }
  .blur-img {
    filter: blur(18px);
  }
  .warn-overlay {
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    pointer-events: none;
    background: rgba(0, 0, 0, 0.45);
    color: var(--tk-text, var(--foreground));
    font-size: 13px;
    font-weight: 600;
    border-radius: var(--tk-r-md, 8px);
  }
  .duration {
    position: absolute;
    bottom: 4px;
    right: 4px;
    z-index: 1;
    background: rgba(0, 0, 0, 0.7);
    color: var(--tk-text, var(--foreground));
    font-size: 12px;
    padding: 2px 4px;
    border-radius: var(--tk-r-sm, 6px);
  }
  .progress {
    position: absolute;
    bottom: 0;
    left: 0;
    height: 4px;
    background: var(--progress);
    z-index: 1;
  }
  .title {
    font-size: 13px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    margin-top: 4px;
    color: var(--tk-text, var(--foreground));
  }
  /* A pick shows the filled check badge only; the site
     badge ring is drawn above the icon (inset shadow on the badge itself is hidden by its content). */
  .tile.picked .media {
    outline: none;
  }
  .site-badge::after,
  .site-badge:has(.site-badge-img)::after {
    content: "";
    position: absolute;
    inset: 0;
    border-radius: inherit;
    box-shadow: inset 0 0 0 1px var(--tk-accent, var(--primary));
    pointer-events: none;
  }
  /* Web tile */
  .web .media {
    aspect-ratio: 1 / 1;
  }
  .open {
    position: absolute;
    inset: 0;
    background: transparent;
    border: none;
    cursor: pointer;
    width: 100%;
    height: 100%;
    z-index: 0;
  }
  .badge {
    position: absolute;
    top: 4px;
    left: 4px;
    z-index: 2;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: var(--ok-bg);
    color: var(--ok-fg);
    font-size: 12px;
    padding: 2px 4px;
    border-radius: var(--tk-r-sm, 6px);
    text-decoration: none;
  }
  .badge.with-site {
    left: calc(4px + 22px + 4px);
  }
  .site-badge-img {
    width: 22px;
    height: 22px;
    border-radius: inherit;
    object-fit: contain;
  }
  .site-badge {
    position: absolute;
    top: 6px;
    left: 6px;
    z-index: 2;
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 6px;
    background: rgba(0, 0, 0, 0.55);
    color: #fff;
    font-size: 11px;
    font-weight: 700;
    box-shadow: inset 0 0 0 1px var(--tk-accent, var(--primary));
    pointer-events: none;
  }
  /* Video marker: not a control, drawn above the blur overlay so it stays visible. */
  .play-badge {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    z-index: 3;
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: rgba(0, 0, 0, 0.45);
    -webkit-backdrop-filter: blur(6px);
    backdrop-filter: blur(6px);
    color: #fff;
    pointer-events: none;
  }
  .save-btn {
    position: absolute;
    bottom: 4px;
    right: 4px;
    z-index: 2;
    width: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(0, 0, 0, 0.55);
    border: none;
    border-radius: var(--tk-r-md, 8px);
    color: var(--tk-text, var(--foreground));
    cursor: pointer;
  }
  .save-btn {
    opacity: 0;
    transform: translateY(4px) scale(0.92);
    transition:
      opacity 0.18s ease-out,
      transform 0.18s ease-out;
  }
  .tile:hover .save-btn,
  .save-btn:focus-visible {
    opacity: 1;
    transform: none;
  }
  @media (hover: none) {
    .save-btn {
      opacity: 1;
      transform: none;
    }
  }
  .save-btn:disabled {
    opacity: 0.7;
    cursor: not-allowed;
  }
  .spin {
    display: inline-flex;
    animation: spin 1s linear infinite;
  }
  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
  @keyframes tick-in {
    from {
      transform: scale(0.6);
      opacity: 0;
    }
  }
  .badge {
    animation: tick-in 0.2s ease-out;
  }
  @media (prefers-reduced-motion: reduce) {
    .spin,
    .badge {
      animation: none;
    }
    .save-btn {
      transition: none;
    }
  }
  /* List variant */
  .tile.list {
    display: flex;
    align-items: center;
    gap: 16px;
    min-height: 56px;
    padding: 8px 0;
  }
  .tile.list .media {
    width: var(--list-thumb, 64px);
    flex: none;
  }
  .info {
    min-width: 0;
    flex: 1;
  }
  .info .title {
    margin-top: 0;
  }
  .meta {
    font-size: 12px;
    color: var(--tk-muted, var(--muted-foreground));
    overflow-wrap: break-word;
  }
</style>
