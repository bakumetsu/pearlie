<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { getApi } from "../lib/api/client";
  import { getRouter } from "../lib/ctx";

  import { createRules, setLeaveGuard } from "../lib/stores/rules.svelte";
  import { toasts } from "../lib/stores/toasts.svelte";
  import Icon from "../lib/components/Icon.svelte";
  import type { ListKey } from "../lib/rules/draft";
  import { shellEnabled } from "../lib/shell/nav";
  import Button from "../lib/ui/Button.svelte";
  import IconButton from "../lib/ui/IconButton.svelte";
  import Input from "../lib/ui/Input.svelte";
  import Select from "../lib/ui/Select.svelte";
  import Card from "../lib/ui/Card.svelte";
  import Badge from "../lib/ui/Badge.svelte";
  import Skeleton from "../lib/ui/Skeleton.svelte";
  import EmptyState from "../lib/ui/EmptyState.svelte";

  // Flag on (VITE_UI_SHELL): D-07 look. Flag off: today's markup, untouched.
  const shell = shellEnabled();


  const router = getRouter();
  const rules = createRules(getApi());

  const TARGETS = ["stash_tag", "comicinfo:Tags", "comicinfo:Genre", "comicinfo:Writer", "comicinfo:Series"] as const;

  const SECTIONS: { key: ListKey; title: string; hint: string }[] = [
    { key: "reject", title: "Reject", hint: "Posts with these tags are hidden and never saved. Add several at once, separated by spaces or commas." },
    { key: "warn", title: "Warn", hint: "Posts with these tags are shown with a warning. Add several at once, separated by spaces or commas." },
    { key: "require", title: "Require", hint: "Optional. When set, a post must carry at least one of these tags. Add several at once, separated by spaces or commas." },
  ];

  let inputs = $state<Record<string, string>>({ reject: "", warn: "", require: "" });
  let mapPattern = $state("");
  let mapTarget = $state<typeof TARGETS[number]>("stash_tag");
  let testerText = $state("");
  let baseOpen = $state(false);
  let importError = $state<string | null>(null);
  let leaveTo = $state<string | null>(null);

  let h1: HTMLHeadingElement | undefined = $state();
  let fileInput: HTMLInputElement | undefined = $state();
  let stayBtn: HTMLButtonElement | undefined = $state();
  let stayWrap: HTMLElement | undefined = $state();

  onMount(() => {
    h1?.focus();
    rules.load();
  });

  onDestroy(() => {
    rules.destroy();
  });

  function add(key: ListKey) {
    rules.addTo(key, inputs[key]);
    inputs[key] = "";
  }

  function addMapRow() {
    rules.addMap(mapPattern, mapTarget);
    mapPattern = "";
  }

  function doExport() {
    const text = rules.exportText();
    if (!text) return;
    const blob = new Blob([text], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "pearlie-rules.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  function onFile() {
    const file = fileInput?.files?.[0];
    if (!file) return;
    file
      .text()
      .then((text) => {
        const prev = rules.snapshot();
        const result = rules.importText(text);
        importError = result.ok ? null : result.error;
        if (result.ok && prev) {
          toasts.push({
            kind: "undo",
            message: "Rules imported",
            actionLabel: "Undo",
            onAction: () => rules.restore(prev),
          });
        }
      })
      .catch(() => {
        importError = "Could not read the file.";
      })
      .finally(() => {
        if (fileInput) fileInput.value = "";
      });
  }

  // Unsaved-leave guard: intercept internal navigation clicks
  $effect(() => {
    if (!rules.dirty) return;
    const handler = (e: MouseEvent) => {
      const el = e.target as HTMLElement;
      const anchor = el.closest("a[href]") as HTMLAnchorElement | null;
      if (anchor) {
        const href = anchor.getAttribute("href") ?? "";
        if (
          href.startsWith("/") &&
          anchor.getAttribute("target") !== "_blank" &&
          !e.metaKey &&
          !e.ctrlKey &&
          !e.shiftKey &&
          !e.altKey
        ) {
          e.preventDefault();
          e.stopPropagation();
          leaveTo = href;
        }
      }
    };
    document.addEventListener("click", handler, true);
    return () => document.removeEventListener("click", handler, true);
  });

  // beforeunload guard
  $effect(() => {
    if (!rules.dirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  });

  // Register shared leave guard while dirty
  $effect(() => {
    if (!rules.dirty) return;
    const g = (to: string) => {
      leaveTo = to;
      return true;
    };
    setLeaveGuard(g);
    return () => setLeaveGuard(null);
  });

  // Intercept popstate while dirty (capture phase, before router bubble)
  $effect(() => {
    if (!rules.dirty) return;
    const rulesUrl = location.pathname + location.search;
    const h = (e: PopStateEvent) => {
      e.stopImmediatePropagation();
      const target = location.pathname + location.search;
      history.pushState(history.state, "", rulesUrl);
      leaveTo = target;
    };
    window.addEventListener("popstate", h, true);
    return () => window.removeEventListener("popstate", h, true);
  });

  // Focus stay button when leave prompt appears
  $effect(() => {
    if (leaveTo !== null) {
      (stayBtn ?? stayWrap?.querySelector("button"))?.focus();
    }
  });

  function doDiscard() {
    const prev = rules.snapshot();
    rules.discard();
    if (prev) {
      toasts.push({
        kind: "undo",
        message: "Changes discarded",
        actionLabel: "Undo",
        onAction: () => rules.restore(prev),
      });
    }
  }

  function confirmLeave() {
    const to = leaveTo;
    leaveTo = null;
    rules.discard();
    if (to) router.navigate(to);
  }

  function decisionLabel(d: string): string {
    if (d === "allow") return "Allowed";
    if (d === "warn") return "Warning";
    if (d === "reject") return "Rejected";
    if (d === "require_missing") return "Missing a required tag";
    return d;
  }
</script>

{#if shell}
  <div class="flex min-w-0 flex-col gap-4 pb-6">
    <h1 tabindex="-1" bind:this={h1} class="sr-only outline-none">Rules</h1>

    {#if rules.status === "loading"}
      <Skeleton class="h-24 rounded-[10px]" />
      <Skeleton class="h-24 rounded-[10px]" />
      <Skeleton class="h-24 rounded-[10px]" />
    {:else if rules.status === "error"}
      <EmptyState title="Could not load the rules.">
        {#snippet action()}
          <Button variant="default" onclick={() => rules.load()}>Retry</Button>
        {/snippet}
      </EmptyState>
    {:else if rules.draft !== null}
      {#each SECTIONS as sec (sec.key)}
        <Card title={sec.title} description={sec.hint} class="pb-3">
          {#if rules.draft[sec.key].length > 0}
            <ul class="m-0 mt-3 flex list-none flex-wrap gap-2 p-0">
              {#each rules.draft[sec.key] as tag (tag)}
                <li class="inline-flex h-8 items-center gap-1 rounded-pill bg-accent pl-3 pr-1 text-[13px] text-accent-foreground">
                  {tag}
                  <button
                    type="button"
                    aria-label="Remove {tag}"
                    class="relative inline-grid size-7! min-h-7! min-w-7! place-items-center rounded-full p-0 text-inherit! after:absolute after:-inset-2 after:content-[''] hover:bg-border focus-visible:outline-2 focus-visible:outline-ring"
                    onclick={() => rules.removeFrom(sec.key, tag)}
                  >
                    <Icon name="x" size={14} />
                  </button>
                </li>
              {/each}
            </ul>
          {/if}
          <form class="mt-3 flex max-w-[var(--measure)] items-center gap-2" onsubmit={(e) => { e.preventDefault(); add(sec.key); }}>
            <Input type="text" aria-label="Add to {sec.title}" placeholder="Add tags" bind:value={inputs[sec.key]} class="flex-1" />
            <IconButton type="submit" icon="plus" iconSize={18} variant="outline" label="Add" />
          </form>
        </Card>
      {/each}

      <Card title="Tag mapping" class="pb-3">
        {#if rules.draft.mapping.length > 0}
          <ul class="m-0 mt-3 flex list-none flex-col gap-2 p-0">
            {#each rules.draft.mapping as m, i (i)}
              <li class="grid w-full max-w-[var(--measure)] grid-cols-[1fr_auto] items-center gap-2 sm:grid-cols-[1fr_auto_auto_auto]">
                <span class="min-w-0 break-words text-sm">{m.pattern}</span>
                <span class="hidden text-muted-foreground sm:inline-flex"><Icon name="arrow-right" size={16} /></span>
                <Select
                  aria-label="Target for {m.pattern}"
                  value={m.to}
                  onchange={(e) => rules.setMapTarget(i, e.currentTarget.value as typeof TARGETS[number])}
                  class="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto"
                >
                  {#each TARGETS as t (t)}
                    <option value={t}>{t}</option>
                  {/each}
                </Select>
                <IconButton icon="x" iconSize={16} variant="ghost" label="Remove mapping {m.pattern}" onclick={() => rules.removeMap(i)} class="col-start-2 row-start-1 sm:col-start-auto sm:row-start-auto" />
              </li>
            {/each}
          </ul>
        {/if}
        <form class="mt-3 flex max-w-[var(--measure)] flex-wrap items-center gap-2" onsubmit={(e) => { e.preventDefault(); addMapRow(); }}>
          <Input type="text" aria-label="Mapping pattern" placeholder="Pattern" bind:value={mapPattern} class="min-w-32 flex-1" />
          <Select aria-label="Mapping target" bind:value={mapTarget} class="min-w-0 flex-1">
            {#each TARGETS as t (t)}
              <option value={t}>{t}</option>
            {/each}
          </Select>
          <IconButton type="submit" icon="plus" iconSize={18} variant="outline" label="Add mapping" />
        </form>
      </Card>

      <Card class="py-3">
        <Button variant="ghost" class="w-full justify-between" aria-expanded={baseOpen} onclick={() => (baseOpen = !baseOpen)}>
          Base list ({rules.body?.base_list?.tags?.length ?? 0})
          {#if baseOpen}<Icon name="chevron-down" size={16} />{:else}<Icon name="chevron-right" size={16} />{/if}
        </Button>
        {#if baseOpen}
          <ul class="m-0 mt-2 flex list-none flex-wrap gap-2 p-0">
            {#each rules.body?.base_list?.tags ?? [] as tag (tag)}
              <li class="inline-flex h-8 items-center rounded-pill border border-border px-3 text-[13px] text-muted-foreground">{tag}</li>
            {/each}
          </ul>
          <p class="mt-2 text-xs text-muted-foreground">Read-only</p>
        {/if}
      </Card>

      <Card title="Tester" class="pb-3">
        <Input
          type="text"
          class="mt-3 max-w-[var(--measure)]"
          aria-label="Test tags"
          placeholder="Type tags to test"
          value={testerText}
          oninput={(e) => {
            testerText = (e.currentTarget as HTMLInputElement).value;
            rules.setTesterTags(testerText.split(/[\s,]+/).filter(Boolean));
          }}
        />
        {#if rules.tester.result}
          <p class="mt-3 flex flex-wrap items-center gap-2 text-sm" role="status">
            <Badge variant={rules.tester.result.decision === "allow" ? "ok" : rules.tester.result.decision === "reject" || rules.tester.result.decision === "require_missing" ? "danger" : "accent"}>{decisionLabel(rules.tester.result.decision)}</Badge>
            <span class="text-muted-foreground">{rules.tester.result.layer ? "layer: " + rules.tester.result.layer : ""}</span>
            <span class="text-muted-foreground">{rules.tester.result.rule ? "rule: " + rules.tester.result.rule : ""}</span>
          </p>
        {/if}
      </Card>

      <Card class="py-3">
        <div class="flex items-center gap-2">
          <Button variant="outline" onclick={() => fileInput?.click()}>
            <Icon name="upload" size={16} />
            Import
          </Button>
          <Button variant="outline" onclick={doExport}>
            <Icon name="download" size={16} />
            Export
          </Button>
        </div>
        {#if importError}
          <div class="mt-3 flex items-center gap-2 rounded-md bg-destructive/15 px-3 py-2 text-[13px] text-destructive" role="alert">
            <Icon name="alert" size={16} />
            <span>{importError}</span>
          </div>
        {/if}
        <input type="file" accept="application/json,.json" bind:this={fileInput} onchange={onFile} style="display:none" />
      </Card>

      {#if leaveTo !== null}
        <div class="sticky bottom-[72px] z-[5] flex flex-wrap items-center justify-between gap-3 rounded-lg border border-input bg-card px-4 py-3 shadow-[var(--shadow-float)] lg:bottom-4" role="alertdialog" aria-label="Leave this page?">
          <span class="text-sm">Discard your unsaved changes and leave?</span>
          <div class="flex items-center gap-2" bind:this={stayWrap}>
            <Button variant="outline" onclick={() => (leaveTo = null)}>Stay</Button>
            <Button variant="default" onclick={confirmLeave}>Leave</Button>
          </div>
        </div>
      {:else if rules.dirty}
        <div class="sticky bottom-[72px] z-[5] flex flex-wrap items-center justify-between gap-3 rounded-lg border border-input bg-card px-4 py-3 shadow-[var(--shadow-float)] lg:bottom-4" role="region" aria-label="Unsaved changes">
          <span class="min-w-0 text-sm">Unsaved changes: {rules.summary}</span>
          <div class="flex flex-wrap items-center gap-2">
            <Button variant="outline" onclick={doDiscard}>Discard</Button>
            {#if rules.conflict}
              <span class="text-sm">Rules changed elsewhere.</span>
              <Button variant="outline" onclick={() => rules.reload()}>Reload</Button>
            {:else}
              <Button variant="default" disabled={rules.saving} onclick={() => rules.save()}>Save</Button>
            {/if}
          </div>
        </div>
      {/if}
    {/if}
  </div>
{:else}
<div class="content">
  <h1 tabindex="-1" bind:this={h1}>Rules</h1>

  {#if rules.status === "loading"}
    <div class="skel"></div>
    <div class="skel"></div>
    <div class="skel"></div>
  {:else if rules.status === "error"}
    <p>Could not load the rules.</p>
    <button class="btn" onclick={() => rules.load()}>Retry</button>
  {:else if rules.draft !== null}
    {#each SECTIONS as sec (sec.key)}
      <section class="card">
        <h2>{sec.title}</h2>
        <p class="hint">{sec.hint}</p>
        <ul class="chips">
          {#each rules.draft[sec.key] as tag (tag)}
            <li class="tagchip">
              {tag}
              <button type="button" aria-label="Remove {tag}" onclick={() => rules.removeFrom(sec.key, tag)}>
                <Icon name="x" size={14} />
              </button>
            </li>
          {/each}
        </ul>
        <form class="addrow" onsubmit={(e) => { e.preventDefault(); add(sec.key); }}>
          <input type="text" aria-label="Add to {sec.title}" placeholder="Add tags" bind:value={inputs[sec.key]} />
          <button class="btn icon" type="submit" aria-label="Add">
            <Icon name="plus" size={18} />
          </button>
        </form>
      </section>
    {/each}

    <!-- Tag mapping -->
    <section class="card">
      <h2>Tag mapping</h2>
      <ul class="chips">
        {#each rules.draft.mapping as m, i (i)}
          <li class="maprow">
            <span class="pattern">{m.pattern}</span>
            <Icon name="arrow-right" size={16} />
            <select
              aria-label="Target for {m.pattern}"
              value={m.to}
              onchange={(e) => rules.setMapTarget(i, e.currentTarget.value as typeof TARGETS[number])}
            >
              {#each TARGETS as t (t)}
                <option value={t}>{t}</option>
              {/each}
            </select>
            <button class="btn icon" aria-label="Remove mapping {m.pattern}" onclick={() => rules.removeMap(i)}>
              <Icon name="x" size={16} />
            </button>
          </li>
        {/each}
      </ul>
      <form class="addrow" onsubmit={(e) => { e.preventDefault(); addMapRow(); }}>
        <input type="text" aria-label="Mapping pattern" placeholder="Pattern" bind:value={mapPattern} />
        <select aria-label="Mapping target" bind:value={mapTarget}>
          {#each TARGETS as t (t)}
            <option value={t}>{t}</option>
          {/each}
        </select>
        <button class="btn icon" type="submit" aria-label="Add mapping">
          <Icon name="plus" size={18} />
        </button>
      </form>
    </section>

    <!-- Base list -->
    <section class="card">
      <button type="button" aria-expanded={baseOpen} onclick={() => (baseOpen = !baseOpen)} class="btn basetoggle">
        Base list ({rules.body?.base_list?.tags?.length ?? 0})
        {#if baseOpen}<Icon name="chevron-down" size={16} />{:else}<Icon name="chevron-right" size={16} />{/if}
      </button>
      {#if baseOpen}
        <ul class="chips">
          {#each rules.body?.base_list?.tags ?? [] as tag (tag)}
            <li class="tagchip readonly">{tag}</li>
          {/each}
        </ul>
        <p class="hint">Read-only</p>
      {/if}
    </section>

    <!-- Tester -->
    <section class="card">
      <h2>Tester</h2>
      <input
        type="text"
        aria-label="Test tags"
        placeholder="Type tags to test"
        value={testerText}
        oninput={(e) => {
          testerText = (e.currentTarget as HTMLInputElement).value;
          rules.setTesterTags(testerText.split(/[\s,]+/).filter(Boolean));
        }}
      />
      {#if rules.tester.result}
        <p class="testres" role="status">
          <span class="chip {rules.tester.result.decision}">{decisionLabel(rules.tester.result.decision)}</span>
          {rules.tester.result.layer ? "layer: " + rules.tester.result.layer : ""}
          {rules.tester.result.rule ? "rule: " + rules.tester.result.rule : ""}
        </p>
      {/if}
    </section>

    <!-- Import / Export -->
    <section class="card">
      <div class="addrow">
        <button class="btn" onclick={() => fileInput?.click()}>
          <Icon name="upload" size={16} />
          Import
        </button>
        <button class="btn" onclick={doExport}>
          <Icon name="download" size={16} />
          Export
        </button>
      </div>
      {#if importError}
        <p class="err" role="alert">{importError}</p>
      {/if}
      <input type="file" accept="application/json,.json" bind:this={fileInput} onchange={onFile} style="display:none" />
    </section>

    {#if leaveTo !== null}
      <div class="leave" role="alertdialog" aria-label="Leave this page?">
        <span>Discard your unsaved changes and leave?</span>
        <div class="addrow">
          <button class="btn" bind:this={stayBtn} onclick={() => (leaveTo = null)}>Stay</button>
          <button class="btn primary" onclick={confirmLeave}>Leave</button>
        </div>
      </div>
    {:else if rules.dirty}
      <div class="savebar" role="region" aria-label="Unsaved changes">
        <span>Unsaved changes: {rules.summary}</span>
        <button class="btn" onclick={doDiscard}>Discard</button>
        {#if rules.conflict}
          <span>Rules changed elsewhere.</span>
          <button class="btn" onclick={() => rules.reload()}>Reload</button>
        {:else}
          <button class="btn primary" disabled={rules.saving} onclick={() => rules.save()}>Save</button>
        {/if}
      </div>
    {/if}
  {/if}
</div>
{/if}

<style>
  .content {
    padding: var(--s-5) var(--gutter);
    min-width: 0;
    padding-bottom: 96px;
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
  }

  .skel {
    height: 96px;
    background: var(--surface);
    border-radius: var(--r-md);
  }

  .card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--r-md);
    padding: var(--s-4);
  }

  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: var(--s-2);
    list-style: none;
    padding: 0;
  }

  .tagchip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 4px 4px 4px 10px;
    border-radius: 999px;
    background: var(--accent-bg);
  }

  .tagchip button {
    width: 44px;
    height: 44px;
    margin: -8px -4px -8px 0;
    background: transparent;
    border: none;
    color: inherit;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  input,
  select {
    min-height: 44px;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--line-strong);
    border-radius: var(--r-sm);
    padding: 0 var(--s-3);
  }

  .btn {
    min-height: 44px;
    min-width: 44px;
    padding: 0 var(--s-4);
    background: transparent;
    color: var(--text);
    border: 1px solid var(--line-strong);
    border-radius: var(--r-sm);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    cursor: pointer;
  }

  .btn.primary {
    background: var(--accent);
    color: #0b1220;
    border-color: var(--accent);
  }

  .btn.icon {
    width: 44px;
    height: 44px;
    padding: 0;
  }

  .basetoggle {
    width: 100%;
    justify-content: space-between;
  }

  .addrow {
    display: flex;
    gap: var(--s-2);
    align-items: center;
    max-inline-size: var(--measure);
  }

  .addrow input,
  .addrow select {
    flex: 1;
  }

  .maprow {
    display: grid;
    grid-template-columns: 1fr auto auto auto;
    align-items: center;
    gap: var(--s-2);
    width: 100%;
    max-inline-size: var(--measure);
  }

  h1:focus-visible {
    outline: none;
  }

  .savebar,
  .leave {
    position: sticky;
    z-index: 5;
    bottom: var(--s-4);
    display: flex;
    align-items: center;
    gap: var(--s-3);
    justify-content: space-between;
    background: var(--surface);
    border: 1px solid var(--line-strong);
    border-radius: var(--r-md);
    padding: var(--s-3) var(--s-4);
    margin-top: var(--s-4);
  }

  .chip {
    display: inline-flex;
    gap: 4px;
    font-size: var(--t-12);
    padding: 2px 8px;
    border-radius: 999px;
  }

  .chip.ok,
  .chip.allow {
    background: var(--ok-bg);
    color: var(--ok-fg);
  }

  .chip.down,
  .chip.reject,
  .chip.require_missing {
    background: var(--danger-bg);
    color: var(--danger-fg);
  }

  .chip.warn {
    background: var(--progress);
    color: #1a1204;
  }

  .chip.neutral {
    background: var(--line);
    color: var(--muted);
  }

  :focus-visible {
    outline: 2px solid var(--accent);
  }

  .err {
    color: var(--danger-fg);
  }

  .hint {
    max-inline-size: var(--measure);
    color: var(--muted);
    font-size: var(--t-13);
  }
</style>
