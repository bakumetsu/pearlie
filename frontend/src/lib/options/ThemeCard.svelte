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
	<p class="hint">Saved in this browser only.</p>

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
				<span class="theme-swatch" style:background={t.vars.background} style:color={t.vars.foreground}>
					<i style:background={t.vars.primary}></i>
					Aa
				</span>
				<span class="theme-label">{t.label}</span>
			</button>
		{/each}
	</div>
</section>

<style>
	.theme-list {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-3);
		padding: var(--s-3) 16px var(--s-4);
	}
	.theme-opt {
		display: flex;
		flex-direction: column;
		gap: var(--s-2);
		width: 140px;
		min-height: 44px;
		padding: var(--s-2);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		background: transparent;
		color: var(--text);
		text-align: left;
	}
	.theme-opt[aria-checked="true"] {
		border-color: var(--accent);
		background: var(--accent-bg);
	}
	.theme-swatch {
		position: relative;
		display: block;
		height: 56px;
		padding: var(--s-2);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-sm);
		font-weight: 600;
	}
	.theme-swatch i {
		position: absolute;
		right: var(--s-2);
		bottom: var(--s-2);
		width: 24px;
		height: 8px;
		border-radius: 99px;
	}
	.theme-label {
		font-size: var(--t-14);
	}
</style>
