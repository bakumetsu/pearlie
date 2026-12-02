<script lang="ts">
	import type { LogLevel, LogLine } from "../../api/client";
	import Icon from "../../components/Icon.svelte";
	import type { IconName } from "../../components/Icon.svelte";
	import { levelWord, segments, shortMsg, time } from "./logUtil";

	const ICONS: Record<LogLevel, IconName> = {
		error: "octagon-x",
		warning: "triangle-alert",
		info: "info",
		debug: "bug",
	};

	let {
		line,
		open,
		query,
		ontoggle,
		onjob,
		oncopy,
	}: {
		line: LogLine;
		open: boolean;
		query: string;
		ontoggle: () => void;
		onjob: (job: string) => void;
		oncopy: (line: LogLine) => void;
	} = $props();

	const short = $derived(shortMsg(line));
</script>

{#snippet marked(text: string)}
	{#each segments(text, query) as s, i (i)}{#if s.hit}<mark>{s.text}</mark>{:else}{s.text}{/if}{/each}
{/snippet}

{#if !line.ts}
	<li class="line cont"><span class="text">{line.text}</span></li>
{:else}
	<li class="line {line.level}" class:open>
		<div class="head">
			<button
				class="toggle"
				aria-expanded={open}
				aria-label={`${time(line.ts)} ${line.level} ${line.msg}`}
				onclick={ontoggle}
			></button>
			<span class="t">{time(line.ts)}</span>
			<span class="l {line.level}"><Icon name={ICONS[line.level]} size={14} />{levelWord(line.level)}</span>
			<span class="meta">
				<span class="src">{line.source}</span>
				{#if line.job}
					<button
						class="job"
						aria-label={`Show only job ${line.job}`}
						title={`Show only job ${line.job}`}
						onclick={() => onjob(line.job!)}>#{line.job}</button
					>
				{/if}
			</span>
			<span class="m">{@render marked(open ? line.msg : short)}</span>
		</div>
		{#if open}
			<div class="detail">
				<dl>
					<dt>Time</dt>
					<dd>{line.ts}</dd>
					<dt>Logger</dt>
					<dd>{line.logger}</dd>
					{#if line.ref}<dt>ref</dt><dd>{line.ref}</dd>{/if}
					{#if line.step}<dt>step</dt><dd>{line.step}</dd>{/if}
					{#each line.fields as [k, v], i (i)}
						<dt>{k}</dt>
						<dd>{v}</dd>
					{/each}
				</dl>
				<div class="acts">
					<button class="iconbtn" aria-label="Copy line" title="Copy line" onclick={() => oncopy(line)}>
						<Icon name="copy" size={18} />
					</button>
					{#if line.job}
						<button
							class="iconbtn"
							aria-label={`Only job ${line.job}`}
							title={`Only job ${line.job}`}
							onclick={() => onjob(line.job!)}
						>
							<Icon name="filter" size={18} />
						</button>
					{/if}
				</div>
			</div>
		{/if}
	</li>
{/if}

<style>
	.line {
		border-bottom: 1px solid var(--border);
		font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
		font-size: 12px;
		line-height: 1.5;
	}
	.line.error {
		background: color-mix(in oklch, var(--destructive) 10%, var(--card));
	}
	.line.warning {
		background: color-mix(in oklch, var(--warn) 10%, var(--card));
	}
	.line.cont {
		padding: 4px 12px 4px 24px;
		color: var(--muted);
	}
	.text {
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}
	.head {
		position: relative;
		display: grid;
		grid-template-columns: auto auto 1fr;
		grid-template-areas: "t l meta" "m m m";
		gap: 2px 8px;
		align-items: center;
		box-sizing: border-box;
		min-height: 44px;
		padding: 6px 12px;
	}
	/* The whole row is the toggle; the job chip sits above it. */
	.toggle {
		position: absolute;
		inset: 0;
		width: 100%;
		background: transparent;
		border: 0;
		cursor: pointer;
		padding: 0;
	}
	.toggle:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: -2px;
	}
	.head > :not(.toggle) {
		position: relative;
		pointer-events: none;
	}
	.t {
		grid-area: t;
		color: var(--muted);
		font-variant-numeric: tabular-nums;
	}
	.l {
		grid-area: l;
		display: inline-flex;
		align-items: center;
		gap: 4px;
		text-transform: uppercase;
		font-size: 11px;
	}
	.l.error {
		color: var(--destructive);
	}
	.l.warning {
		color: var(--warn);
	}
	.l.info {
		color: var(--foreground);
	}
	.l.debug {
		color: var(--muted);
	}
	.meta {
		grid-area: meta;
		display: flex;
		align-items: center;
		gap: 4px;
		min-width: 0;
		color: var(--muted);
	}
	.head > .meta {
		pointer-events: none;
	}
	.job {
		pointer-events: auto;
		position: relative;
		z-index: 1;
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		margin-block: -12px;
		padding: 0 8px;
		border: 0;
		background: transparent;
		color: var(--accent);
		font: inherit;
		text-decoration: underline;
		text-underline-offset: 3px;
		cursor: pointer;
	}
	.m {
		grid-area: m;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
		overflow: hidden;
		overflow-wrap: anywhere;
	}
	.line.open .m {
		display: block;
	}
	@media (min-width: 600px) {
		.head {
			grid-template-columns: auto auto auto 1fr;
			grid-template-areas: "t l meta m";
		}
		.m {
			-webkit-line-clamp: 1;
			line-clamp: 1;
		}
	}
	mark {
		background: var(--o-accent);
		color: var(--accent);
		border-radius: 2px;
		outline: 1px solid var(--accent);
	}
	.detail {
		padding: 4px 12px 10px;
		display: flex;
		flex-direction: column;
		gap: 6px;
		color: var(--muted);
	}
	dl {
		margin: 0;
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 2px 12px;
	}
	dd {
		margin: 0;
		color: var(--foreground);
		overflow-wrap: anywhere;
	}
	.acts {
		display: flex;
		gap: 8px;
	}
	.iconbtn {
		background: transparent;
		border: 1px solid var(--border-strong);
		color: var(--foreground);
		border-radius: 8px;
		min-width: 44px;
		min-height: 44px;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		cursor: pointer;
	}
</style>
