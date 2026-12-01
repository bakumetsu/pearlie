<script module lang="ts">
  export type Dest = { kind: "oneshot" } | { kind: "series"; series_id: string; title: string } | { kind: "trash" };
</script>

<script lang="ts">
  import Dialog from "../ui/Dialog.svelte";
  import Icon from "../components/Icon.svelte";
  import { getApi } from "../api/client";
  import type { MoveTargets } from "../api/client";

  let {
    open = $bindable(false),
    seriesId,
    seriesTitle,
    bookIds,
    all = false,
    onpick,
  }: {
    open?: boolean;
    seriesId: string;
    seriesTitle: string;
    bookIds: string[];
    all?: boolean;
    onpick: (dest: Dest) => void;
  } = $props();

  const api = getApi();
  let targets = $state<MoveTargets | null>(null);
  let failed = $state(false);
  let expanded = $state(false);
  let q = $state("");
  let searchEl = $state<HTMLInputElement>();
  let seq = 0;

  const n = $derived(bookIds.length);
  const oneshotsOk = $derived(targets?.oneshots.available ?? false);
  const list = $derived(targets?.series ?? []);

  // Small label above a row: "Suggested" for ranked matches, then "Other series" ("Any series" when nothing matched).
  function labelAt(i: number): string {
    if (!targets?.suggested) return "";
    const m = list[i].matched;
    const prev = i > 0 ? list[i - 1].matched : null;
    if (m === prev) return "";
    if (m) return "Suggested";
    return list.every((t) => !t.matched) ? "Any series" : "Other series";
  }

  async function load(text: string): Promise<void> {
    const mine = ++seq;
    try {
      const r = await api.moveTargets(seriesId, { q: text.trim(), limit: 30, bookIds });
      if (mine === seq) {
        targets = r;
        failed = false;
      }
    } catch {
      if (mine === seq) failed = true;
    }
  }

  // Fresh state on every open; the empty query also tells whether Oneshots is available.
  $effect(() => {
    if (!open) return;
    expanded = false;
    q = "";
    targets = null;
    void load("");
  });

  // Typing replaces the suggestions with the title search.
  let timer: ReturnType<typeof setTimeout> | undefined;
  function oninput(): void {
    clearTimeout(timer);
    timer = setTimeout(() => void load(q), 200);
  }
  $effect(() => () => clearTimeout(timer));

  function expand(): void {
    expanded = !expanded;
    if (expanded) queueMicrotask(() => searchEl?.focus());
  }

  function pick(d: Dest): void {
    open = false;
    onpick(d);
  }
</script>

<Dialog
  bind:open
  title={`Remove ${n} ${n === 1 ? "book" : "books"} from ${seriesTitle}`}
  class="max-sm:bottom-0 max-sm:top-auto max-sm:w-full max-sm:max-w-none max-sm:translate-y-0 max-sm:rounded-b-none"
>
  {#if all}<p class="note" role="note">All books leave this series. It disappears after the rescan.</p>{/if}
  <div class="opts">
    <button class="opt" type="button" disabled={!oneshotsOk} onclick={() => pick({ kind: "oneshot" })}>
      <Icon name="book" size={20} />
      <span class="lb">Oneshots{#if targets && !oneshotsOk}<small>Set a oneshots folder in Stump</small>{/if}</span>
    </button>
    <button class="opt" type="button" aria-expanded={expanded} onclick={expand}>
      <Icon name="layers" size={20} />
      <span class="lb">Another series...</span>
      <Icon name={expanded ? "chevron-up" : "chevron-down"} size={18} />
    </button>
    {#if expanded}
      <div class="find">
        <input bind:this={searchEl} type="search" class="q" placeholder="Search series" aria-label="Search series" bind:value={q} {oninput} />
        {#if failed}<p class="note err" role="alert">Could not load series. Try again.</p>{/if}
        <ul class="sl">
          {#each list as t, i (t.id)}
            {#if labelAt(i)}<li class="lab" role="presentation">{labelAt(i)}</li>{/if}
            <li>
              <button class="srow" type="button" onclick={() => pick({ kind: "series", series_id: t.id, title: t.title })}>
                {#if t.thumb_url}<img src={t.thumb_url} alt="" width="36" height="52" loading="lazy" />{:else}<span class="ph"></span>{/if}
                <span class="st">{t.title}</span>
                <span class="sc">{t.book_count}</span>
              </button>
            </li>
          {:else}
            {#if targets}<li class="none">No series found</li>{/if}
          {/each}
        </ul>
      </div>
    {/if}
    <button class="opt danger" type="button" onclick={() => pick({ kind: "trash" })}>
      <Icon name="trash" size={20} />
      <span class="lb">Trash</span>
    </button>
  </div>
  <button class="cancel" type="button" onclick={() => (open = false)}>Cancel</button>
</Dialog>

<style>
  .opts { display: flex; flex-direction: column; gap: 8px; }
  .opt { display: flex; align-items: center; gap: 12px; min-height: 56px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 12px; background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .opt:hover:not(:disabled) { background: var(--muted); }
  .opt:disabled { opacity: .5; cursor: default; }
  .opt:focus-visible, .srow:focus-visible, .cancel:focus-visible { outline: 2px solid var(--ring); outline-offset: 2px; }
  .opt.danger { color: var(--destructive, #e5484d); }
  .lb { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .lb small { font-size: 12px; color: var(--muted-foreground); }
  .find { display: flex; flex-direction: column; gap: 8px; }
  .q { min-height: 44px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: 10px; background: transparent; color: inherit; font: inherit; }
  .sl { list-style: none; margin: 0; padding: 0; max-height: 40vh; overflow-y: auto; display: flex; flex-direction: column; gap: 2px; }
  .srow { display: flex; align-items: center; gap: 12px; width: 100%; min-height: 56px; padding: 2px 8px; border: 0; border-radius: 8px; background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .srow:hover { background: var(--muted); }
  .srow img, .ph { width: 36px; height: 52px; object-fit: cover; border-radius: 4px; background: var(--card); flex: none; }
  .st { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .sc { font-size: 12px; color: var(--muted-foreground); }
  .lab { margin: 4px 0 0; font-size: 12px; color: var(--muted-foreground); }
  .none { padding: 12px 8px; font-size: 14px; color: var(--muted-foreground); }
  .note { margin: 0 0 8px; font-size: 14px; color: var(--muted-foreground); }
  .note.err { color: var(--destructive, #e5484d); }
  .cancel { margin-top: 12px; width: 100%; min-height: 44px; border: 0; border-radius: 10px; background: transparent; color: inherit; font: inherit; cursor: pointer; }
  .cancel:hover { background: var(--muted); }
</style>
