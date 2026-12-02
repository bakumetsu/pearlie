<script lang="ts">
	import type { ChangeEntry } from "../api/client";

	// "options": accordion, newest open. "compact" (What's new): all open, 4th and later closed.
	let { entries, mode = "options" }: { entries: ChangeEntry[]; mode?: "options" | "compact" } = $props();

	const GROUP_LABEL: Record<string, string> = {
		added: "Added",
		changed: "Changed",
		deprecated: "Deprecated",
		removed: "Removed",
		fixed: "Fixed",
		security: "Security",
	};
	const COMMIT_URL = "https://github.com/bakumetsu/pearlie/commit/";
	const key = (e: ChangeEntry) => `${e.kind}:${e.version}`;

	// Accordion pick: undefined = newest entry; null = the user closed the open row.
	let picked: string | null | undefined = $state(undefined);
	const openKey = $derived.by(() => {
		const keys = entries.map(key);
		if (picked !== undefined && (picked === null || keys.includes(picked))) return picked;
		return keys[0] ?? null;
	});

	function isOpen(e: ChangeEntry, i: number): boolean {
		return mode === "compact" ? i < 3 : openKey === key(e);
	}

	function toggled(e: ChangeEntry, ev: Event) {
		if (mode === "compact") return;
		const open = (ev.currentTarget as HTMLDetailsElement).open;
		if (open) picked = key(e);
		else if (openKey === key(e)) picked = null;
	}

	// Only http(s) links are shown; anything else renders no link.
	function safeUrl(u: string | null): string | undefined {
		return u && /^https?:\/\//i.test(u) ? u : undefined;
	}
	const isSha = (s: string) => /^[0-9a-f]{4,40}$/i.test(s);
</script>

{#each entries as e, i (key(e))}
	<details class="entry" open={isOpen(e, i)} ontoggle={(ev) => toggled(e, ev)}>
		<summary>
			<span class="ver">{e.version}</span>
			{#if e.date}<span class="date">{e.date}</span>{/if}
			<span class="pill" class:dev={e.kind === "dev"}>{e.kind === "dev" ? "Dev" : "Main"}</span>
		</summary>
		<div class="body">
			{#each e.groups as g (g.type)}
				<h3 class="gl">{GROUP_LABEL[g.type] ?? g.type}</h3>
				<ul>
					{#each g.items as it, n (n)}
						<li>
							{#if it.area}<b class="area">{it.area}:</b>&nbsp;{/if}{it.text}
							{#each it.commits.filter(isSha) as sha (sha)}
								<a class="sha" href={COMMIT_URL + sha} target="_blank" rel="noopener noreferrer">{sha}</a>
							{/each}
						</li>
					{/each}
				</ul>
			{:else}
				<p class="none">No notable changes</p>
			{/each}
			{#if safeUrl(e.more_url)}
				{#if e.groups.length === 0}
					<a class="more" href={safeUrl(e.more_url)} target="_blank" rel="noopener noreferrer">See on GitHub</a>
				{:else if e.more > 0}
					<a class="more" href={safeUrl(e.more_url)} target="_blank" rel="noopener noreferrer">+ {e.more} more on GitHub</a>
				{/if}
			{/if}
		</div>
	</details>
{/each}

<style>
	.entry {
		/* --muted is remapped to the text grey inside the Options shell: mix the row tone from --foreground on --card */
		background: color-mix(in oklch, var(--foreground) 7%, var(--card));
		border-radius: 6px;
		margin-top: 8px;
	}
	.entry > summary {
		min-height: 56px;
		padding: 0 16px;
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 4px 12px;
		cursor: pointer;
		list-style: none;
	}
	.entry > summary::-webkit-details-marker {
		display: none;
	}
	.entry > summary::before {
		content: "";
		width: 8px;
		height: 8px;
		margin: 0 6px 0 2px;
		flex: none;
		border-right: 2px solid currentColor;
		border-bottom: 2px solid currentColor;
		transform: rotate(-45deg);
	}
	.entry[open] > summary::before {
		transform: rotate(45deg);
	}
	.entry[open] > summary {
		border-bottom: 1px solid var(--border);
	}
	summary:focus-visible,
	a:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}
	.ver {
		font-size: 18px;
		font-weight: 600;
	}
	.date {
		font-size: 15px;
		color: var(--muted-foreground);
	}
	.pill {
		background: var(--o-accent);
		color: var(--accent);
		font-size: 12px;
		border-radius: 999px;
		padding: 2px 8px;
	}
	.pill.dev {
		background: var(--ok-bg);
		color: var(--ok-fg);
	}
	.body {
		padding: 0 16px 16px;
		font-size: 15px;
		overflow-wrap: anywhere;
	}
	.gl {
		margin: 24px 0 8px;
		font-size: 24px;
		font-weight: 400;
		line-height: 1.3;
		color: inherit;
	}
	ul {
		margin: 0;
		padding-left: 20px;
	}
	li {
		margin: 6px 0;
		line-height: 1.6;
	}
	.area {
		font-weight: 600;
	}
	.sha {
		margin-left: 4px;
		font-size: 13px;
		color: var(--accent);
		font-family: ui-monospace, monospace;
	}
	.none {
		margin: 16px 0 0;
		color: var(--muted-foreground);
	}
	.more {
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		color: var(--accent);
	}
</style>
