<script lang="ts">
	import type { LogSource } from "../../api/client";
	import { SOURCES, badRange } from "./logUtil";

	let {
		sources,
		from,
		to,
		ontoggle,
		onfrom,
		onto,
		onclear,
		onclose,
	}: {
		sources: LogSource[];
		from: string;
		to: string;
		ontoggle: (id: LogSource) => void;
		onfrom: (v: string) => void;
		onto: (v: string) => void;
		onclear: () => void;
		onclose: () => void;
	} = $props();

	const bad = $derived(badRange(from, to));
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div
	class="panel"
	id="log-filters"
	role="group"
	aria-label="Filters"
	tabindex="-1"
	onkeydown={(e) => {
		if (e.key === "Escape") onclose();
	}}
>
	<h3>Source</h3>
	<div class="chips">
		{#each SOURCES as s (s.id)}
			<button class="chip" aria-pressed={sources.includes(s.id)} onclick={() => ontoggle(s.id)}>
				{s.label}
			</button>
		{/each}
	</div>
	<h3>Time of day</h3>
	<div class="times">
		<label>
			From
			<input
				type="time"
				step="1"
				class:bad
				value={from}
				onchange={(e) => onfrom(e.currentTarget.value)}
			/>
		</label>
		<label>
			To
			<input type="time" step="1" class:bad value={to} onchange={(e) => onto(e.currentTarget.value)} />
		</label>
	</div>
	{#if bad}<p class="err" role="alert">From must be before To.</p>{/if}
	<div class="foot">
		<button class="textbtn" onclick={onclear}>Clear all filters</button>
	</div>
</div>

<style>
	.panel {
		border: 1px solid var(--border);
		border-radius: 8px;
		padding: 10px;
		display: flex;
		flex-direction: column;
		gap: 10px;
		margin-bottom: 8px;
		background: var(--background);
	}
	h3 {
		margin: 0;
		font-size: 12px;
		font-weight: 500;
		color: var(--muted);
		letter-spacing: 0.04em;
		text-transform: uppercase;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	.chip {
		min-height: 44px;
		padding: 0 12px;
		border: 1px solid var(--border-strong);
		background: transparent;
		color: var(--foreground);
		border-radius: 999px;
		cursor: pointer;
	}
	.chip[aria-pressed="true"] {
		background: var(--o-accent);
		border-color: var(--accent);
		color: var(--accent);
	}
	.times {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}
	label {
		display: flex;
		flex-direction: column;
		gap: 2px;
		font-size: 12px;
		color: var(--muted);
		flex: 1 1 120px;
	}
	input {
		min-height: 44px;
		box-sizing: border-box;
		background: var(--card);
		color: var(--foreground);
		border: 1px solid var(--border-strong);
		border-radius: 8px;
		padding: 0 8px;
		font: inherit;
		font-variant-numeric: tabular-nums;
	}
	input.bad {
		border-color: var(--destructive);
	}
	.err {
		margin: 0;
		font-size: 12px;
		color: var(--destructive);
	}
	.textbtn {
		min-height: 44px;
		padding: 0 12px;
		border: 1px solid var(--border-strong);
		background: var(--card);
		color: var(--foreground);
		border-radius: 8px;
		cursor: pointer;
	}
</style>
