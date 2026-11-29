<script lang="ts">
	import Icon from "../components/Icon.svelte";
	import { shellEnabled } from "../shell/nav";

	// Flag on (D-54): D-07 card surface and buttons; same text and layouts.
	const shell = shellEnabled();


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

<div class={shell ? "d54-card" : "card"} data-testid="end-card">
	<p class={shell ? "d54-heading" : "heading"}>{heading}</p>

	{#if next}
		{#if next.thumb_url}
			<img class={shell ? "d54-thumb" : "thumb"} src={next.thumb_url} alt={next.title} height={160} />
		{/if}
		<p class={shell ? "d54-next" : "next-label"}>Next: {next.title}</p>
		<div class={shell ? "d54-actions" : "actions"}>
			<button class={shell ? "d54-btn primary" : "btn primary"} onclick={onnext}>
				<Icon name="chevron-right" size={20} />
				Next book
			</button>
			<button class={shell ? "d54-btn" : "btn secondary"} onclick={onback}>Back to series</button>
		</div>
	{:else}
		<div class={shell ? "d54-actions" : "actions"}>
			<button class={shell ? "d54-btn" : "btn secondary"} onclick={onback}>
				<Icon name="arrow-left" size={20} />
				Back
			</button>
		</div>
	{/if}
</div>

<style>
	.card {
		margin: auto;
		padding: 32px 32px;
		min-width: 280px;
		text-align: center;
		background: rgb(20 20 24 / 0.82);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-lg);
		backdrop-filter: blur(8px);
		color: var(--t-13);
		font-size: var(--t-13);
	}

	.heading {
		margin: 0 0 var(--s-4);
		font-size: 15px;
		font-weight: 600;
	}

	.thumb {
		height: 160px;
		width: auto;
		display: block;
		margin: 0 auto var(--s-4);
		border-radius: var(--r-sm);
		object-fit: cover;
	}

	.next-label {
		margin: 0 0 var(--s-4);
	}

	.actions {
		display: flex;
		justify-content: center;
		gap: var(--s-3);
	}

	.btn {
		min-height: 44px;
		min-width: 44px;
		padding: 0 var(--s-4);
		border-radius: var(--r-md);
		cursor: pointer;
		font: inherit;
		font-size: 14px;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: var(--s-2);
		border: 1px solid var(--line-strong);
		background: rgb(30 30 35 / 0.88);
		color: var(--t-13);
		transition: background 0.15s;
	}

	.btn:hover {
		background: var(--line);
	}

	.btn.primary {
		background: var(--accent);
		color: #0b1220;
		border-color: var(--accent);
		font-weight: 600;
	}

	.btn.primary:hover {
		background: #9cc4ff;
	}

	.btn:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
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
