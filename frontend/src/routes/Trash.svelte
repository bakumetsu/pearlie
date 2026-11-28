<script lang="ts">
	import { onMount } from 'svelte';
	import Icon from '../lib/components/Icon.svelte';
	import type { IconName } from '../lib/components/Icon.svelte';
	import { getApi } from '../lib/api/client';
	import { createTrash } from '../lib/stores/trash.svelte';
	import { daysLeft, formatSize, sideOf } from '../lib/trash/format';
	import { resetAllGrids } from '../lib/stores/shared.svelte';
	import { shellEnabled } from '../lib/shell/nav';
	import Button from '../lib/ui/Button.svelte';
	import IconButton from '../lib/ui/IconButton.svelte';
	import Skeleton from '../lib/ui/Skeleton.svelte';
	import EmptyState from '../lib/ui/EmptyState.svelte';
	import AlertDialog from '../lib/ui/AlertDialog.svelte';
	import ListRow from '../lib/ui/ListRow.svelte';

	// Flag on (VITE_UI_SHELL): D-07 look in a .ui-root wrapper. Flag off: today's markup, untouched.
	const shell = shellEnabled();

	const trash = createTrash(getApi(), { onRestored: () => resetAllGrids() });

	let h1: HTMLHeadingElement;

	onMount(() => {
		h1.focus();
		trash.refresh();
	});

	function hueOf(id: string): number {
		let h = 0;
		for (const c of id) h = (h * 31 + c.charCodeAt(0)) % 360;
		return h;
	}

	function kindLabel(kind: string): string {
		return kind === 'series' ? 'Series' : kind === 'book' ? 'Book' : kind === 'video' ? 'Video' : 'Image';
	}

	function kindIcon(kind: string): IconName {
		switch (kind) {
			case 'image':
				return 'image';
			case 'video':
				return 'film';
			case 'book':
				return 'book';
			case 'series':
				return 'library';
			default:
				return 'image';
		}
	}
</script>

{#if shell}
	<div class="ui-root @container min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
		<div class="mx-auto flex w-full max-w-[960px] min-w-0 flex-col gap-2 px-4 py-4 lg:py-6">
			<div class="flex items-start justify-between gap-3 pr-[var(--sfw-clear,0px)]">
				<div>
					<h1 tabindex="-1" bind:this={h1} class="text-xl font-semibold outline-none max-lg:sr-only">Trash</h1>
					{#if trash.retentionDays !== null}
						<p class="m-0 text-sm text-muted-foreground">Deleted for good after {trash.retentionDays} days.</p>
					{/if}
				</div>
				{#if trash.loaded && trash.items.length > 0}
					<Button variant="destructive" aria-label="Empty trash" onclick={trash.askEmpty}>
						<Icon name="trash" size={16} />
						<span>Empty trash</span>
					</Button>
				{/if}
			</div>

			{#if trash.offline}
				<div class="flex items-center gap-2 rounded-md bg-destructive/15 px-3 py-2 text-[13px] text-destructive" role="status">
					<Icon name="alert" size={16} />
					<span>Offline, retrying</span>
				</div>
			{:else if trash.error}
				<div class="flex items-center gap-2 rounded-md bg-destructive/15 px-3 py-2 text-[13px] text-destructive" role="status">
					<Icon name="alert" size={16} />
					<span>{trash.error}</span>
				</div>
			{/if}

			{#if !trash.loaded}
				<Skeleton class="h-[76px] rounded-[10px]" />
				<Skeleton class="h-[76px] rounded-[10px]" />
				<Skeleton class="h-[76px] rounded-[10px]" />
			{:else if trash.items.length === 0}
				<EmptyState title="Trash is empty" text={`Deleted items stay here for ${trash.retentionDays ?? 7} days.`} />
			{:else}
				{#each trash.groups as g (g.group ?? g.items[0].token)}
					{#if g.group !== null && g.items.length > 1}
						<div class="mt-4 mb-1 flex min-h-11 items-center justify-between gap-2 text-xs text-muted-foreground">
							<span><b class="font-semibold text-foreground">{g.items.length} items</b> deleted together</span>
							<Button variant="ghost" class="bg-accent text-primary!" aria-label="Restore group" onclick={() => trash.restoreGroup(g.group as string)}>
								<Icon name="undo" size={16} />
								<span>Restore group</span>
							</Button>
						</div>
					{/if}
					<ul class="m-0 flex list-none flex-col gap-2 p-0">
						{#each g.items as t (t.token)}
							{@const left = daysLeft(t.expires_at)}
							<ListRow class="@[640px]:grid-cols-[56px_minmax(0,1fr)_110px_90px_130px_92px]">
								{#snippet thumb()}
									<div class="flex size-14 items-center justify-center rounded-lg text-white/85" style="background: hsl({hueOf(t.item.id)} 28% 30%)"><Icon name={kindIcon(t.item.kind)} size={24} /></div>
								{/snippet}
								<span class="truncate text-[15px] font-semibold" title={t.item.title}>{t.item.title}</span>
								<span class="flex flex-wrap gap-x-2 gap-y-0.5 text-xs text-muted-foreground @[640px]:hidden">
									<span class="text-foreground">{sideOf(t.item.kind)}</span>
									<span>{kindLabel(t.item.kind)}</span>
								</span>
								<span class="flex @[640px]:hidden">
									<span class={['inline-flex items-center gap-1 rounded-full px-2 text-xs', left < 3 ? 'bg-destructive/15 text-destructive' : 'text-muted-foreground']}>
										<Icon name="trash" size={12} />{left} {left === 1 ? 'day' : 'days'} left
									</span>
								</span>
								{#snippet cells()}
									<span class="hidden truncate text-xs whitespace-nowrap text-muted-foreground @[640px]:block"><span class="text-foreground">{sideOf(t.item.kind)}</span> {kindLabel(t.item.kind)}</span>
									<span class="hidden text-right text-xs tabular-nums text-muted-foreground @[640px]:block">{t.item.size_bytes == null ? '–' : formatSize(t.item.size_bytes)}</span>
									<span class="hidden @[640px]:flex">
										<span class={['inline-flex items-center gap-1 rounded-full px-2 text-xs whitespace-nowrap', left < 3 ? 'bg-destructive/15 text-destructive' : 'text-muted-foreground']}>
											<Icon name="trash" size={12} />{left} {left === 1 ? 'day' : 'days'} left
										</span>
									</span>
								{/snippet}
								{#snippet actions()}
									<IconButton icon="undo" iconSize={16} variant="outline" label={`Restore ${t.item.title}`} onclick={() => trash.restore(t.token)} />
									<IconButton icon="x" iconSize={16} variant="destructive" label={`Delete ${t.item.title} for good`} onclick={() => trash.askDelete(t.token)} />
								{/snippet}
							</ListRow>
							{#if trash.confirmingToken === t.token}
								<li class="flex flex-wrap items-center gap-2 rounded-[10px] border border-destructive bg-card px-3 py-2.5 text-sm" role="alert">
									<span class="min-w-[200px] flex-1">Delete <b>{t.item.title}</b> for good? The file is removed and cannot come back.</span>
									<Button variant="outline" onclick={trash.cancelDelete}>Cancel</Button>
									<Button variant="destructive" onclick={trash.confirmDelete}>Delete for good</Button>
								</li>
							{/if}
						{/each}
					</ul>
				{/each}
			{/if}
		</div>
		<AlertDialog
			bind:open={() => trash.confirming, (v) => { if (!v) trash.cancelEmpty(); }}
			title="Empty trash?"
			description={`${trash.items.length} ${trash.items.length === 1 ? 'item' : 'items'}${trash.totalBytes > 0 ? `, ${formatSize(trash.totalBytes)}` : ''} are deleted for good. This cannot be undone.`}
			confirmLabel="Empty trash"
			destructive
			onconfirm={trash.confirmEmpty}
		/>
	</div>
{:else}
<div class="content">
	<div class="top">
		<div>
			<h1 tabindex="-1" bind:this={h1}>Trash</h1>
			{#if trash.retentionDays !== null}
				<p class="muted">Deleted for good after {trash.retentionDays} days.</p>
			{/if}
		</div>
		{#if trash.loaded && trash.items.length > 0}
			<button class="btn danger" aria-label="Empty trash" onclick={trash.askEmpty}>
				<Icon name="trash" size={16} />
				<span>Empty trash</span>
			</button>
		{/if}
	</div>

	{#if trash.offline}
		<div class="offline" role="status">
			<Icon name="alert" size={16} />
			<span>Offline, retrying</span>
		</div>
	{:else if trash.error}
		<div class="offline" role="status">
			<Icon name="alert" size={16} />
			<span>{trash.error}</span>
		</div>
	{/if}

	{#if !trash.loaded}
		<div class="skel"></div>
		<div class="skel"></div>
		<div class="skel"></div>
	{:else if trash.items.length === 0}
		<div class="empty">
			<Icon name="trash" size={28} />
			<b>Trash is empty</b>
			<span>Deleted items stay here for {trash.retentionDays ?? 7} days.</span>
		</div>
	{:else}
		{#each trash.groups as g (g.group ?? g.items[0].token)}
			{#if g.group !== null && g.items.length > 1}
				<div class="eyebrow">
					<span><b>{g.items.length} items</b> deleted together</span>
					<button class="btn accent" aria-label="Restore group" onclick={() => trash.restoreGroup(g.group as string)}>
						<Icon name="undo" size={16} />
						<span>Restore group</span>
					</button>
				</div>
			{/if}
			<ul class="list">
				{#each g.items as t (t.token)}
					{@const left = daysLeft(t.expires_at)}
					<li class="row">
						<div class="plate" style="--h: {hueOf(t.item.id)}"><Icon name={kindIcon(t.item.kind)} size={24} /></div>
						<div class="text">
							<span class="title" title={t.item.title}>{t.item.title}</span>
							<span class="meta">
								<span class="side">{sideOf(t.item.kind)}</span>
								<span>{kindLabel(t.item.kind)}</span>
							</span>
							<span class="meta">
								<span class="dl" class:soon={left < 3}>
									<Icon name="trash" size={12} />{left} {left === 1 ? 'day' : 'days'} left
								</span>
							</span>
						</div>
						<span class="cell kind"><span class="side">{sideOf(t.item.kind)}</span> {kindLabel(t.item.kind)}</span>
						<span class="cell size">{t.item.size_bytes == null ? '–' : formatSize(t.item.size_bytes)}</span>
						<span class="cell left">
							<span class="dl" class:soon={left < 3}>
								<Icon name="trash" size={12} />{left} {left === 1 ? 'day' : 'days'} left
							</span>
						</span>
						<div class="actions">
							<button aria-label={`Restore ${t.item.title}`} onclick={() => trash.restore(t.token)}>
								<Icon name="undo" size={16} />
							</button>
							<button class="del" aria-label={`Delete ${t.item.title} for good`} onclick={() => trash.askDelete(t.token)}>
								<Icon name="x" size={16} />
							</button>
						</div>
					</li>
					{#if trash.confirmingToken === t.token}
						<li class="confirm" role="alert">
							<span class="t">Delete <b>{t.item.title}</b> for good? The file is removed and cannot come back.</span>
							<button class="btn" onclick={trash.cancelDelete}>Cancel</button>
							<button class="btn danger" onclick={trash.confirmDelete}>Delete for good</button>
						</li>
					{/if}
				{/each}
			</ul>
		{/each}
	{/if}
</div>

{#if trash.confirming}
	<div class="modal">
		<div class="dlg" role="alertdialog" aria-modal="true" aria-labelledby="empty-t">
			<b id="empty-t">Empty trash?</b>
			<p class="muted">
				{trash.items.length} {trash.items.length === 1 ? 'item' : 'items'}{trash.totalBytes > 0 ? `, ${formatSize(trash.totalBytes)}` : ''} are deleted for good. This cannot be undone.
			</p>
			<div class="dbtn">
				<button class="btn" onclick={trash.cancelEmpty}>Cancel</button>
				<button class="btn danger" onclick={trash.confirmEmpty}>Empty trash</button>
			</div>
		</div>
	</div>
{/if}
{/if}

<style>
	.content {
		container-type: inline-size;
		padding: 1.5rem var(--gutter);
		min-width: 0;
		display: flex;
		flex-direction: column;
		gap: var(--s-2);
	}

	.top {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: var(--s-3);
		padding-right: var(--sfw-clear);
	}

	h1 {
		font-size: 1.5rem;
		margin: 0 0 0.25rem;
		outline: none;
	}

	.muted {
		color: var(--muted);
		font-size: 0.875rem;
		margin: 0;
	}

	.offline {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		padding: 0.5rem 0.75rem;
		border-radius: var(--r-sm);
		background: var(--surface);
		border: 1px solid var(--line);
		font-size: 0.875rem;
	}

	.eyebrow {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--s-2);
		min-height: 44px;
		font-size: 0.75rem;
		color: var(--muted);
		margin-top: var(--s-2);
	}

	.eyebrow b {
		color: var(--text);
		font-weight: 600;
	}

	.btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 0.375rem;
		min-height: 44px;
		padding: 0 0.75rem;
		border: 1px solid var(--line);
		border-radius: var(--r-md);
		background: var(--surface);
		color: var(--text);
		font-size: 0.875rem;
		cursor: pointer;
	}

	.btn:hover {
		background: var(--line);
	}

	.danger {
		background: var(--danger-bg);
		color: var(--danger-fg);
		border-color: var(--danger-bg);
	}

	.accent {
		background: var(--accent-bg);
		color: var(--accent);
		border-color: var(--accent-bg);
	}

	button:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}

	.list {
		list-style: none;
		margin: 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		gap: var(--s-2);
	}

	.row {
		display: grid;
		grid-template-columns: 56px 1fr auto;
		gap: var(--s-3);
		align-items: center;
		background: var(--surface);
		border: 1px solid var(--line);
		border-radius: var(--r-md);
		padding: var(--s-3);
	}

	.plate {
		width: 56px;
		height: 56px;
		border-radius: var(--r-sm);
		display: flex;
		align-items: center;
		justify-content: center;
		color: rgb(255 255 255 / 0.85);
		background: hsl(var(--h) 28% 30%);
	}

	.text {
		display: flex;
		flex-direction: column;
		gap: 4px;
		min-width: 0;
	}

	.title {
		font-size: 0.9375rem;
		font-weight: 600;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.meta {
		display: flex;
		flex-wrap: wrap;
		gap: 2px 8px;
		font-size: 0.75rem;
		color: var(--muted);
	}

	.side {
		color: var(--text);
	}

	.dl {
		display: inline-flex;
		align-items: center;
		gap: 4px;
	}

	.dl.soon {
		color: var(--danger-fg);
		background: var(--danger-bg);
		border-radius: 10px;
		padding: 0 8px;
	}

	.actions {
		display: flex;
		gap: 4px;
	}

	.actions button {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 44px;
		height: 44px;
		border: 1px solid var(--line);
		background: transparent;
		border-radius: var(--r-md);
		cursor: pointer;
		color: var(--text);
	}

	.actions button:hover {
		background: var(--line);
	}

	.actions .del {
		color: var(--danger-fg);
	}

	.confirm {
		list-style: none;
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.5rem;
		background: var(--surface);
		border: 1px solid var(--danger-fg);
		border-radius: var(--r-md);
		padding: 0.5rem 0.75rem;
		font-size: 0.875rem;
	}

	.confirm .t {
		flex: 1 1 200px;
		max-width: var(--measure);
	}

	.cell {
		display: none;
		font-size: 0.75rem;
		color: var(--muted);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.size {
		font-variant-numeric: tabular-nums;
		text-align: right;
	}

	@container (min-width: 1000px) {
		.row {
			/* actions column: two 44px buttons + gap 4px */
			grid-template-columns: 56px minmax(0, 1fr) 140px 96px 140px calc(2 * 44px + 4px);
		}

		.cell {
			display: block;
		}

		.text .meta {
			display: none;
		}
	}

	.skel {
		height: 72px;
		background: var(--line);
		border-radius: var(--r-md);
	}

	.empty {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 6px;
		padding: 48px 0;
		text-align: center;
		color: var(--muted);
		font-size: 0.875rem;
	}

	.empty b {
		color: var(--text);
		font-size: 0.9375rem;
	}

	.modal {
		position: fixed;
		inset: 0;
		z-index: 900;
		background: rgb(0 0 0 / 0.65);
		display: flex;
		align-items: center;
		justify-content: center;
		padding: 16px;
	}

	.dlg {
		width: min(360px, 100%);
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-lg, var(--r-md));
		padding: 20px;
		display: flex;
		flex-direction: column;
		gap: 10px;
	}

	.dlg b {
		font-size: 1.0625rem;
	}

	.dbtn {
		display: flex;
		justify-content: flex-end;
		gap: 8px;
		margin-top: 6px;
	}
</style>
