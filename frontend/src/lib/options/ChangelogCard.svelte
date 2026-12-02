<script lang="ts">
	import { onDestroy, onMount } from "svelte";
	import { getApi } from "../api/client";
	import { createUpdate } from "../stores/update.svelte";
	import Icon from "../components/Icon.svelte";
	import ChangelogList from "./ChangelogList.svelte";

	// Options search renders this card too: fetch only when its section is open.
	let { active = true }: { active?: boolean } = $props();

	const update = createUpdate(getApi());
	onMount(() => {
		if (active) void update.openChangelog();
	});
	onDestroy(() => update.dispose());

	const FILTERS: ["main" | "dev" | "both", string][] = [["main", "Main"], ["dev", "Dev"], ["both", "Both"]];
	const cl = $derived(update.changelog);
	const checkOff = $derived(update.status != null && !update.status.check_enabled);
</script>

<section class="card cl">
	<div class="cl-top">
		<h2>Changelog</h2>
		<span class="cl-seg">
			{#each FILTERS as [f, label] (f)}
				<button
					class="seg"
					aria-label="Changelog {label}"
					aria-pressed={update.filter === f}
					onclick={() => update.setFilter(f)}
				>{label}</button>
			{/each}
		</span>
	</div>

	{#if checkOff && cl}
		<p class="muted note">Update check is off. Showing saved data.</p>
	{:else if cl?.stale}
		<p class="muted note">Showing saved data</p>
	{/if}

	{#if update.changelogLoading && !cl}
		<div class="skeleton" aria-busy="true" aria-label="Loading changelog">
			<span></span><span></span><span></span>
		</div>
	{:else if update.changelogFailed || (cl && cl.unavailable)}
		<div class="empty">
			<p class="muted">Changelog unavailable.{checkOff ? " Update checks are off." : ""}</p>
			<button class="iconbtn" aria-label="Retry" title="Retry" onclick={() => update.loadChangelog()}>
				<Icon name="refresh" />
			</button>
		</div>
	{:else if cl}
		{#if update.visibleEntries.length === 0}
			<p class="muted note">No {update.filter === "dev" ? "Dev" : "Main"} changes yet.</p>
		{:else}
			<ChangelogList entries={update.visibleEntries} />
		{/if}
		{#if update.hasMore}
			<div class="more">
				<button class="btn" disabled={update.loadingMore} onclick={() => update.loadMore()}>
					{#if update.loadingMore}<span class="spin"><Icon name="refresh" size={16} /></span>{/if}
					{update.moreError ? "Retry" : "Load more"}
				</button>
				{#if update.moreError}<span class="muted">Could not load older releases.</span>{/if}
			</div>
		{/if}
	{/if}
</section>

<style>
	.cl {
		font-size: 15px;
	}
	.cl-top {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
	}
	.cl-top h2 {
		margin: 0;
	}
	.cl-seg {
		display: inline-flex;
	}
	.note {
		margin: 8px 0;
	}
	.muted {
		color: var(--muted-foreground);
	}
	.seg {
		background: transparent;
		border: 1px solid var(--border-strong);
		color: var(--muted);
		border-radius: 0;
		min-width: 44px;
		min-height: 44px;
		padding: 0 8px;
		font-size: 13px;
		cursor: pointer;
	}
	.seg[aria-pressed="true"] {
		background: var(--accent);
		color: var(--primary-foreground);
	}
	.more {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-top: 12px;
	}
	.more .btn {
		display: inline-flex;
		align-items: center;
		gap: 4px;
	}
	.empty {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.skeleton {
		display: grid;
		gap: 8px;
		margin-top: 12px;
	}
	.skeleton span {
		height: 44px;
		border-radius: 8px;
		background: var(--border);
	}
	.spin {
		display: inline-flex;
		animation: cl-spin 1s linear infinite;
	}
	@keyframes cl-spin {
		to {
			transform: rotate(360deg);
		}
	}
</style>
