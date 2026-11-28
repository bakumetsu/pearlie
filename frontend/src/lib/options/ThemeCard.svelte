<script lang="ts">
	import { theme } from "../stores/theme";

	let selected = $state(theme.current.id);

	function pick(id: string) {
		theme.set(id);
		selected = theme.current.id;
	}

	function onkeydown(e: KeyboardEvent, i: number) {
		const step = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
		if (!step) return;
		e.preventDefault();
		const next = theme.list[(i + step + theme.list.length) % theme.list.length];
		pick(next.id);
		document.getElementById(`theme-${next.id}`)?.focus();
	}
</script>

<section class="card">
	<h2 class="card-title">Theme</h2>

	<div class="theme-list" role="radiogroup" aria-label="Theme">
		{#each theme.list as t, i (t.id)}
			<button
				id={`theme-${t.id}`}
				type="button"
				role="radio"
				class="theme-opt"
				aria-checked={selected === t.id}
				tabindex={selected === t.id ? 0 : -1}
				onclick={() => pick(t.id)}
				onkeydown={(e) => onkeydown(e, i)}
			>
				<span class="theme-top">
					<span class="theme-label">{t.label}</span>
					<span class="theme-radio" aria-hidden="true"></span>
				</span>
				<span class="theme-swatch" style:background={t.vars.background}>
					<i style:background={t.vars.primary}></i>
					<i class="wide" style:background={t.vars.primary}></i>
				</span>
			</button>
		{/each}
	</div>
	<p class="hint">Saved in this browser only.</p>
</section>

<style>
	.theme-list {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-3);
		padding: var(--s-3) 16px var(--s-2);
	}
	.theme-opt {
		display: flex;
		flex-direction: column;
		gap: var(--s-2);
		width: 200px;
		min-height: 44px;
		padding: var(--s-3);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		background: transparent;
		color: var(--text);
		text-align: left;
	}
	.theme-opt[aria-checked="true"] {
		border: 2px solid var(--accent);
		padding: calc(var(--s-3) - 1px);
	}
	.theme-top {
		display: flex;
		align-items: center;
		justify-content: space-between;
	}
	.theme-label {
		font-size: var(--t-14);
		font-weight: 600;
	}
	.theme-radio {
		width: 16px;
		height: 16px;
		border: 2px solid var(--line-strong);
		border-radius: 99px;
	}
	.theme-opt[aria-checked="true"] .theme-radio {
		border: 5px solid var(--accent);
	}
	.theme-swatch {
		display: flex;
		gap: var(--s-2);
		height: 56px;
		padding: var(--s-2);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-sm);
	}
	.theme-swatch i {
		width: 36px;
		border-radius: var(--r-sm);
	}
	.theme-swatch i.wide {
		flex: 1;
		width: auto;
		opacity: 0.55;
	}
</style>
