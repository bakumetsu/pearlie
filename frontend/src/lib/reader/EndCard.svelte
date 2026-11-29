<script lang="ts">
	import Icon from "../components/Icon.svelte";

	let {
		title,
		next,
		hasSeries,
		onnext,
		onback,
	}: {
		title: string;
		next: { title: string; thumb_url: string | null } | null;
		hasSeries: boolean;
		onnext: () => void;
		onback: () => void;
	} = $props();

	const isLastInSeries = $derived(hasSeries && !next);
	const heading = $derived(
		isLastInSeries ? `End of ${title} · last book` : `End of ${title}`,
	);
</script>

<div class="d54-card" data-testid="end-card">
	<p class="d54-heading">{heading}</p>

	{#if next}
		{#if next.thumb_url}
			<img class="d54-thumb" src={next.thumb_url} alt={next.title} height={160} />
		{/if}
		<p class="d54-next">Next: {next.title}</p>
		<div class="d54-actions">
			<button class="d54-btn primary" onclick={onnext}>
				<Icon name="chevron-right" size={20} />
				Next book
			</button>
			<button class="d54-btn" onclick={onback}>Back to series</button>
		</div>
	{:else}
		<div class="d54-actions">
			<button class="d54-btn" onclick={onback}>
				<Icon name="arrow-left" size={20} />
				Back
			</button>
		</div>
	{/if}
</div>

<style>
	.heading {
		margin: 0 0 var(--s-4);
		font-size: 15px;
		font-weight: 600;
	}

	.d54-card {
		margin: auto;
		padding: 32px;
		min-width: 280px;
		text-align: center;
		background: var(--card);
		border: 1px solid var(--border-strong);
		border-radius: 10px;
		box-shadow: var(--shadow-float);
		color: var(--foreground);
		font-size: 13px;
	}

	.d54-heading {
		margin: 0 0 16px;
		font-size: 15px;
		font-weight: 600;
	}

	.d54-thumb {
		height: 144px;
		width: 96px;
		display: block;
		margin: 0 auto 16px;
		border-radius: 6px;
		object-fit: cover;
	}

	.d54-next {
		margin: 0 0 16px;
		color: var(--muted-foreground);
	}

	.d54-actions {
		display: flex;
		justify-content: center;
		flex-wrap: wrap;
		gap: 12px;
	}

	.d54-btn {
		min-height: 44px;
		min-width: 44px;
		padding: 0 16px;
		border-radius: 8px;
		cursor: pointer;
		font: inherit;
		font-size: 14px;
		font-weight: 500;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 8px;
		border: 1px solid var(--border-strong);
		background: transparent;
		color: var(--foreground);
	}

	.d54-btn:hover {
		background: var(--border);
	}

	.d54-btn.primary {
		background: var(--primary);
		border-color: var(--primary);
		color: var(--primary-foreground);
	}

	.d54-btn.primary:hover {
		background: var(--primary);
		filter: brightness(1.08);
	}

	.d54-btn:focus-visible {
		outline: 2px solid var(--ring);
		outline-offset: 2px;
	}
</style>
