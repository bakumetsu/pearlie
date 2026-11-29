<script lang="ts">
	import { onMount } from 'svelte';
	import Icon from '../lib/components/Icon.svelte';
	import type { IconName } from '../lib/components/Icon.svelte';
	import { getApi } from '../lib/api/client';
	import { createTrash } from '../lib/stores/trash.svelte';
	import { daysLeft, formatSize, sideOf } from '../lib/trash/format';
	import { resetAllGrids } from '../lib/stores/shared.svelte';
	import Button from '../lib/ui/Button.svelte';
	import IconButton from '../lib/ui/IconButton.svelte';
	import Skeleton from '../lib/ui/Skeleton.svelte';
	import EmptyState from '../lib/ui/EmptyState.svelte';
	import AlertDialog from '../lib/ui/AlertDialog.svelte';
	import ListRow from '../lib/ui/ListRow.svelte';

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

	<div class="ui-root @container min-h-[calc(100dvh-6.5rem)] bg-background text-foreground lg:min-h-[calc(100dvh-3rem)]">
		<div class="mx-auto flex w-full max-w-[960px] min-w-0 flex-col gap-2 px-4 py-4 lg:py-6">
			<div class="flex items-start justify-between gap-3">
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

<style>
	h1 {
		font-size: 1.5rem;
		margin: 0 0 0.25rem;
		outline: none;
	}

	button:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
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
</style>
