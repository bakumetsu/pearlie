<!-- WallOverlay: dark image viewer layer over the Wall/Masonry grid (T-65 core) -->
<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import type { Api, LibraryItem, WebItem } from "../api/client";
  import { shellEnabled } from "../shell/nav";
  import { keyOf } from "../stores/shared.svelte";
  import { createItemView } from "../item/itemView.svelte";
  import type { GridLike, ToastsLike } from "../item/itemView.svelte";
  import { canStep, stepInList, nearestInList, pageEdge, arrivalIdx, stepTarget, type ListGrid } from "../item/listNav";
  import ImageStage from "../item/ImageStage.svelte";
  import { createZoom, zoomKey } from "../item/zoomModel.svelte";
  import Icon from "../components/Icon.svelte";
  import { rangeText, queueText } from "./pager";
  import { swipeDir } from "./swipe";
  import RatingStars from "../item/RatingStars.svelte";
  import { itemHref } from "../item/kinds";
  import Backdrop from "../components/Backdrop.svelte";
  import { options } from "../stores/options.svelte";
  import { sfw } from "../stores/sfw.svelte";
  import { backdropStrength } from "../options/backdrop";

  type OverlayGrid = ListGrid &
    GridLike & {
      total: number | null;
      stats: { megapixels?: number | null; size_bytes?: number | null } | null;
    };

  let {
    id,
    grid,
    perPage,
    api,
    toasts,
    onstep,
    onclose,
    web,
  }: {
    id: string;
    grid: OverlayGrid;
    perPage: number;
    api: Api;
    toasts: ToastsLike;
    onstep: (id: string) => void;
    onclose: () => void;
    // D-29 (flag on): a booru post in the same layer; id and grid are not used then
    web?: {
      item: WebItem;
      saveState?: "idle" | "queued" | "in_library" | "blocked";
      savedHref?: string;
      onsave: () => void;
      onreject?: (tag: string) => void;
      onprev?: () => void;
      onnext?: () => void;
    };
  } = $props();

  // Flag on (D-52): token look. Flag off: today's markup and CSS.
  const shell = shellEnabled();
  let openTagIdx = $state(-1);

  let layerEl: HTMLDivElement | undefined = $state();
  let closeEl: HTMLButtonElement | undefined = $state();
  const zoom = createZoom();
  let stepping = $state(false);
  let deleting = $state(false);
  let imageFailed = $state(false);
  let retryN = $state(0);
  let fullscreen = $state(false);
  const canFullscreen =
    typeof document !== "undefined" &&
    document.fullscreenEnabled === true &&
    typeof HTMLElement.prototype.requestFullscreen === "function";

  const backdrop = $derived(backdropStrength(options.values, "wall", sfw?.on ?? false));
  let swipeStart: { id: number; x: number; y: number } | null = null;
  let swipeHandled = false;
  const activePointers = new SvelteSet<number>();

  // svelte-ignore state_referenced_locally
  // grid, api and toasts are fixed for the lifetime of the overlay
  const view = createItemView({ api, grid, toasts });

  $effect(() => {
    const i = id;
    if (web) return;
    untrack(() => {
      void view.load("images", i);
      zoom.reset();
      imageFailed = false;
      retryN = 0;
    });
  });



  const key = $derived("image:" + id);
  const current = $derived(
    (grid.items.find((t) => keyOf(t) === key) ?? null) as LibraryItem | null
  );

  const imageSrc = $derived(
    view.status === "loading"
      ? (current?.thumb_url ?? "")
      : (view.detail?.full_url ?? view.detail?.thumb_url ?? current?.thumb_url ?? "")
  );

  const stageSrc = $derived(
    retryN > 0 && imageSrc
      ? imageSrc + (imageSrc.includes("?") ? "&" : "?") + "r=" + retryN
      : imageSrc
  );

  const name = $derived(
    view.detail?.file_name ??
      view.detail?.title ??
      current?.file_name ??
      current?.title ??
      ""
  );

  const busy = $derived(view.status === "loading" || stepping || deleting);

  const canPrev = $derived(web ? !!web.onprev : canStep(grid, key, -1, { cross: true, kind: "image" }));
  const canNext = $derived(web ? !!web.onnext : canStep(grid, key, 1, { cross: true, kind: "image" }));
  const webTitle = $derived(web ? (web.item.title ?? `${web.item.source} #${web.item.post_id}`) : "");
  const webSized = $derived(!!web && web.item.width > 0 && web.item.height > 0);
  const webMediaStyle = $derived(
    web && webSized ? `aspect-ratio: ${web.item.width} / ${web.item.height}; --ratio: ${web.item.width / web.item.height};` : undefined,
  );



  const range = $derived(
    rangeText({
      page: grid.page,
      perPage,
      shown: grid.items.length,
      total: grid.total,
      stats: grid.stats
        ? {
            megapixels: grid.stats.megapixels ?? null,
            size_bytes: grid.stats.size_bytes ?? null,
          }
        : null,
    })
  );

  const queue = $derived(
    queueText({
      page: grid.page,
      perPage,
      index: grid.items.findIndex((t) => keyOf(t) === key),
      total: grid.total,
    })
  );

  const zoomLocked = $derived(view.status === "loading");

  function toggleZoom() {
    if (deleting || zoomLocked) return;
    zoom.toggleAt(0, 0);
  }

  const canRate = $derived(view.status === "ready" && view.detail?.id === id);

  function rate(n: number) {
    if (!canRate || deleting) return;
    void view.setRating(n);
  }

  const detailsHref = $derived(itemHref({ kind: "image", id }));

  async function step(dir: 1 | -1) {
    if (web) {
      if (dir === 1) web.onnext?.();
      else web.onprev?.();
      return;
    }
    if (stepping || deleting) return;
    if (!canStep(grid, key, dir, { cross: true, kind: "image" })) return;
    stepping = true;
    try {
      const t = await stepInList(grid, key, dir, { cross: true, kind: "image" });
      if (t) {
        onstep(t.id);
      } else {
        exitFs();
        toasts.push({ kind: "error", message: "Could not load the next page" });
      }
    } finally {
      stepping = false;
    }
  }

  function neighbourTarget() {
    const idx = grid.items.findIndex((t) => keyOf(t) === key);
    return nearestInList(grid.items, idx, 1, "image") ?? nearestInList(grid.items, idx, -1, "image");
  }

  async function stepAfterRemoval(target: ReturnType<typeof neighbourTarget>) {
    if (target) {
      onstep(target.id);
      return;
    }
    const dir: 1 | -1 = pageEdge(grid, 1) ? 1 : -1;
    if (pageEdge(grid, dir)) {
      const firstKey = grid.items[0] ? keyOf(grid.items[0]) : null;
      const prevLen = grid.items.length;
      await grid.goTo(stepTarget(grid, dir));
      if (grid.status !== "error" && grid.more !== "error") {
        const items = grid.items;
        const t = nearestInList(items, arrivalIdx(grid, dir, firstKey, prevLen), dir, "image");
        if (t) {
          grid.markCrossed();
          onstep(t.id);
          return;
        }
      }
      toasts.push({ kind: "error", message: "Could not load the next page" });
    }
    close();
  }

  async function onDelete() {
    if (!canRate || deleting || stepping) return;
    const target = neighbourTarget();
    exitFs();
    deleting = true;
    try {
      await view.remove();
      if (view.status !== "gone") return;
      await stepAfterRemoval(target);
    } finally {
      deleting = false;
    }
  }

  async function handleGone() {
    const target = neighbourTarget();
    grid.removeById(key);
    exitFs();
    toasts.push({ kind: "info", message: "This image is gone" });
    deleting = true;
    try {
      await stepAfterRemoval(target);
    } finally {
      deleting = false;
    }
  }

  $effect(() => {
    if (view.status === "gone" && !untrack(() => deleting)) {
      untrack(() => {
        void handleGone();
      });
    }
  });

  function retry() {
    if (view.status === "error") {
      void view.load("images", id);
    } else {
      imageFailed = false;
      retryN += 1;
    }
  }



  function onKey(e: KeyboardEvent) {
    if (e.key === "Tab") {
      const sel =
        'button:not([disabled]), select, input, a[href], [tabindex]:not([tabindex="-1"])';
      const focusable = layerEl?.querySelectorAll(sel);
      if (focusable && focusable.length > 0) {
        const first = focusable[0] as HTMLElement;
        const last = focusable[focusable.length - 1] as HTMLElement;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      } else {
        e.preventDefault();
      }
      return;
    }

    const target = e.target as HTMLElement;
    if (
      target.tagName === "INPUT" ||
      target.tagName === "SELECT" ||
      target.tagName === "TEXTAREA" ||
      target.isContentEditable
    )
      return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    if (!web && !deleting && !zoomLocked && zoomKey(e, zoom)) {
      e.stopPropagation();
      return;
    }

    if (e.key === "ArrowLeft" || e.key === "j") {
      e.preventDefault();
      e.stopPropagation();
      step(-1);
    } else if (e.key === "ArrowRight" || e.key === "l") {
      e.preventDefault();
      e.stopPropagation();
      step(1);
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (web) {
      return;
    } else if (/^[1-5]$/.test(e.key)) {
      e.preventDefault();
      e.stopPropagation();
      rate(Number(e.key));
    } else if (e.key === "Delete") {
      e.preventDefault();
      e.stopPropagation();
      void onDelete();
    }
  }

  function onSwipePointerDown(e: PointerEvent) {
    if (e.pointerType !== "touch") return;
    activePointers.add(e.pointerId);
    if (
      activePointers.size > 1 ||
      zoom.active ||
      stepping || deleting ||
      (e.target as HTMLElement).closest("button, a, select, input") !== null
    ) {
      swipeStart = null;
    } else {
      swipeStart = { id: e.pointerId, x: e.clientX, y: e.clientY };
    }
  }

  function onSwipePointerUp(e: PointerEvent) {
    activePointers.delete(e.pointerId);
    if (swipeStart && swipeStart.id === e.pointerId) {
      const dir = swipeDir(e.clientX - swipeStart.x, e.clientY - swipeStart.y);
      swipeStart = null;
      if (dir !== null) {
        swipeHandled = true;
        setTimeout(() => {
          swipeHandled = false;
        }, 0);
        void step(dir);
      }
    }
  }

  function onSwipePointerCancel(e: PointerEvent) {
    activePointers.delete(e.pointerId);
    swipeStart = null;
  }

  function onSwipeClickGuard(e: MouseEvent) {
    if (swipeHandled) {
      swipeHandled = false;
      e.stopPropagation();
      e.preventDefault();
    }
  }

  function onLayerClick(e: MouseEvent) {
    const target = e.target as HTMLElement;
    if (
      e.target === e.currentTarget ||
      target.dataset.layerClose !== undefined ||
      target.classList.contains("mid") ||
      target.classList.contains("stage-wrap") ||
      target.classList.contains("stage")
    ) {
      close();
    }
  }

  function exitFs() {
    if (layerEl && document.fullscreenElement === layerEl) {
      void document.exitFullscreen().catch(() => {});
    }
  }

  function close() {
    exitFs();
    onclose();
  }

  function toggleFullscreen() {
    if (!layerEl) return;
    if (document.fullscreenElement === layerEl) {
      void document.exitFullscreen().catch(() => {});
    } else {
      void layerEl.requestFullscreen().catch(() => {});
    }
  }

  function onFsChange() {
    fullscreen = layerEl != null && document.fullscreenElement === layerEl;
  }

  onMount(() => {
    closeEl?.focus();
    document.addEventListener("fullscreenchange", onFsChange);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      exitFs();
    };
  });
</script>

{#if shell}
<div
  class="ui-root fixed inset-0 z-[950] flex flex-col bg-black/80 text-white outline-none backdrop-blur-md"
  role="dialog"
  aria-modal="true"
  aria-label={web ? "Post viewer" : "Image viewer"}
  tabindex="-1"
  onkeydown={onKey}
  onclick={onLayerClick}
  bind:this={layerEl}
>
  <Backdrop src={web ? (web.item.media_kind === "video" ? web.item.thumb_url : web.item.preview_url) : stageSrc} strength={backdrop} />
  <div class="relative z-[1] flex items-center justify-center p-4">
    <button type="button" class="absolute left-4 grid size-11 min-h-11 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! hover:bg-black/70" aria-label="Close" onclick={close} bind:this={closeEl}>
      <Icon name="x" size={24} />
    </button>
    {#if !web}
      <div class="flex items-center gap-2 text-sm tabular-nums">
        {#if queue}<span>{queue}</span>{:else if grid.pages !== null}<span>{grid.page} / {grid.pages}</span>{:else}<span>Page {grid.page}</span>{/if}
        {#if range}<span class="hidden text-white/60 min-[601px]:inline">{range}</span>{/if}
      </div>
    {/if}
  </div>

  <div class="relative z-[1] flex min-h-0 flex-1 flex-col min-[720px]:flex-row">
    <div class="relative flex min-h-0 min-w-0 flex-1 items-center justify-center overflow-hidden" data-layer-close>
      <button type="button" class="absolute top-1/2 left-2 z-[2] grid size-11 min-h-11 -translate-y-1/2 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! opacity-70 hover:opacity-100 focus-visible:opacity-100 disabled:opacity-30 max-[719.98px]:opacity-80" aria-label={web ? "Previous" : "Previous image"} disabled={!canPrev} onclick={() => step(-1)}>
        <Icon name="chevron-left" size={28} />
      </button>
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div
        class="relative flex size-full items-center justify-center transition-opacity {view.status === 'loading' && !web ? '[&_img]:blur-[6px]' : ''} {busy && !web ? 'opacity-60' : ''}"
        data-layer-close
        aria-busy={web ? false : busy}
        onpointerdown={onSwipePointerDown}
        onpointerup={onSwipePointerUp}
        onpointercancel={onSwipePointerCancel}
        onclickcapture={onSwipeClickGuard}
        onerrorcapture={(e) => { if (!web && e.target instanceof HTMLImageElement && view.status === "ready") imageFailed = true; }}
      >
        {#if web}
          {#if web.item.media_kind === "video"}
            <video src={web.item.preview_url} controls loop muted playsinline preload="metadata" style={webMediaStyle} class="max-h-full max-w-full object-contain"></video>
          {:else}
            <img src={web.item.preview_url} alt={web.item.title ?? ""} style={webMediaStyle} class="max-h-full max-w-full object-contain" />
          {/if}
        {:else if view.status === "error" || imageFailed}
          <div class="flex flex-col items-center gap-4 rounded-lg bg-destructive/15 p-4 text-center" role="alert">
            <p class="m-0 text-destructive!">Could not load this image</p>
            <div class="flex gap-4">
              <button type="button" class="min-h-11 min-w-11 cursor-pointer rounded-md border-0 bg-white/15 px-4 text-white!" onclick={retry}>Retry</button>
              <a class="grid min-h-11 min-w-11 place-items-center rounded-md bg-white/15 px-4 text-white! no-underline" href={detailsHref}>Open details</a>
            </div>
          </div>
        {:else if view.status !== "gone" && stageSrc}
          <ImageStage src={stageSrc} alt={name} preload={null} {zoom} disabled={zoomLocked} />
        {/if}
        {#if view.status === "loading" && !web}<span class="absolute size-8 animate-spin rounded-full border-[3px] border-white/30 border-t-white" aria-hidden="true"></span>{/if}
      </div>
      <button type="button" class="absolute top-1/2 right-2 z-[2] grid size-11 min-h-11 -translate-y-1/2 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! opacity-70 hover:opacity-100 focus-visible:opacity-100 disabled:opacity-30 max-[719.98px]:opacity-80" aria-label={web ? "Next" : "Next image"} disabled={!canNext} onclick={() => step(1)}>
        <Icon name="chevron-right" size={28} />
      </button>
    </div>

    {#if web}
      <aside class="flex w-[360px] shrink-0 flex-col gap-4 overflow-y-auto border-l border-border bg-card p-4 text-card-foreground max-[719.98px]:max-h-[45%] max-[719.98px]:w-full max-[719.98px]:border-t max-[719.98px]:border-l-0">
        <div class="flex items-start gap-2">
          <h2 class="m-0 min-w-0 flex-1 text-xl font-semibold [overflow-wrap:anywhere]">{webTitle}</h2>
          {#if web.item.owned}
            <span class="grid h-7 place-items-center text-muted-foreground" role="img" aria-label="Saved in your library" title="Saved in your library"><Icon name="library" size={18} /></span>
          {/if}
        </div>
        {#if web.item.tags && web.item.tags.length}
          <section class="flex flex-col gap-2">
            <p class="m-0 text-[13px] font-semibold text-muted-foreground">Tags</p>
            <ul class="m-0 flex list-none flex-wrap gap-2 p-0">
              {#each web.item.tags as tag, i (i)}
                <li class="relative">
                  {#if web.onreject}
                    <button type="button" class="relative min-h-9! cursor-pointer rounded-full border border-border bg-transparent px-3 text-[13px] text-foreground! after:absolute after:-inset-y-1 after:inset-x-0 after:content-[''] hover:border-border-strong" onclick={() => (openTagIdx = openTagIdx === i ? -1 : i)}>{tag.name}</button>
                    {#if openTagIdx === i}
                      <div class="mt-1 rounded-lg border border-input bg-popover p-1.5 shadow-[var(--shadow-float)]">
                        <button type="button" class="flex h-11 w-full cursor-pointer items-center rounded-md border-0 bg-destructive/15 px-2.5 text-left text-destructive!" onclick={() => { web.onreject?.(tag.name); openTagIdx = -1; }}>Reject this tag</button>
                      </div>
                    {/if}
                  {:else}
                    <span class="inline-block rounded-full border border-border px-3 py-1.5 text-[13px]">{tag.name}</span>
                  {/if}
                </li>
              {/each}
            </ul>
          </section>
        {/if}
        {#if web.item.saveable !== false}
          {#if web.saveState === "in_library"}
            <a class="mt-auto inline-flex h-11 items-center justify-center gap-2 rounded-md bg-ok/15 px-4 font-semibold text-ok! no-underline" href={web.savedHref}><Icon name="check" size={18} />In library</a>
          {:else if web.saveState === "queued"}
            <button type="button" class="mt-auto inline-flex h-11 items-center justify-center gap-2 rounded-md border-0 bg-accent px-4 font-semibold text-primary! opacity-60" disabled><span class="inline-flex animate-spin motion-reduce:animate-none"><Icon name="loader" size={18} /></span>Queued</button>
          {:else if web.saveState === "blocked"}
            <button type="button" class="mt-auto inline-flex h-11 items-center justify-center gap-2 rounded-md border-0 bg-destructive/15 px-4 font-semibold text-destructive! opacity-80" disabled><Icon name="alert" size={18} />Blocked by a rule</button>
          {:else}
            <button type="button" class="mt-auto inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-md border-0 bg-primary px-4 font-semibold text-primary-foreground! hover:bg-primary/90" onclick={web.onsave}><Icon name="download" size={18} />Save</button>
          {/if}
        {/if}
        <dl class="m-0 text-xs text-muted-foreground"><dt class="sr-only">Source</dt><dd class="m-0">Source: {web.item.source} · Post {web.item.post_id}</dd></dl>
      </aside>
    {/if}
  </div>

  {#if !web}
    <div class="relative z-[1] grid grid-cols-[1fr_auto_1fr] items-center p-4 max-[719.98px]:grid-cols-[1fr_auto] max-[719.98px]:gap-y-2">
      <div class="flex items-center justify-self-start max-[719.98px]:order-2"><RatingStars value={canRate ? (view.detail?.rating ?? null) : null} onrate={rate} /></div>
      <div class="max-w-[460px] truncate text-center text-sm font-semibold max-[719.98px]:order-1 max-[719.98px]:col-span-2 max-[719.98px]:max-w-full">{name}</div>
      <div class="flex items-center justify-end gap-2 max-[719.98px]:order-3">
        <button type="button" class="grid size-11 min-h-11 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! hover:bg-black/70 aria-pressed:bg-white/20 disabled:opacity-40" aria-label="Zoom" aria-pressed={zoom.active} disabled={zoomLocked} onclick={toggleZoom}><Icon name={zoom.active ? "zoom-out" : "zoom-in"} size={22} /></button>
        {#if canFullscreen}<button type="button" class="grid size-11 min-h-11 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! hover:bg-black/70 aria-pressed:bg-white/20" aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen"} title={fullscreen ? "Exit fullscreen" : "Fullscreen"} aria-pressed={fullscreen} onclick={toggleFullscreen}><Icon name={fullscreen ? "minimize" : "maximize"} size={22} /></button>{/if}
        <a class="grid size-11 place-items-center rounded-full bg-black/50 text-white! no-underline hover:bg-black/70 {canRate ? '' : 'pointer-events-none opacity-40'}" href={detailsHref} aria-label="Details" aria-disabled={!canRate} tabindex={canRate ? undefined : -1} onclick={(e) => { if (!canRate) e.preventDefault(); }}><Icon name="info" size={22} /></a>
        <button type="button" class="grid size-11 min-h-11 cursor-pointer place-items-center rounded-full border-0 bg-black/50 p-0 text-white! hover:bg-black/70 hover:text-destructive! disabled:opacity-40" aria-label="Delete" disabled={!canRate || deleting} onclick={onDelete}><Icon name="trash" size={22} /></button>
      </div>
    </div>
  {/if}
</div>
{:else}
<div
  class="layer"
  role="dialog"
  aria-modal="true"
  aria-label="Image viewer"
  tabindex="-1"
  onkeydown={onKey}
  onclick={onLayerClick}
  bind:this={layerEl}
>
  <Backdrop src={stageSrc} strength={backdrop} />
  <div class="top">
    <button
      type="button"
      class="close"
      aria-label="Close"
      onclick={close}
      bind:this={closeEl}
    >
      <Icon name="x" size={24} />
    </button>
    <div class="page-area">
      {#if queue}
        <span class="page-text queue-pos">{queue}</span>
      {:else if grid.pages !== null}
        <span class="page-text">{grid.page} / {grid.pages}</span>
      {:else}
        <span class="page-text">Page {grid.page}</span>
      {/if}
      <span class="divider" aria-hidden="true"></span>
      {#if range}
        <span class="range">{range}</span>
      {/if}
    </div>
  </div>

  <div class="mid">
    <button
      type="button"
      class="nav nav-prev"
      aria-label="Previous image"
      disabled={!canPrev}
      onclick={() => step(-1)}
    >
      <Icon name="chevron-left" size={30} />
    </button>
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div
      class="stage-wrap"
      class:loading={view.status === "loading"}
      aria-busy={busy}
      onpointerdown={onSwipePointerDown}
      onpointerup={onSwipePointerUp}
      onpointercancel={onSwipePointerCancel}
      onclickcapture={onSwipeClickGuard}
      onerrorcapture={(e) => { if (e.target instanceof HTMLImageElement && view.status === "ready") imageFailed = true; }}
    >
      {#if view.status === "error" || imageFailed}
        <div class="errbox" role="alert"><p>Could not load this image</p><div class="errbtns"><button type="button" class="retry" onclick={retry}>Retry</button><a class="retry" href={detailsHref}>Open details</a></div></div>
      {:else if view.status !== "gone" && stageSrc}
        <ImageStage src={stageSrc} alt={name} preload={null} {zoom} disabled={zoomLocked} />
      {/if}
      {#if view.status === "loading"}<span class="spinner" aria-hidden="true"></span>{/if}
    </div>
    <button
      type="button"
      class="nav nav-next"
      aria-label="Next image"
      disabled={!canNext}
      onclick={() => step(1)}
    >
      <Icon name="chevron-right" size={30} />
    </button>
  </div>

  <div class="bottom">
    <div class="bar-left"><RatingStars value={canRate ? (view.detail?.rating ?? null) : null} onrate={rate} /></div>
    <div class="bar-name">{name}</div>
    <div class="bar-right"><button type="button" class="act" aria-label="Zoom" aria-pressed={zoom.active} disabled={zoomLocked} onclick={toggleZoom}><Icon name={zoom.active ? "zoom-out" : "zoom-in"} size={22} /></button>{#if canFullscreen}<button type="button" class="act" aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen"} title={fullscreen ? "Exit fullscreen" : "Fullscreen"} aria-pressed={fullscreen} onclick={toggleFullscreen}><Icon name={fullscreen ? "minimize" : "maximize"} size={22} /></button>{/if}<a class="act" class:disabled={!canRate} href={detailsHref} aria-label="Details" aria-disabled={!canRate} tabindex={canRate ? undefined : -1} onclick={(e) => { if (!canRate) e.preventDefault(); }}><Icon name="info" size={22} /></a><button type="button" class="act danger" aria-label="Delete" disabled={!canRate || deleting} onclick={onDelete}><Icon name="trash" size={22} /></button></div>
    <!-- bar-right: action group (zoom, fullscreen, details, trash); room for a favourite heart between zoom and details -->
  </div>
</div>
{/if}

<style>
  .layer {
    position: fixed;
    inset: 0;
    z-index: 950;
    background: rgba(0, 0, 0, 0.82);
    backdrop-filter: blur(12px);
    animation: overlay-fade 150ms ease-out;
    color: #fff;
    display: flex;
    flex-direction: column;
    outline: none;
  }

  @keyframes overlay-fade {
    from { opacity: 0; }
    to { opacity: 1; }
  }

  .layer:focus-visible {
    outline: 2px solid #fff;
    outline-offset: -2px;
  }

  .top {
    position: relative;
    z-index: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
    padding: var(--s-4);
  }

  .close {
    position: absolute;
    left: var(--s-4);
    min-width: 44px;
    min-height: 44px;
    width: 44px;
    height: 44px;
    background: none;
    border: 0;
    color: inherit;
    cursor: pointer;
    display: grid;
    place-items: center;
  }

  .page-area {
    display: flex;
    align-items: center;
    gap: 8px;
  }



  .page-text {
    font-size: 0.9rem;
  }



  .divider {
    width: 1px;
    height: 18px;
    background: rgba(255, 255, 255, 0.3);
    flex-shrink: 0;
  }

  .range {
    color: rgba(255, 255, 255, 0.6);
    font-size: 0.85rem;
  }

  @media (max-width: 600px) {
    .range {
      display: none;
    }
  }

  .mid {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
    z-index: 1;
    overflow: hidden;
    min-height: 0;
  }

  .nav {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    width: 56px;
    height: 56px;
    background: none;
    border: 0;
    color: inherit;
    cursor: pointer;
    display: grid;
    place-items: center;
    opacity: 0.7;
    z-index: 1;
  }

  .nav:hover:not(:disabled) {
    opacity: 1;
  }

  .nav:disabled {
    opacity: 0.3;
    cursor: default;
  }

  .nav-prev {
    left: 0;
  }

  .nav-next {
    right: 0;
  }

  .stage-wrap :global(.stage) {
    background: transparent;
  }

  .stage-wrap {
    position: relative;
    display: flex;
    align-items: center;
    justify-content: center;
    width: 100%;
    height: 100%;
    transition: opacity 0.15s;
  }

  .stage-wrap[aria-busy="true"] {
    opacity: 0.6;
  }

  .stage-wrap.loading :global(img) {
    filter: blur(6px);
  }

  .spinner {
    position: absolute;
    width: 32px;
    height: 32px;
    border: 3px solid rgba(255,255,255,0.3);
    border-top-color: #fff;
    border-radius: 50%;
    animation: overlay-spin 0.8s linear infinite;
  }

  @keyframes overlay-spin {
    to { transform: rotate(360deg); }
  }

  .errbox {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: var(--s-4);
    text-align: center;
    padding: var(--s-4);
  }

  .errbox p {
    margin: 0;
    color: rgba(255,255,255,0.8);
  }

  .errbtns {
    display: flex;
    gap: var(--s-4);
  }

  .retry {
    min-width: 44px;
    min-height: 44px;
    display: inline-grid;
    place-items: center;
    padding: 0 var(--s-4);
    background: rgba(255,255,255,0.15);
    border: 0;
    border-radius: var(--r-md);
    color: #fff;
    cursor: pointer;
    text-decoration: none;
  }

  .bottom {
    position: relative;
    z-index: 1;
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
    padding: var(--s-4);
  }

  .bar-name {
    text-align: center;
    font-weight: 600;
    overflow-wrap: anywhere;
    max-width: 460px;
  }

  .bar-left {
    display: flex;
    align-items: center;
    justify-self: start;
  }

  .bar-right {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: var(--s-2);
  }

  .act {
    min-width: 44px;
    min-height: 44px;
    width: 44px;
    height: 44px;
    display: grid;
    place-items: center;
    background: none;
    border: 0;
    color: rgba(255, 255, 255, 0.75);
    border-radius: 50%;
    cursor: pointer;
    text-decoration: none;
  }

  .act[aria-pressed="true"] {
    background: rgba(255, 255, 255, 0.15);
    border-radius: var(--r-md);
  }

  .act.disabled {
    opacity: 0.4;
    pointer-events: none;
  }

  .act:hover,
  .act:focus-visible {
    color: #fff;
    background: rgba(255, 255, 255, 0.12);
  }

  .act.danger:hover,
  .act.danger:focus-visible {
    color: var(--danger-hot);
  }

  .bar-left :global(button) {
    min-width: 44px;
    min-height: 44px;
  }

  /* phone: matches PHONE_MAX = 720 in item/panelState.ts (innerWidth < 720) */
  @media (max-width: 719.98px) {
    .top, .bottom { padding-inline: var(--s-4); }
    .bottom { grid-template-columns: 1fr auto; grid-template-areas: "name name" "left right"; row-gap: var(--s-2); }
    .bar-name { grid-area: name; justify-self: center; max-width: 100%; }
    .bar-left { grid-area: left; }
    .bar-right { grid-area: right; }
    .nav { width: 44px; height: 44px; background: rgba(0, 0, 0, 0.35); border-radius: 50%; opacity: 0.8; }
    .nav-prev { left: 8px; }
    .nav-next { right: 8px; }
  }

  button:focus-visible {
    outline: 2px solid #fff;
    outline-offset: 2px;
  }
</style>
