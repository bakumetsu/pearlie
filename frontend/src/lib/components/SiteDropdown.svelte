<script lang="ts">
  import { tick } from "svelte";
  import { Popover } from "bits-ui";
  import type { SiteId } from "../query";
  import { SITE_ORDER, orderedSites, moveSite, toggleSiteIn } from "../query";
  import Icon from "./Icon.svelte";

  let {
    sites,
    onsites,
    hidden = [],
    order,
    onreorder,
    ontap,
    names = true,
    all,
    onall,
    phone = false,
  }: {
    sites: SiteId[];
    onsites: (s: SiteId[]) => void;
    hidden?: readonly string[];
    order?: readonly string[];
    onreorder?: (order: SiteId[]) => void;
    ontap?: (id: SiteId) => void;
    names?: boolean;
    /** The All row (merged row): present when this is set; true = ticked. */
    all?: boolean;
    onall?: () => void;
    /** Portrait phone: the bar is pinned at the bottom, so the menu opens upward. */
    phone?: boolean;
  } = $props();

  const PILL =
    "inline-flex h-11 flex-none items-center gap-2 rounded-pill border border-border bg-card pl-2 pr-3 text-[14px] whitespace-nowrap select-none " +
    "text-foreground! hover:bg-border aria-expanded:border-primary aria-expanded:bg-accent aria-expanded:text-primary! " +
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring [-webkit-touch-callout:none]";
  const ROW =
    "flex h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-[14px] select-none hover:bg-muted focus-visible:bg-muted " +
    "focus-visible:outline-2 focus-visible:outline-ring [-webkit-touch-callout:none]";
  const ICON_BOX = "inline-grid size-6 flex-none place-items-center overflow-hidden rounded-md bg-muted text-[11px] font-bold";
  const CHECK = "grid size-5 flex-none place-items-center rounded-[5px] border-2 border-muted-foreground text-transparent";

  const MOVE_PX = 6;
  const HOLD_MS = 400;

  let open = $state(false);
  // Sites whose icon failed to load keep the letter mark.
  let broken = $state<Record<string, boolean>>({});
  // While a row is dragged the menu shows the order it would get; it is saved once, on release.
  let preview = $state<SiteId[] | null>(null);
  let dragId = $state<SiteId | null>(null);
  const full = $derived(preview ?? orderedSites(order));
  const shown = $derived(full.map((id) => SITE_ORDER.find((s) => s.id === id)!).filter((s) => !hidden.includes(s.id)));
  const ticked = $derived(shown.filter((s) => sites.includes(s.id)));
  const isAll = $derived(all === true);

  const label = $derived(isAll ? "All" : ticked.length === 0 ? "No site" : ticked.length === 1 ? ticked[0].label : `${ticked.length} sites`);
  const ariaLabel = $derived(isAll ? "Sites: All" : ticked.length === 0 ? "Sites: none" : `Sites: ${ticked.map((s) => s.label).join(", ")}`);

  let menu: HTMLDivElement | undefined;
  let swallowClick = false;

  function rows(): HTMLElement[] {
    return Array.from(menu?.querySelectorAll<HTMLElement>('[role="menuitemcheckbox"]') ?? []);
  }

  function rowAt(y: number): SiteId | null {
    let best: SiteId | null = null;
    let gap = Infinity;
    for (const el of menu?.querySelectorAll<HTMLElement>("[data-site]") ?? []) {
      const r = el.getBoundingClientRect();
      const d = y >= r.top && y <= r.bottom ? 0 : Math.min(Math.abs(y - r.top), Math.abs(y - r.bottom));
      if (d < gap) {
        gap = d;
        best = el.dataset.site as SiteId;
      }
    }
    return best;
  }

  function startDrag(e: PointerEvent, id: SiteId): void {
    if (!onreorder || (e.pointerType === "mouse" && e.button !== 0)) return;
    const touch = e.pointerType !== "mouse";
    const x0 = e.clientX;
    const y0 = e.clientY;
    let active = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const stopScroll = (ev: TouchEvent) => {
      if (active) ev.preventDefault();
    };
    const begin = () => {
      active = true;
      dragId = id;
      preview = orderedSites(order);
    };
    const move = (ev: PointerEvent) => {
      if (!active) {
        if (Math.hypot(ev.clientX - x0, ev.clientY - y0) < MOVE_PX) return;
        // A touch that moves before the hold is a scroll, not a drag.
        if (touch) return cancel();
        begin();
      }
      const over = rowAt(ev.clientY);
      if (over && preview && over !== dragId) {
        const next = moveSite(preview, id, over);
        if (next.join() !== preview.join()) preview = next;
      }
    };
    const finish = () => {
      const result = preview;
      const changed = active && result !== null && result.join() !== orderedSites(order).join();
      // The click that ends a drag lands right after pointerup; if none lands, do not eat the next one.
      if (active) {
        swallowClick = true;
        setTimeout(() => (swallowClick = false), 0);
      }
      cancel();
      if (changed && result) onreorder?.(result);
    };
    const cancel = () => {
      if (timer !== null) clearTimeout(timer);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", finish);
      window.removeEventListener("pointercancel", finish);
      menu?.removeEventListener("touchmove", stopScroll);
      preview = null;
      dragId = null;
    };

    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", finish);
    window.addEventListener("pointercancel", finish);
    menu?.addEventListener("touchmove", stopScroll, { passive: false });
    if (touch) timer = setTimeout(begin, HOLD_MS);
  }

  function pick(id: SiteId): void {
    if (swallowClick) {
      swallowClick = false;
      return;
    }
    ontap?.(id);
    onsites(toggleSiteIn(sites, id));
  }

  function pickAll(): void {
    // All cannot be unticked; ticking a site does that.
    if (isAll) return;
    onall?.();
  }

  async function onkeydown(e: KeyboardEvent, id?: SiteId): Promise<void> {
    const list = rows();
    const at = list.indexOf(e.currentTarget as HTMLElement);
    if (e.key === "Tab") {
      open = false;
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (e.altKey) {
        if (!id || !onreorder) return;
        const visible = shown.map((s) => s.id);
        const target = visible[visible.indexOf(id) + (e.key === "ArrowUp" ? -1 : 1)];
        if (!target) return;
        onreorder(moveSite(orderedSites(order), id, target));
        await tick();
        menu?.querySelector<HTMLElement>(`[data-site="${id}"]`)?.focus();
        return;
      }
      list[at + (e.key === "ArrowUp" ? -1 : 1)]?.focus();
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      list[e.key === "Home" ? 0 : list.length - 1]?.focus();
    } else if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      if (id) pick(id);
      else pickAll();
    }
  }

  function focusFirst(e: Event): void {
    e.preventDefault();
    const list = rows();
    (list.find((r) => r.getAttribute("aria-checked") === "true") ?? list[0])?.focus();
  }
</script>

{#snippet siteIcon(id: SiteId, text: string)}
  <span class={ICON_BOX} aria-hidden="true">
    {#if broken[id]}
      {text[0]}
    {:else}
      <img data-sfw-shown="1" src={`/api/site-icons/${id}`} alt="" width="24" height="24" class="size-6 object-contain" onerror={() => (broken[id] = true)} />
    {/if}
  </span>
{/snippet}

{#snippet box(on: boolean)}
  <span class={CHECK + (on ? " border-primary bg-primary text-primary-foreground" : "")} aria-hidden="true">
    {#if on}<span class="grid [&_svg]:stroke-[3.5]"><Icon name="check" size={14} /></span>{/if}
  </span>
{/snippet}

<Popover.Root bind:open>
  <Popover.Trigger>
    {#snippet child({ props })}
      <button {...props} class={PILL + (ticked.length > 1 && !isAll ? "" : " @max-[479px]:max-w-[72px]")} type="button" aria-label={ariaLabel} aria-haspopup="menu" data-sites-pill="1">
      {#if isAll}
        <span class={ICON_BOX} aria-hidden="true"><Icon name="layers" size={16} /></span>
      {:else if ticked.length === 0}
        <span class="inline-grid size-6 flex-none rounded-md border-2 border-dashed border-muted-foreground" data-empty-icon="1" aria-hidden="true"></span>
      {:else if ticked.length === 1}
        {@render siteIcon(ticked[0].id, ticked[0].label)}
      {:else}
        <span class="inline-flex" data-stack="1" aria-hidden="true">
          {#each ticked.slice(0, 3) as s, i (s.id)}
            <span class={"rounded-md ring-2 ring-card " + (i > 0 ? "-ml-2" : "")}>{@render siteIcon(s.id, s.label)}</span>
          {/each}
        </span>
      {/if}
      {#if ticked.length > 1 && !isAll}
        <b
          data-count="1"
          class={"grid h-[18px] min-w-[18px] place-items-center rounded-full bg-primary px-1.5 text-[11px] font-semibold text-primary-foreground " + (names ? "@min-[900px]:hidden" : "")}
          aria-hidden="true">{ticked.length}</b
        >
      {/if}
      {#if isAll || ticked.length === 0 ? true : names}
        <span class={"@max-[479px]:hidden " + (ticked.length > 1 && !isAll ? "hidden @min-[900px]:inline" : "")} data-label="1">{label}</span>
      {/if}
      <span class="text-muted-foreground" aria-hidden="true"><Icon name="chevron-down" size={16} /></span>
      </button>
    {/snippet}
  </Popover.Trigger>
  <Popover.Content
    side={phone ? "top" : "bottom"}
    sideOffset={6}
    align="start"
    collisionPadding={8}
    trapFocus={false}
    onOpenAutoFocus={focusFirst}
    class="z-30 max-h-[min(60dvh,360px)] min-w-[248px] max-w-[calc(100vw-16px)] overflow-y-auto rounded-xl border border-border bg-card p-1 text-foreground shadow-[var(--shadow-float)] motion-safe:data-[state=open]:animate-in motion-safe:data-[state=open]:fade-in-0"
  >
    <div role="menu" aria-label="Sites" bind:this={menu}>
      {#if all !== undefined}
        <div class={ROW + " cursor-pointer"} role="menuitemcheckbox" tabindex="-1" data-all="1" aria-checked={isAll} aria-disabled={isAll ? "true" : undefined} onclick={pickAll} onkeydown={(e) => onkeydown(e)}>
          {@render box(isAll)}
          <span class={ICON_BOX} aria-hidden="true"><Icon name="layers" size={16} /></span>
          <span class="flex-1">All</span>
        </div>
        <hr class="mx-2 my-1 border-border" />
      {/if}
      {#each shown as s (s.id)}
        {@const on = sites.includes(s.id)}
        <div
          class={ROW + " cursor-pointer" + (dragId === s.id ? " cursor-grabbing bg-muted opacity-80" : "")}
          role="menuitemcheckbox"
          tabindex="-1"
          data-site={s.id}
          title={onreorder ? `${s.label} (drag to reorder, Alt+arrows)` : s.label}
          aria-checked={on}
          aria-keyshortcuts={onreorder ? "Alt+ArrowUp Alt+ArrowDown" : undefined}
          onpointerdown={(e) => startDrag(e, s.id)}
          onclick={() => pick(s.id)}
          onkeydown={(e) => onkeydown(e, s.id)}
          oncontextmenu={(e) => dragId !== null && e.preventDefault()}
        >
          {@render box(on)}
          {@render siteIcon(s.id, s.label)}
          <span class="flex-1">{s.label}</span>
          {#if onreorder}<span class="text-[16px] tracking-[-2px] text-muted-foreground" aria-hidden="true">⠿</span>{/if}
        </div>
      {/each}
    </div>
  </Popover.Content>
</Popover.Root>
