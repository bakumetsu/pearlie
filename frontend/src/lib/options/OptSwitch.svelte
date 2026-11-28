<script lang="ts">
	import { shellEnabled } from "../shell/nav";
	import OldSwitch from "../components/Switch.svelte";
	import UiSwitch from "../ui/Switch.svelte";

	// Flag on (VITE_UI_SHELL): the D-07 Switch primitive. Flag off: today's Switch, unchanged.
	let {
		checked,
		label,
		onclick,
		disabled = false
	}: { checked: boolean; label: string; onclick: () => void; disabled?: boolean } = $props();
</script>

{#if shellEnabled()}
	<UiSwitch {checked} {label} {onclick} {disabled} />
{:else}
	<OldSwitch {checked} {label} {onclick} {disabled} />
{/if}
