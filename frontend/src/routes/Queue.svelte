<script lang="ts">
  import { onMount } from "svelte";
  import { getJobs, getRouter } from "../lib/ctx";
  import { linkClick } from "../lib/router";

  import Icon from "../lib/components/Icon.svelte";
  import { shellEnabled } from "../lib/shell/nav";
  import Button from "../lib/ui/Button.svelte";
  import IconButton from "../lib/ui/IconButton.svelte";
  import Badge from "../lib/ui/Badge.svelte";
  import SiteMark from "../lib/ui/SiteMark.svelte";
  import Skeleton from "../lib/ui/Skeleton.svelte";
  import EmptyState from "../lib/ui/EmptyState.svelte";
  import ListRow from "../lib/ui/ListRow.svelte";
  import {
    etaLabel,
    stateInfo,
    canRetry,
    canRemove,
    removeLabel,
    attentionText,
    needsFolderFix,
    routeFor,
  } from "../lib/jobs/group";
  import type { Job } from "../lib/jobs/group";



  function sourceText(job: Job): string {
    const post = job.post_id ? `#${job.post_id}` : "";
    return [job.source, post].filter(Boolean).join(" ");
  }

  const jobs = getJobs();
  const router = getRouter();

  // Flag on (VITE_UI_SHELL): D-07 look in a .ui-root wrapper. Flag off: today's markup, untouched.
  const shell = shellEnabled();

  let h1: HTMLHeadingElement;

  function badgeVariant(state: string): "accent" | "ok" | "danger" {
    if (state === "done") return "ok";
    if (state === "failed" || state === "needs_click") return "danger";
    return "accent";
  }

  onMount(() => {
    h1.focus();
    jobs.refresh();
  });
</script>

{#if shell}
  <div class="ui-root @container min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
    <div class="mx-auto flex w-full max-w-[960px] min-w-0 flex-col gap-4 px-4 py-4 lg:py-6">
      <h1 tabindex="-1" bind:this={h1} class="text-xl font-semibold outline-none max-lg:sr-only">Queue</h1>

      {#if jobs.offline}
        <div class="flex items-center gap-2 rounded-md bg-destructive/15 px-3 py-2 text-[13px] text-destructive" role="status"><Icon name="alert" size={16} /> Offline, retrying</div>
      {:else if jobs.error}
        <div class="flex items-center gap-2 rounded-md bg-destructive/15 px-3 py-2 text-[13px] text-destructive" role="status"><Icon name="alert" size={16} /> {jobs.error}</div>
      {/if}

      {#if !jobs.loaded}
        <Skeleton class="h-[76px] rounded-[10px]" />
        <Skeleton class="h-[76px] rounded-[10px]" />
        <Skeleton class="h-[76px] rounded-[10px]" />
      {:else if jobs.items.length === 0}
        <EmptyState title="The queue is empty" />
      {:else}
        {#if jobs.groups.active.length > 0}
          <section>
            <h2 class="flex min-h-11 items-center gap-2 text-base font-semibold">Active <span class="text-sm font-normal text-muted-foreground">{jobs.groups.active.length}</span></h2>
            <ul class="m-0 flex list-none flex-col gap-2 p-0">
              {#each jobs.groups.active as job (job.id)}
                {@render nrow(job)}
              {/each}
            </ul>
          </section>
        {/if}

        {#if jobs.groups.attention.length > 0}
          <section>
            <h2 class="flex min-h-11 items-center gap-2 text-base font-semibold">Needs attention <span class="text-sm font-normal text-muted-foreground">{jobs.groups.attention.length}</span></h2>
            <ul class="m-0 flex list-none flex-col gap-2 p-0">
              {#each jobs.groups.attention as job (job.id)}
                {@render nrow(job)}
              {/each}
            </ul>
          </section>
        {/if}

        {#if jobs.groups.done.length > 0}
          <section>
            <h2 class="flex min-h-11 items-center gap-2 text-base font-semibold">
              Done <span class="text-sm font-normal text-muted-foreground">{jobs.groups.done.length}</span>
              <Button variant="outline" class="ml-auto text-[13px]" onclick={() => jobs.clearFinished()}>
                <Icon name="trash" size={14} /> Clear finished
              </Button>
            </h2>
            <ul class="m-0 flex list-none flex-col gap-2 p-0">
              {#each jobs.groups.done as job (job.id)}
                {@render nrow(job)}
              {/each}
            </ul>
          </section>
        {/if}
      {/if}
    </div>
  </div>
{:else}
<div class="content">
  <h1 tabindex="-1" bind:this={h1}>Queue</h1>

  {#if jobs.offline}
    <div class="offline" role="status"><Icon name="alert" size={16} /> Offline, retrying</div>
  {:else if jobs.error}
    <div class="offline" role="status"><Icon name="alert" size={16} /> {jobs.error}</div>
  {/if}

  {#if !jobs.loaded}
    <div class="skel"></div>
    <div class="skel"></div>
    <div class="skel"></div>
  {:else if jobs.items.length === 0}
    <p class="empty">The queue is empty</p>
  {:else}
    {#if jobs.groups.active.length > 0}
      <section>
        <h2>Active <span class="count">{jobs.groups.active.length}</span></h2>
        <ul class="list">
          {#each jobs.groups.active as job (job.id)}
            {@render row(job)}
          {/each}
        </ul>
      </section>
    {/if}

    {#if jobs.groups.attention.length > 0}
      <section>
        <h2>Needs attention <span class="count">{jobs.groups.attention.length}</span></h2>
        <ul class="list">
          {#each jobs.groups.attention as job (job.id)}
            {@render row(job)}
          {/each}
        </ul>
      </section>
    {/if}

    {#if jobs.groups.done.length > 0}
      <section>
        <h2>
          Done <span class="count">{jobs.groups.done.length}</span>
          <button class="btn" onclick={() => jobs.clearFinished()}>
            <Icon name="trash" size={14} /> Clear finished
          </button>
        </h2>
        <ul class="list">
          {#each jobs.groups.done as job (job.id)}
            {@render row(job)}
          {/each}
        </ul>
      </section>
    {/if}
  {/if}
</div>
{/if}

{#snippet nrow(job: Job)}
  {@const route = routeFor(job)}
  {@const info = stateInfo(job.state)}
  {@const eta = etaLabel(job)}
  {@const src = sourceText(job)}
  <ListRow class="@[640px]:grid-cols-[56px_minmax(0,1fr)_200px_92px]">
    {#snippet thumb()}
      <img src={job.thumb_url} alt="" decoding="async" class="size-14 rounded-lg bg-border object-cover" />
    {/snippet}
    <span class="truncate text-sm font-semibold">
      {#if route !== null && job.state === "done"}
        <a href={route} class="text-primary! no-underline hover:underline" onclick={(e) => linkClick(e, router)}>{job.title}</a>
      {:else}
        <span>{job.title}</span>
      {/if}
    </span>
    <span class="flex items-center gap-1 truncate text-[13px] text-muted-foreground">
      {#if job.source}<SiteMark id={job.source} name={job.source} size={16} />{/if}
      <span class="capitalize @[640px]:hidden">{job.source ?? ""}</span> → {job.target === "stash" ? "Stash" : "Stump"}
    </span>
    <Badge variant={badgeVariant(job.state)} class={job.state === "skipped" ? "w-fit bg-muted text-muted-foreground" : "w-fit"}>
      <Icon name={info.icon} size={14} /> {info.label}
    </Badge>
    {#if job.state === "done" && job.dest_path}
      <span class="break-all text-[13px] text-muted-foreground">{job.dest_path}</span>
    {/if}
    {#if eta}
      <span class="text-xs text-muted-foreground">{eta}</span>
    {/if}
    {#if job.state === "running"}
      <div
        class="h-1 overflow-hidden rounded-sm bg-border"
        role="progressbar"
        aria-valuemin="0"
        aria-valuemax="100"
        aria-valuenow={Math.round(job.progress * 100)}
      >
        <div class="h-full rounded-sm bg-progress transition-[width] duration-300" style:width="{Math.round(job.progress * 100)}%"></div>
      </div>
    {/if}
    {#if job.state === "failed" || job.state === "needs_click"}
      <p class="m-0 text-[13px] text-destructive">{attentionText(job)}</p>
      {#if needsFolderFix(job)}
        <a class="inline-flex min-h-11 items-center text-[13px] text-primary!" href="/options/save-folders" onclick={(e) => linkClick(e, router)}>Set the save folder</a>
      {/if}
    {/if}
    {#snippet cells()}
      <span class="hidden truncate text-[13px] tabular-nums text-muted-foreground @[640px]:block" title={src}>{src}</span>
    {/snippet}
    {#snippet actions()}
      {#if canRetry(job)}
        <IconButton icon="refresh" iconSize={16} variant="outline" label="Retry" onclick={() => jobs.retry(job.id)} />
      {/if}
      {#if canRemove(job)}
        <IconButton icon="x" iconSize={16} variant="outline" label={removeLabel(job)} onclick={() => jobs.remove(job.id)} />
      {/if}
    {/snippet}
  </ListRow>
{/snippet}

{#snippet row(job: Job)}
  {@const route = routeFor(job)}
  {@const info = stateInfo(job.state)}
  {@const eta = etaLabel(job)}
  {@const src = sourceText(job)}
  <li class="row">
    <img src={job.thumb_url} alt="" decoding="async" />
    <div class="text">
      <span class="title">
        {#if route !== null && job.state === "done"}
          <a href={route} onclick={(e) => linkClick(e, router)}>{job.title}</a>
        {:else}
          <span>{job.title}</span>
        {/if}
      </span>
      <span class="muted dest"><span class="src-word">{job.source ?? ""}</span> → {job.target === "stash" ? "Stash" : "Stump"}</span>
      <span class="chip {job.state}">
        <Icon name={info.icon} size={14} /> {info.label}
      </span>
      {#if job.state === "done" && job.dest_path}
        <span class="muted path">{job.dest_path}</span>
      {/if}
      {#if eta}
        <span class="eta">{eta}</span>
      {/if}
      {#if job.state === "running"}
        <div
          class="bar"
          role="progressbar"
          aria-valuemin="0"
          aria-valuemax="100"
          aria-valuenow={Math.round(job.progress * 100)}
        >
          <div class="fill" style:width="{Math.round(job.progress * 100)}%"></div>
        </div>
      {/if}
      {#if job.state === "failed" || job.state === "needs_click"}
        <p class="attn">{attentionText(job)}</p>
        {#if needsFolderFix(job)}
          <a class="fix" href="/options/save-folders" onclick={(e) => linkClick(e, router)}>Set the save folder</a>
        {/if}
      {/if}
    </div>
    <span class="source" title={src}>{src}</span>
    <div class="actions">
      {#if canRetry(job)}
        <button aria-label="Retry" onclick={() => jobs.retry(job.id)}>
          <Icon name="refresh" size={16} />
        </button>
      {/if}
      {#if canRemove(job)}
        <button aria-label={removeLabel(job)} onclick={() => jobs.remove(job.id)}>
          <Icon name="x" size={16} />
        </button>
      {/if}
    </div>
  </li>
{/snippet}

<style>
  .content {
    container-type: inline-size;
    padding: var(--s-5) var(--gutter);
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: var(--s-4);
  }

  h1 {
    font-size: var(--t-20);
    margin: 0;
  }

  h1:focus-visible {
    outline: none;
  }

  h2 {
    font-size: var(--t-14);
    margin: 0;
    display: flex;
    align-items: center;
    gap: var(--s-2);
  }

  .count {
    color: var(--muted);
    font-size: var(--t-13);
    font-weight: 400;
  }

  .list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: var(--s-2);
  }

  .row {
    display: grid;
    grid-template-columns: 56px 1fr auto;
    gap: var(--s-3);
    align-items: center;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--r-md);
    padding: var(--s-3);
  }

  .row img {
    width: 56px;
    height: 56px;
    border-radius: var(--r-sm);
    object-fit: cover;
    background: var(--line);
    flex-shrink: 0;
  }

  .text {
    display: flex;
    flex-direction: column;
    gap: var(--s-1);
    min-width: 0;
  }

  .title {
    font-size: var(--t-14);
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .title a {
    color: var(--accent);
    text-decoration: none;
  }

  .title a:hover {
    text-decoration: underline;
  }

  .muted.path {
    text-transform: none;
    word-break: break-all;
    white-space: normal;
  }

  .muted {
    color: var(--muted);
    font-size: var(--t-13);
    text-transform: capitalize;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: var(--t-12);
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--accent-bg);
    color: var(--accent);
    width: fit-content;
  }

  .chip.failed,
  .chip.needs_click {
    background: var(--danger-bg);
    color: var(--danger-fg);
  }

  .chip.done {
    background: var(--ok-bg);
    color: var(--ok-fg);
  }

  .chip.skipped {
    background: var(--line);
    color: var(--muted);
  }

  .eta {
    color: var(--muted);
    font-size: var(--t-12);
  }

  .bar {
    height: 4px;
    background: var(--line);
    border-radius: 2px;
    overflow: hidden;
  }

  .fill {
    background: var(--progress);
    height: 100%;
    border-radius: 2px;
    transition: width 0.3s ease;
  }

  .attn {
    color: var(--danger-fg);
    font-size: var(--t-13);
    margin: 0;
  }

  .fix {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    font-size: var(--t-13);
  }

  .actions {
    display: flex;
    align-items: center;
    gap: var(--s-1);
  }

  .actions button {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--line);
    border-radius: var(--r-sm);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 44px;
    min-height: 44px;
    padding: 0;
  }

  .btn {
    background: transparent;
    color: var(--text);
    border: 1px solid var(--line);
    border-radius: var(--r-sm);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: var(--s-1);
    min-height: 44px;
    padding: var(--s-2) var(--s-3);
    font-size: var(--t-13);
    margin-left: auto;
  }

  button:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  .offline {
    background: var(--danger-bg);
    color: var(--danger-fg);
    display: flex;
    align-items: center;
    gap: var(--s-1);
    padding: var(--s-2) var(--s-3);
    border-radius: var(--r-sm);
    font-size: var(--t-13);
  }

  .empty {
    color: var(--muted);
    text-align: center;
    padding: var(--s-5) 0;
  }

  .source {
    display: none;
    color: var(--muted);
    font-size: var(--t-13);
    font-variant-numeric: tabular-nums;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  @container (min-width: 1000px) {
    .row {
      /* actions column: two 44px buttons + gap (--s-1) */
      grid-template-columns: 56px minmax(0, 1fr) 200px calc(2 * 44px + var(--s-1));
    }

    .source {
      display: block;
    }

    .src-word {
      display: none;
    }
  }

  .skel {
    height: 72px;
    background: var(--line);
    border-radius: var(--r-md);
  }
</style>
