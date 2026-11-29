<script lang="ts">
  import { onMount } from "svelte";
  import { getJobs, getRouter } from "../lib/ctx";
  import { linkClick } from "../lib/router";

  import Icon from "../lib/components/Icon.svelte";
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

<style>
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

  @container (min-width: 1000px) {

  }
</style>
