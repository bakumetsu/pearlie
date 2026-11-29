<script lang="ts">
	import UiSwitch from "../ui/Switch.svelte";

	let {
		checked,
		label,
		onclick,
		disabled = false
	}: { checked: boolean; label: string; onclick: () => void; disabled?: boolean } = $props();
</script>


	<UiSwitch {checked} {label} {onclick} {disabled} />

