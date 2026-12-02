<script lang="ts">
	import { onDestroy, onMount, tick } from "svelte";
	import { errorText, getApi } from "../api/client";
	import type { LogFileInfo, LogLevel, LogLine, LogQuery, LogSource } from "../api/client";
	import Icon from "../components/Icon.svelte";
	import type { IconName } from "../components/Icon.svelte";
	import Switch from "./OptSwitch.svelte";
	import { toasts } from "../stores/toasts.svelte";
	import LogFilters from "./logs/LogFilters.svelte";
	import LogRow from "./logs/LogRow.svelte";
	import { LogFollow } from "./logs/logFollow.svelte";
	import { MIN_QUERY, SOURCES, asText, badRange } from "./logs/logUtil";

	const api = getApi();

	const LEVELS: { id: LogLevel; label: string; icon: IconName }[] = [
		{ id: "error", label: "Error", icon: "octagon-x" },
		{ id: "warning", label: "Warning", icon: "triangle-alert" },
		{ id: "info", label: "Info", icon: "info" },
		{ id: "debug", label: "Debug", icon: "bug" },
	];
	const PAGE = 200;
	const KEEP_LIVE = 1000;
	const SEARCH_DELAY = 300;

	let debug = $state(false);
	let debugBusy = $state(false);
	let keepDays = $state(7);
	let dirName = $state("logs");
	let files = $state<LogFileInfo[]>([]);
	let date = $state("");
	let level = $state<LogLevel>("info");
	let lines = $state<LogLine[]>([]);
	let cursor = $state<string | null>(null);
	let tail = $state<number | null>(null);
	let partial = $state(false);
	let scannedTo = $state<string | null>(null);
	let phase = $state<"loading" | "ready" | "error">("loading");
	let more = $state(false);
	let moreFailed = $state(false);
	let open = $state<number[]>([]);
	let pinned = false;

	let q = $state("");
	let qApplied = $state("");
	let sources = $state<LogSource[]>([]);
	let job = $state("");
	let from = $state("");
	let to = $state("");
	let panel = $state(false);
	let box = $state<HTMLDivElement>();

	let seq = 0;
	let alive = true;
	let searchTimer: ReturnType<typeof setTimeout> | undefined;

	const follow = new LogFollow({
		limit: PAGE,
		hidden: () => typeof document !== "undefined" && document.hidden,
		poll: async (after) => {
			const mine = seq;
			const page = await api.getLogLines(date, { ...params(), after });
			// A filter changed while this poll ran: drop its lines, the reload sets the tail.
			if (!alive || mine !== seq) return { ...page, lines: [], tail: after, reset: false, next_day: null };
			return page;
		},
		onLines: appendLive,
		onReset: () => void loadFirst(false),
	});

	onDestroy(() => {
		alive = false;
		clearTimeout(searchTimer);
		follow.stop();
	});

	const isToday = $derived(date !== "" && date === files[0]?.date);
	const timeBad = $derived(badRange(from, to));
	const nFilters = $derived(sources.length + (job ? 1 : 0) + (from || to ? 1 : 0));
	const filtered = $derived(qApplied !== "" || nFilters > 0);
	const openSet = $derived(new Set(open));

	function size(bytes: number): string {
		if (bytes < 1024) return `${bytes} B`;
		if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
		return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
	}

	function shortClock(v: string): string {
		return v.length === 8 && v.endsWith(":00") ? v.slice(0, 5) : v;
	}

	function params(): LogQuery {
		const p: LogQuery = { level, limit: PAGE };
		if (qApplied) p.q = qApplied;
		if (sources.length) p.source = sources.join(",");
		if (job) p.job = job;
		if (from) p.from = from;
		if (to) p.to = to;
		return p;
	}

	async function toBottom() {
		await tick();
		if (box) box.scrollTop = box.scrollHeight;
	}

	async function loadFirst(refreshFiles: boolean) {
		if (timeBad) return;
		const mine = ++seq;
		phase = "loading";
		more = false;
		moreFailed = false;
		try {
			if (refreshFiles) {
				const info = await api.getLogs();
				if (!alive || mine !== seq) return;
				debug = info.debug;
				keepDays = info.keep_days;
				dirName = info.dir_name;
				files = info.files;
				if (!files.some((f) => f.date === date)) date = files[0]?.date ?? "";
			}
			if (!date) {
				lines = [];
				cursor = null;
				tail = null;
				partial = false;
				open = [];
				phase = "ready";
				return;
			}
			const page = await api.getLogLines(date, params());
			if (!alive || mine !== seq) return;
			lines = page.lines;
			cursor = page.next_cursor;
			tail = page.tail;
			partial = page.partial;
			scannedTo = page.scanned_to;
			open = [];
			pinned = false;
			phase = "ready";
			if (follow.on) {
				if (isToday) {
					follow.setTail(page.tail);
					follow.resume();
				} else {
					follow.stop();
				}
			}
			await toBottom();
		} catch {
			if (!alive || mine !== seq) return;
			phase = "error";
		}
	}

	async function loadOlder() {
		if (!cursor || more) return;
		const mine = seq;
		more = true;
		moreFailed = false;
		try {
			const page = await api.getLogLines(date, { ...params(), cursor });
			if (!alive || mine !== seq) return;
			const before = box?.scrollHeight ?? 0;
			const seen = new Set(lines.map((l) => l.pos));
			lines = [...page.lines.filter((l) => !seen.has(l.pos)), ...lines];
			cursor = page.next_cursor;
			partial = page.partial;
			scannedTo = page.scanned_to;
			pinned = true;
			await tick();
			// Keep the first visible row where it was.
			if (box) box.scrollTop += box.scrollHeight - before;
		} catch {
			if (!alive || mine !== seq) return;
			moreFailed = true;
		} finally {
			more = false;
		}
	}

	function appendLive(fresh: LogLine[]) {
		const seen = new Set(lines.map((l) => l.pos));
		const add = fresh.filter((l) => !seen.has(l.pos));
		if (!add.length) return;
		let next = [...lines, ...add];
		if (follow.state === "live" && !pinned && next.length > KEEP_LIVE) next = next.slice(-KEEP_LIVE);
		lines = next;
		follow.added(add.length);
		if (follow.state === "live") void toBottom();
	}

	async function toggleDebug() {
		if (debugBusy) return;
		const next = !debug;
		debugBusy = true;
		debug = next;
		try {
			const r = await api.putLogDebug(next);
			debug = r.debug;
		} catch (e) {
			debug = !next;
			toasts.push({ kind: "error", message: errorText(e) });
		} finally {
			debugBusy = false;
		}
	}

	function resetFilters() {
		clearTimeout(searchTimer);
		q = "";
		qApplied = "";
		sources = [];
		job = "";
		from = "";
		to = "";
	}

	function pickDate(e: Event) {
		date = (e.currentTarget as HTMLSelectElement).value;
		resetFilters();
		if (follow.on && date !== files[0]?.date) follow.stop();
		void loadFirst(false);
	}

	function pickLevel(l: LogLevel) {
		if (l === level) return;
		level = l;
		void loadFirst(false);
	}

	function applyQuery() {
		clearTimeout(searchTimer);
		const next = q.length >= MIN_QUERY ? q : "";
		if (next === qApplied) return;
		qApplied = next;
		void loadFirst(false);
	}

	function typing() {
		clearTimeout(searchTimer);
		searchTimer = setTimeout(applyQuery, SEARCH_DELAY);
	}

	function clearQuery() {
		q = "";
		applyQuery();
	}

	function toggleSource(id: LogSource) {
		sources = sources.includes(id) ? sources.filter((x) => x !== id) : [...sources, id];
		void loadFirst(false);
	}

	function setJob(id: string) {
		if (job === id) return;
		job = id;
		void loadFirst(false);
	}

	function setFrom(v: string) {
		from = v;
		void loadFirst(false);
	}

	function setTo(v: string) {
		to = v;
		void loadFirst(false);
	}

	function clearFilters() {
		resetFilters();
		void loadFirst(false);
	}

	function removeChip(kind: string) {
		if (kind === "job") job = "";
		else if (kind === "time") {
			from = "";
			to = "";
		} else sources = sources.filter((x) => x !== kind);
		void loadFirst(false);
	}

	const chips = $derived([
		...sources.map((s) => ({ kind: s as string, text: `Source: ${SOURCES.find((x) => x.id === s)?.label ?? s}` })),
		...(job ? [{ kind: "job", text: `Job ${job}` }] : []),
		...(from || to
			? [{ kind: "time", text: `${from ? shortClock(from) : "start"} to ${to ? shortClock(to) : "end"}` }]
			: []),
	]);

	function toggleFollow() {
		if (follow.on) {
			follow.stop();
			pinned = false;
			return;
		}
		if (!isToday) return;
		follow.start(tail);
		void toBottom();
	}

	function onScroll() {
		if (!box || !follow.on) return;
		follow.scrolled(box.scrollHeight - box.scrollTop - box.clientHeight);
	}

	function backToLive() {
		follow.resume();
		void toBottom();
	}

	async function goNextDay() {
		const next = follow.nextDay;
		if (!next) return;
		follow.stop(false);
		date = next;
		resetFilters();
		await loadFirst(true);
	}

	async function copyText(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toasts.push({ kind: "info", message: "Copied" });
		} catch {
			toasts.push({ kind: "error", message: "Could not copy" });
		}
	}

	function copy() {
		return copyText(lines.map(asText).join("\n"));
	}

	function toggle(pos: number) {
		open = open.includes(pos) ? open.filter((x) => x !== pos) : [...open, pos];
	}

	onMount(() => {
		void loadFirst(true);
	});
</script>

<section class="card">
	<h2 class="card-title">Logging</h2>
	<div class="row">
		<span class="row-label">
			Debug
			<span class="hint">Adds detail. Off by default. Turn off when done.</span>
		</span>
		<span class="row-value">
			{#if debug}<span class="pill">Debug is on</span>{/if}
			<Switch checked={debug} label="Debug" disabled={debugBusy} onclick={toggleDebug} />
		</span>
	</div>
	<div class="row">
		<span class="row-label">Kept</span>
		<span class="row-value muted">{keepDays} days, one file per day (data/{dirName})</span>
	</div>
</section>

<section class="card viewer">
	<h2 class="card-title">Log viewer</h2>
	<div class="toolbar">
		<select
			class="day"
			aria-label="Day"
			title="Day"
			value={date}
			disabled={files.length === 0}
			onchange={pickDate}
		>
			{#each files as f (f.date)}
				<option value={f.date}>{f.date} · {f.lines} lines · {size(f.size_bytes)}</option>
			{/each}
		</select>
		<div class="actions">
			<button
				class="iconbtn"
				class:spin={phase === "loading"}
				aria-label="Refresh"
				title="Refresh"
				onclick={() => loadFirst(true)}
			>
				<Icon name="refresh" size={18} />
			</button>
			<button
				class="iconbtn"
				aria-label="Copy"
				title="Copy"
				disabled={lines.length === 0}
				onclick={copy}
			>
				<Icon name="copy" size={18} />
			</button>
			{#if date}
				<a
					class="iconbtn"
					aria-label="Download"
					title="Download"
					href={api.logDownloadUrl(date, level)}
					download={`pearlie-${date}.log`}
				>
					<Icon name="download" size={18} />
				</a>
			{:else}
				<span class="iconbtn disabled" aria-label="Download" role="img" title="Download">
					<Icon name="download" size={18} />
				</span>
			{/if}
		</div>
	</div>

	<div class="search">
		<span class="sic"><Icon name="search" size={18} /></span>
		<input
			type="search"
			aria-label="Search this day"
			placeholder="Search this day"
			autocomplete="off"
			disabled={!date}
			bind:value={q}
			oninput={typing}
			onkeydown={(e) => {
				if (e.key === "Enter") applyQuery();
			}}
		/>
		{#if q}
			<button class="clr" aria-label="Clear search" title="Clear search" onclick={clearQuery}>
				<Icon name="x" size={18} />
			</button>
		{/if}
	</div>

	<div class="toolbar">
		<div class="seg-group" role="group" aria-label="Level">
			{#each LEVELS as l (l.id)}
				<button
					class="seg"
					aria-label={l.label}
					title={l.label}
					aria-pressed={level === l.id}
					onclick={() => pickLevel(l.id)}
				>
					<Icon name={l.icon} size={18} />
				</button>
			{/each}
		</div>
		<span class="spacer"></span>
		<button
			class="iconbtn"
			aria-label="Filters"
			title="Filters"
			aria-expanded={panel}
			aria-controls="log-filters"
			onclick={() => (panel = !panel)}
		>
			<Icon name="sliders" size={18} />
			{#if nFilters}<span class="badge">{nFilters}</span>{/if}
		</button>
		<button
			class="iconbtn"
			class:on={follow.on}
			aria-label="Follow"
			title={!isToday && !follow.on
				? "Live view is only for today"
				: follow.state === "paused"
					? "Follow paused. Tap to stop"
					: follow.on
						? "Following. Tap to stop"
						: "Follow (live view)"}
			aria-pressed={follow.on}
			disabled={!isToday && !follow.on}
			onclick={toggleFollow}
		>
			<Icon name={follow.state === "paused" ? "pause" : "radio"} size={18} />
		</button>
	</div>

	{#if chips.length}
		<div class="chips" role="group" aria-label="Active filters">
			{#each chips as c (c.kind)}
				<button class="chip" aria-label={`Remove filter ${c.text}`} onclick={() => removeChip(c.kind)}>
					{c.text}
					<Icon name="x" size={16} />
				</button>
			{/each}
		</div>
	{/if}

	{#if panel}
		<LogFilters
			{sources}
			{from}
			{to}
			ontoggle={toggleSource}
			onfrom={setFrom}
			onto={setTo}
			onclear={clearFilters}
			onclose={() => (panel = false)}
		/>
	{/if}

	<div class="body">
		{#if follow.lost}
			<div class="edge" role="alert">
				<span>Live view lost. Retrying.</span>
				<button class="textbtn" onclick={() => follow.retry()}>Retry</button>
			</div>
		{/if}
		{#if follow.nextDay}
			<div class="edge">
				<span>A new day started.</span>
				<button class="textbtn" onclick={goNextDay}>Go to {follow.nextDay}</button>
			</div>
		{/if}
		<div class="scroll" bind:this={box} onscroll={onScroll}>
			{#if phase === "loading" && lines.length === 0}
				<p class="state" role="status">Loading…</p>
			{:else if phase === "error"}
				<div class="state" role="alert">
					<p>Could not load the log</p>
					<button class="textbtn" onclick={() => loadFirst(true)}>Retry</button>
				</div>
			{:else if files.length === 0}
				<p class="state">No logs yet.</p>
			{:else}
				{#if partial || cursor}
					<div class="edge">
						{#if partial && scannedTo}
							<span>Searched back to {scannedTo}.</span>
						{:else if moreFailed}
							<span>Could not load older lines.</span>
						{/if}
						{#if cursor}
							<button class="textbtn" disabled={more} onclick={loadOlder}>
								{more ? "Loading…" : filtered || partial ? "Search earlier" : "Load older"}
							</button>
						{/if}
					</div>
				{:else if lines.length > 0}
					<div class="edge end">Start of {date}</div>
				{/if}
				{#if lines.length === 0}
					<div class="state">
						{#if filtered}
							<p>
								{qApplied
									? `No lines match "${qApplied}" on ${date}.`
									: `No lines match these filters on ${date}.`}
							</p>
							<p>Try a lower level or a wider time range.</p>
							<button class="textbtn" onclick={clearFilters}>Clear filters</button>
						{:else}
							<p>No lines at this level for this day.</p>
						{/if}
					</div>
				{:else}
					<ol class="lines" class:dim={phase === "loading"} aria-label="Log lines">
						{#each lines as l (l.pos)}
							<LogRow
								line={l}
								open={openSet.has(l.pos)}
								query={qApplied}
								ontoggle={() => toggle(l.pos)}
								onjob={setJob}
								oncopy={(x) => copyText(asText(x))}
							/>
						{/each}
					</ol>
				{/if}
			{/if}
		</div>
		{#if follow.state === "paused"}
			<button class="live" onclick={backToLive}>
				<Icon name="arrow-down" size={18} />
				Back to live{follow.unseen ? ` · ${follow.unseen} new` : ""}
			</button>
		{/if}
		<span class="sr" role="status">{follow.announced ? `${follow.announced} new lines` : ""}</span>
	</div>
</section>

<style>
	.row-label {
		display: flex;
		flex-direction: column;
	}
	.row-value {
		display: flex;
		align-items: center;
		gap: 8px;
		min-width: 0;
	}
	.muted {
		color: var(--muted);
		font-size: 13px;
		min-width: 0;
	}
	.row-value.muted {
		overflow-wrap: anywhere;
		text-align: right;
	}
	.pill {
		background: var(--o-accent);
		color: var(--accent);
		font-size: 12px;
		border-radius: 999px;
		padding: 2px 4px;
	}

	.toolbar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 8px;
		margin-bottom: 8px;
	}
	.spacer {
		flex: 1;
	}
	.day {
		min-height: 44px;
		min-width: 0;
		flex: 1 1 200px;
		background: var(--card);
		color: var(--foreground);
		border: 1px solid var(--border-strong);
		border-radius: 8px;
		padding: 0 8px;
		font-size: 13px;
	}
	.search {
		position: relative;
		margin-bottom: 8px;
	}
	.search input {
		width: 100%;
		min-height: 44px;
		box-sizing: border-box;
		background: var(--background);
		color: var(--foreground);
		border: 1px solid var(--border-strong);
		border-radius: 8px;
		padding: 0 44px 0 40px;
		font: inherit;
	}
	.search input::-webkit-search-cancel-button {
		display: none;
	}
	.sic {
		position: absolute;
		left: 12px;
		top: 13px;
		color: var(--muted);
		pointer-events: none;
		display: inline-flex;
	}
	.clr {
		position: absolute;
		right: 0;
		top: 0;
		min-width: 44px;
		min-height: 44px;
		border: 0;
		background: transparent;
		color: var(--muted);
		cursor: pointer;
		display: inline-flex;
		align-items: center;
		justify-content: center;
	}
	.seg-group {
		display: inline-flex;
	}
	.seg {
		background: transparent;
		border: 1px solid var(--border-strong);
		color: var(--muted);
		min-width: 44px;
		min-height: 44px;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		cursor: pointer;
		border-radius: 0;
	}
	.seg:first-child {
		border-radius: 8px 0 0 8px;
	}
	.seg:last-child {
		border-radius: 0 8px 8px 0;
	}
	.seg + .seg {
		border-left: 0;
	}
	.seg[aria-pressed="true"] {
		background: var(--o-accent);
		color: var(--accent);
		box-shadow: inset 0 -3px 0 var(--accent);
	}
	.actions {
		display: inline-flex;
		gap: 4px;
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
		gap: 6px;
		padding: 0 8px;
		cursor: pointer;
		text-decoration: none;
	}
	.iconbtn.on {
		background: var(--o-accent);
		color: var(--accent);
		border-color: var(--accent);
	}
	.iconbtn:disabled,
	.iconbtn.disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}
	.badge {
		background: var(--accent);
		color: var(--primary-foreground);
		border-radius: 999px;
		font-size: 11px;
		min-width: 18px;
		height: 18px;
		display: inline-grid;
		place-items: center;
		font-variant-numeric: tabular-nums;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin-bottom: 8px;
	}
	.chip {
		min-height: 44px;
		padding: 0 12px;
		border: 1px solid var(--accent);
		background: var(--o-accent);
		color: var(--accent);
		border-radius: 999px;
		display: inline-flex;
		align-items: center;
		gap: 6px;
		cursor: pointer;
	}
	.spin :global(svg) {
		animation: spin 1s linear infinite;
	}
	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}

	.body {
		position: relative;
		border: 1px solid var(--border);
		border-radius: 8px;
		overflow: hidden;
	}
	.scroll {
		max-height: min(70dvh, 560px);
		overflow: auto;
		overscroll-behavior: contain;
	}
	.state {
		margin: 0;
		padding: 16px 12px;
		color: var(--muted);
		font-size: 13px;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 8px;
	}
	.state p {
		margin: 0;
	}
	.edge {
		padding: 10px 12px;
		color: var(--muted);
		font-size: 13px;
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		align-items: center;
		justify-content: space-between;
		border-bottom: 1px solid var(--border);
	}
	.edge.end {
		justify-content: center;
	}
	.lines {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.lines.dim {
		opacity: 0.5;
	}
	.live {
		position: absolute;
		left: 50%;
		bottom: 10px;
		transform: translateX(-50%);
		box-shadow: 0 8px 24px rgb(0 0 0 / 0.35);
		background: var(--accent);
		color: var(--primary-foreground);
		border: 0;
		border-radius: 999px;
		min-height: 44px;
		padding: 0 16px;
		display: inline-flex;
		gap: 8px;
		align-items: center;
		font-weight: 600;
		cursor: pointer;
	}
	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
	.textbtn {
		min-height: 44px;
		min-width: 88px;
		border: 1px solid var(--border-strong);
		background: var(--card);
		color: var(--foreground);
		border-radius: 8px;
		cursor: pointer;
		padding: 0 8px;
	}
	.textbtn:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}
</style>
