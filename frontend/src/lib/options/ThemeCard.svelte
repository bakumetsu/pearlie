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
		gap: 12px;
		padding: 12px 16px 8px;
	}
	.theme-opt {
		display: flex;
		flex-direction: column;
		gap: 8px;
		width: 200px;
		min-height: 44px;
		padding: 12px;
		border: 1px solid var(--border-strong);
		border-radius: 10px;
		background: transparent;
		color: var(--foreground);
		text-align: left;
	}
	.theme-opt[aria-checked="true"] {
		border: 2px solid var(--accent);
		padding: calc(12px - 1px);
	}
	.theme-top {
		display: flex;
		align-items: center;
		justify-content: space-between;
	}
	.theme-label {
		font-size: 14px;
		font-weight: 600;
	}
	.theme-radio {
		width: 16px;
		height: 16px;
		border: 2px solid var(--border-strong);
		border-radius: 99px;
	}
	.theme-opt[aria-checked="true"] .theme-radio {
		border: 5px solid var(--accent);
	}
	.theme-swatch {
		display: flex;
		gap: 8px;
		height: 56px;
		padding: 8px;
		border: 1px solid var(--border-strong);
		border-radius: 8px;
	}
	.theme-swatch i {
		width: 36px;
		border-radius: 8px;
	}
	.theme-swatch i.wide {
		flex: 1;
		width: auto;
		opacity: 0.55;
	}
</style>
