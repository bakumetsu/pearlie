<script lang="ts">
	import { onDestroy, onMount } from "svelte";
	import { entriesToBlock, getApi } from "../api/client";
	import { createUpdate } from "../stores/update.svelte";
	import Icon from "../components/Icon.svelte";
	import Switch from "./OptSwitch.svelte";
	import ChangeGroups from "./ChangeGroups.svelte";
	import UiAlertDialog from "../ui/AlertDialog.svelte";
	import UiCheckbox from "../ui/Checkbox.svelte";

	const update = createUpdate(getApi());
	onMount(() => {
		void update.load(true).then(() => update.resume());
	});

	// What's new exists only while an update is waiting: fetch it then.
	$effect(() => {
		if (update.status?.available) void update.loadChangelog();
	});
	const whatsNew = $derived(update.status?.available ? (update.changelog?.whats_new ? entriesToBlock(update.changelog.whats_new, "What's new") : null) : null);

	let confirming = $state(false);
	let sheet: "restart" | "rollback" | null = $state(null);
	let restoreDb = $state(false);
	onDestroy(() => update.dispose());
	function confirm() { confirming = false; void update.apply(); }
	function closeSheets() { confirming = false; sheet = null; }
	function openSheet(kind: "restart" | "rollback") { restoreDb = false; sheet = kind; }
	function runSheet() {
		const kind = sheet;
		const force = jobs > 0;
		const restore = restoreDb;
		sheet = null;
		if (kind === "restart") void update.restart(force);
		else if (kind === "rollback") void update.rollback({ restoreDb: restore, force });
	}
	const rb = $derived(update.status?.rollback ?? null);
	const canRestart = $derived(!!update.status?.can_restart);
	const jobs = $derived(update.status?.jobs_running ?? 0);
	const plural = (n: number) => `${n} ${n === 1 ? "job is" : "jobs are"} running`;
	const askRestore = $derived(!!rb && rb.schema !== "same" && !!rb.backup_at);
	function when(iso: string | null | undefined): string {
		if (!iso) return "";
		const d = new Date(iso);
		if (Number.isNaN(d.getTime())) return iso;
		const p = (n: number) => String(n).padStart(2, "0");
		return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
	}
	const actionOff = $derived(update.phase !== "idle" || update.busy || update.checking);
	const updateLabel = $derived(
		update.status && update.status.channel !== update.status.installed.channel && update.status.available
			? `Switch to ${update.latest?.version}`
			: update.status?.available && update.latest?.version
				? `Update to ${update.latest.version}`
				: "Update",
	);
	const heading = $derived(sheet === "restart" ? "Restart server" : `Roll back to ${rb?.version ?? ""}`);
	const restoring = $derived(sheet === "rollback" && askRestore && restoreDb);
</script>

<section class="card">
	<h2>Update</h2>
	{#if update.phase === "failed_rollback"}
		<div class="banner" role="alert">
			<p>Update failed and could not be rolled back. Run pearlie-update in the Pearlie console to repair.</p>
			{#if update.applyError}
				<p>{update.applyError}</p>
			{/if}
		</div>
	{/if}
	{#if update.failure}
		<div class="banner" role="alert">
			<p>Update failed: {update.failure}</p>
			<p>Use the update button to try again.</p>
		</div>
	{/if}
	<ul class="rows">
		<!-- Installed -->
		<li class="row">
			<span class="row-label">Installed</span>
			<span class="row-value">
				{#if update.status}
					<span title={update.status.installed.commit ? update.status.installed.commit.slice(0, 7) : undefined}>{update.status.installed.version}</span>
					<span class="pill">{update.status.installed.channel}</span>
				{:else if update.offline || update.error}
					<span class="muted">Update status unavailable.</span>
				{:else}
					<span class="muted">Loading…</span>
				{/if}
			</span>
		</li>

		{#if update.status}
			<!-- Latest -->
			<li class="row">
				<span class="row-label">Latest</span>
				<span class="row-value">
					{#if update.latestState === "available"}
						{update.latest?.version}
					{:else if update.latestState === "up_to_date"}
						Up to date
					{:else if update.latestState === "check_later"}
						<span class="muted">{update.latest?.version}</span>
						<span class="muted">Check later</span>
					{:else if update.latestState === "unreachable"}
						<span class="muted">{update.latest?.version}</span>
						<span class="muted">Unreachable</span>
					{:else}
						—
					{/if}
				</span>
			</li>

			<!-- Channel -->
			<li class="row">
				<span class="row-label">Channel</span>
				<span class="row-value">
					<button
						class="seg"
						aria-pressed={update.status.channel === "main"}
						disabled={update.busy || update.checking}
						onclick={() => update.setChannel("main")}
					>
						Main
					</button>
					<button
						class="seg"
						aria-pressed={update.status.channel === "dev"}
						disabled={update.busy || update.checking}
						onclick={() => update.setChannel("dev")}
					>
						Dev
					</button>
				</span>
			</li>

			<!-- Auto-check -->
			<li class="row">
				<span class="row-label">Check for updates automatically</span>
				<span class="row-value">
					<Switch
						checked={update.status.check_enabled}
						label="Check for updates automatically"
						onclick={() => update.setCheckEnabled(!update.status?.check_enabled)}
					/>
				</span>
			</li>
		{/if}

		<!-- Actions -->
		<li class="row">
			<span class="row-value actions">
				{#if update.status}
					<button
						class="iconbtn"
						class:spin={update.checking}
						aria-label="Check for updates"
						title="Check for updates"
						disabled={update.checking}
						onclick={() => update.checkNow()}
					>
						<Icon name="refresh" />
					</button>
					<button
						class="iconbtn"
						aria-label={updateLabel}
						title={update.status && !update.status.can_apply ? "Updating is not available here" : updateLabel}
						disabled={!update.status?.available || !update.status?.can_apply || update.phase !== "idle"}
						onclick={() => (confirming = true)}
					>
						<Icon name="download" />
					</button>
					{#if update.latest?.url && /^https?:\/\//i.test(update.latest.url)}
						<a
							href={update.latest.url}
							target="_blank"
							rel="noopener noreferrer"
							aria-label="Release page"
							class="iconbtn"
						>
							<Icon name="external-link" />
						</a>
					{/if}
					<span class="sep"></span>
					<button
						class="iconbtn"
						aria-label={rb ? `Roll back to ${rb.version}` : "Roll back"}
						title={rb ? `Roll back to ${rb.version}` : "No earlier version is kept"}
						disabled={!rb || !canRestart || actionOff}
						onclick={() => openSheet("rollback")}
					>
						<Icon name="rotate-ccw" />
					</button>
					<button
						class="iconbtn"
						aria-label="Restart server"
						title={canRestart ? "Restart server" : "Restarting is not available here"}
						disabled={!canRestart || actionOff}
						onclick={() => openSheet("restart")}
					>
						<Icon name="power" />
					</button>
				{:else if update.offline || update.error}
					<button class="iconbtn" aria-label="Retry" title="Retry" onclick={() => update.retry()}>
						<Icon name="refresh" />
					</button>
				{/if}
				{#if update.phase === "running" || update.phase === "restarting"}
					<div class="strip" role="status">
						<span class="spin"><Icon name="refresh" size={16} /></span>
						{update.phase === "restarting" ? "Restarting…" : (update.step ?? "Starting…")}
					</div>
				{/if}
			</span>
		</li>
	</ul>
	{#if update.status}
		{#if canRestart && !rb}
			<p class="muted">Roll back is off: no earlier version is kept.</p>
		{/if}
		{#if update.note}
			<p class="muted" role="status">{update.note}</p>
		{/if}
	{/if}
</section>

{#if whatsNew}
	<section class="card">
		<h2>What's new since your version</h2>
		<div class="wn">
			<div class="cl-new">
				<b>{whatsNew.range ?? `${update.status?.installed.version} → ${update.latest?.version}`}</b>
				<ChangeGroups b={whatsNew} />
			</div>
		</div>
	</section>
{/if}

<svelte:window onkeydown={(e) => { if ((confirming || sheet) && e.key === "Escape") closeSheets(); }} />

	<UiAlertDialog
		bind:open={() => confirming, (v) => { if (!v) closeSheets(); }}
		title="Confirm update"
		description="Pearlie restarts for about a minute. Your settings and library are not changed."
		confirmLabel="Confirm"
		onconfirm={confirm}
	/>
	<UiAlertDialog
		bind:open={() => sheet !== null, (v) => { if (!v) closeSheets(); }}
		title={heading}
		confirmLabel={sheet === "restart" ? (jobs > 0 ? "Restart anyway" : "Restart") : restoring ? "Roll back and restore" : jobs > 0 ? "Roll back anyway" : "Roll back"}
		destructive={restoring}
		onconfirm={runSheet}
	>
					<div class="flex flex-col gap-2">
				{#if jobs > 0}
					<p class="text-destructive">{plural(jobs)}. They go back to the queue and restart from the beginning.</p>
				{/if}
				{#if sheet === "restart"}
					<p class="text-muted-foreground">Pearlie restarts for about a minute.{jobs > 0 ? "" : " Running jobs restart from the beginning."}</p>
				{:else}
					<p class="text-muted-foreground">Go back to {rb?.version}. {rb?.schema === "same" ? "Your database and library are not changed. " : ""}Pearlie restarts for about a minute.</p>
					{#if rb && rb.schema !== "same"}
						<p class="text-muted-foreground">The database layout may have changed since {rb.version}. If Pearlie does not start, restore the backup.</p>
					{/if}
					{#if askRestore}
						<UiCheckbox bind:checked={restoreDb} label={`Also restore the database backup from ${when(rb?.backup_at)} (loses changes since the update)`} />
					{/if}
				{/if}
			</div>
		
	</UiAlertDialog>

<style>
	.rows {
		list-style: none;
		margin: 0;
		padding: 0;
	}

	.row-value {
		display: flex;
		align-items: center;
		gap: 8px;
	}

	.actions {
		gap: 4px;
		width: 100%;
	}

	.actions .strip {
		margin-left: auto;
	}

	.wn {
		margin: 8px 16px 12px;
		font-size: 13px;
	}

	.cl-new {
		background: var(--o-accent);
		border-radius: 8px;
		padding: 12px;
	}

	.pill {
		background: var(--o-accent);
		color: var(--accent);
		font-size: 12px;
		border-radius: 999px;
		padding: 2px 4px;
	}

	.muted {
		color: var(--muted);
	}

	.seg {
		background: transparent;
		border: 1px solid var(--border-strong);
		color: var(--muted);
		border-radius: 0;
		min-width: 44px;
		min-height: 44px;
		padding: 0 8px;
		font-size: 13px;
		cursor: pointer;
	}

	.seg[aria-pressed="true"] {
		background: var(--o-accent);
		color: var(--accent);
	}

	.seg:first-of-type {
		border-radius: 8px 0 0 8px;
	}

	.seg:last-of-type {
		border-radius: 0 8px 8px 0;
		border-left: 0;
	}

	.seg:disabled {
		opacity: 0.5;
		cursor: not-allowed;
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
		text-decoration: none;
	}

	.iconbtn:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}

	.spin {
		animation: spin 1s linear infinite;
	}

	@keyframes spin {
		from {
			transform: rotate(0deg);
		}
		to {
			transform: rotate(360deg);
		}
	}

	.strip {
		display: flex;
		flex-direction: row;
		gap: 8px;
		align-items: center;
		min-height: 44px;
		color: var(--muted);
		font-size: 13px;
	}
	.banner {
		border: 1px solid var(--accent);
		background: var(--o-accent);
		border-radius: 8px;
		padding: 8px;
		font-size: 13px;
		margin-bottom: 8px;
	}

	.sep {
		display: inline-block;
		width: 12px;
		flex: none;
	}

  @media (max-width: 640px) {
		.row {
			flex-wrap: wrap;
		}
	}
</style>
