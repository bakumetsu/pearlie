<script lang="ts">
	import type { ChangeBlock } from "../api/client";

	let { b }: { b: ChangeBlock } = $props();
	// Only http(s) links are shown; anything else renders no link.
	const moreUrl = $derived(b.more_url && /^https?:\/\//i.test(b.more_url) ? b.more_url : undefined);
</script>

{#each b.groups as g (g.kind)}
	<p class="cl-kind"><span class="dot k-{g.kind.toLowerCase()}"></span>{g.kind}</p>
	<ul class="cl-list">
		{#each g.items as it, i (i)}
			<li>{it}</li>
		{/each}
	</ul>
{:else}
	<p class="muted">No notable changes</p>
{/each}
{#if b.groups.length === 0 && moreUrl}
	<a class="cl-more" href={moreUrl} target="_blank" rel="noopener noreferrer">See on GitHub</a>
{/if}
{#if b.more > 0 && moreUrl}
	<a class="cl-more" href={moreUrl} target="_blank" rel="noopener noreferrer">+ {b.more} more on GitHub</a>
{/if}

<style>
	.cl-kind {
		display: flex;
		align-items: center;
		gap: 4px;
		margin: 8px 0 4px;
		color: var(--muted);
		font-size: 12px;
	}
	.dot {
		width: 8px;
		height: 8px;
		border-radius: 50%;
		background: var(--muted);
	}
	.dot.k-added {
		background: var(--ok-fg);
	}
	.dot.k-fixed {
		background: var(--progress);
	}
	.dot.k-reworked {
		background: var(--accent);
	}
	.cl-list {
		margin: 0;
		padding-left: 12px;
		overflow-wrap: anywhere;
	}
	.cl-more {
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		color: var(--accent);
	}
	.muted {
		color: var(--muted);
	}
</style>
