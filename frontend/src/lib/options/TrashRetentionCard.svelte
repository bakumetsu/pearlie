<script lang="ts">
	import { untrack } from "svelte";
	import { options } from "../stores/options.svelte";
	import type { OptionsStore } from "../stores/options.svelte";
	import { getApi } from "../api/client";
	import type { Api, TrashRoot } from "../api/client";
	import UiAlertDialog from "../ui/AlertDialog.svelte";

	let {
		store = options,
		api = getApi(),
	}: {
		store?: OptionsStore;
		api?: Api;
	} = $props();

	const current = $derived(store.values?.trash_retention_days ?? 7);

	let draft = $state<number | string>(untrack(() => current));
	let error: string = $state("");
	let dialogOpen = $state(false);
	let dialogDays = $state(0);
	let dialogCount = $state(0);

	let roots: TrashRoot[] = $state([]);

	$effect(() => {
		const ctl = new AbortController();
		Promise.resolve().then(() => api.trashStatus(ctl.signal)).then(
			(st) => { roots = st.roots; },
			() => {},
		);
		return () => ctl.abort();
	});

	const badRoots = $derived(roots.filter((r) => r.state !== "ok"));

	function rootHint(r: TrashRoot): string {
		return r.state === "other_volume"
			? `${r.stash_path} is on another drive, so deleted items cannot go to the Trash folder there.`
			: `${r.stash_path} cannot be reached, so deleting items there will fail.`;
	}

	let inputEl: HTMLInputElement | undefined = $state();
	let cancelBtn: HTMLButtonElement | undefined = $state();
	let deleteBtn: HTMLButtonElement | undefined = $state();
	let previouslyFocused: HTMLElement | null = $state(null);

	$effect(() => {
		if (error || dialogOpen) return;
		draft = current;
	});

	$effect(() => {
		if (dialogOpen) cancelBtn?.focus();
	});

	async function handleChange(e: Event) {
		const input = e.target as HTMLInputElement;
		const n = Number(input.value);
		if (!Number.isInteger(n) || n < 1 || n > 365) {
			error = "Enter a whole number from 1 to 365";
			input.value = String(current);
			draft = current;
			return;
		}
		error = "";
		if (n === current) return;
		if (n > current) {
			store.set({ trash_retention_days: n });
			return;
		}
		let count: number;
		try {
			const res = await api.purgePreview(n);
			count = res.count;
		} catch {
			error = "Could not check how many items would be deleted";
			input.value = String(current);
			draft = current;
			return;
		}
		if (count === 0) {
			store.set({ trash_retention_days: n });
			return;
		}
		dialogDays = n;
		dialogCount = count;
		previouslyFocused = document.activeElement as HTMLElement;
		dialogOpen = true;
	}

	function closeDialog() {
		dialogOpen = false;
		draft = current;
		if (inputEl) inputEl.value = String(current);
		if (previouslyFocused) previouslyFocused.focus();
	}

	function confirmDelete() {
		store.set({ trash_retention_days: dialogDays, confirm_purge: true });
		dialogOpen = false;
		if (previouslyFocused) previouslyFocused.focus();
	}

	function onDialogKeydown(e: KeyboardEvent) {
		if (e.key === "Escape") {
			e.preventDefault();
			closeDialog();
			return;
		}
		if (e.key === "Tab") {
			e.preventDefault();
			const focusable: HTMLElement[] = [];
			if (cancelBtn) focusable.push(cancelBtn);
			if (deleteBtn) focusable.push(deleteBtn);
			if (focusable.length === 0) return;
			const idx = focusable.indexOf(document.activeElement as HTMLElement);
			let next: number;
			if (e.shiftKey) {
				next = idx <= 0 ? focusable.length - 1 : idx - 1;
			} else {
				next = (idx + 1) % focusable.length;
			}
			focusable[next]?.focus();
		}
	}
</script>

<section class="card">
	<h2 class="card-title">Trash retention</h2>
	<p class="hint">Days to keep deleted items before they are removed</p>
	<div class="row">
		<label for="trash-retention-days">Retention days</label>
		<input
			id="trash-retention-days"
			type="number"
			inputmode="numeric"
			min={1}
			max={365}
			step={1}
			data-testid="trash-retention"
			aria-label="Retention days"
			bind:this={inputEl}
			value={draft}
			onchange={handleChange}
		/>
	</div>
	{#if error}<span class="err" role="alert">{error}</span>{/if}
	{#each badRoots as r (r.index)}
		<p class="hint root-hint" data-testid="trash-root-hint">{rootHint(r)}</p>
	{/each}
</section>

<UiAlertDialog
	bind:open={() => dialogOpen, (v) => { if (!v && dialogOpen) closeDialog(); }}
	title={`Delete ${dialogCount} item${dialogCount === 1 ? "" : "s"} now?`}
	description={`Retention drops to ${dialogDays} days. Items in the Trash older than that are deleted now.`}
	confirmLabel="Delete"
	destructive
	onconfirm={confirmDelete}
/>

<style>
	#trash-retention-days {
		appearance: textfield;
		-moz-appearance: textfield;
	}

	#trash-retention-days::-webkit-inner-spin-button,
	#trash-retention-days::-webkit-outer-spin-button {
		-webkit-appearance: none;
		margin: 0;
	}
</style>
