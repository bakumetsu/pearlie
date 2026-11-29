<script lang="ts">
	import Rail from "./Rail.svelte";
	import BookPill from "./BookPill.svelte";
	import BookList from "./BookList.svelte";
	import BottomCard from "./BottomCard.svelte";
	import ThumbStrip from "./ThumbStrip.svelte";

	import SettingsPopover from "./SettingsPopover.svelte";
	import HelpSheet from "./HelpSheet.svelte";

	import type { Mode, Fit, Dir, Turn } from "./pages";
	import type { LibraryItem } from "../api/client";
	import type { SaveSlot } from "./saveSlot";

	type Props = {
		hidden: boolean;
		bottomAway?: boolean;
		popover: null | "settings" | "books" | "help";
		thumbsOpen: boolean;
		fullscreen: boolean;
		mode: Mode;
		fit: Fit;
		dir: Dir;
		turn: Turn;
		zoom: number;
		count: number;
		shown: number[];
		thumbTpl: string | null;
		wide?: Set<number>;
		title: string;
		index: number;
		total: number;
		hasSeries: boolean;
		books: LibraryItem[];
		bookId: string;
		notice: string | null;
		onback: () => void;
		onsettings: () => void;
		onfit: () => void;
		onmode: () => void;
		onfullscreen: () => void;
		onhelp: () => void;
		onprev: () => void;
		onnext: () => void;
		onlist: () => void;
		onjump: (n: number) => void;
		onthumbs: () => void;
		onzoomin: () => void;
		onzoomout: () => void;
		onzoomreset: () => void;
		onsetmode: (m: Mode) => void;
		onsetfit: (f: Fit) => void;
		onsetdir: (d: Dir) => void;
		onsetturn: (t: Turn) => void;
		onpick: (book: LibraryItem) => void;
		onclosepopover: () => void;
		onhover: (v: boolean) => void;
		onfocus: (v: boolean) => void;
		save?: SaveSlot;
	};

	let {
		hidden,
		bottomAway = false,
		popover,
		thumbsOpen,
		fullscreen,
		mode,
		fit,
		dir,
		turn,
		zoom,
		count,
		shown,
		thumbTpl,
		wide = new Set<number>(),
		title,
		index,
		total,
		hasSeries,
		books,
		bookId,
		notice,
		onback,
		onsettings,
		onfit,
		onmode,
		onfullscreen,
		onhelp,
		onprev,
		onnext,
		onlist,
		onjump,
		onthumbs,
		onzoomin,
		onzoomout,
		onzoomreset,
		onsetmode,
		onsetfit,
		onsetdir,
		onsetturn,
		onpick,
		onclosepopover,
		onhover,
		onfocus,
		save,
	}: Props = $props();
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
	class="controls"
	class:is-hidden={hidden}
	inert={hidden}
	onpointerenter={() => onhover(true)}
	onpointerleave={() => onhover(false)}
	onfocusin={() => onfocus(true)}
	onfocusout={() => onfocus(false)}
>
	{#if hasSeries && total > 1}
		<BookPill {title} {index} {total} {onprev} {onnext} {onlist} />
	{/if}
	<Rail {fit} {mode} {fullscreen} settingsOpen={popover === "settings"} {zoom} {hidden} {onback} {onsettings} {onfit} {onmode} {onfullscreen} {onhelp} {onzoomin} {onzoomout} {onzoomreset} {save} />
	<BottomCard away={bottomAway} {count} {shown} {dir} {thumbsOpen} {onjump} {onthumbs} />
	{#if thumbsOpen}
		<ThumbStrip {count} {shown} template={thumbTpl} {wide} {onjump} />
	{/if}
	{#if popover === "books"}
		<BookList {books} currentId={bookId} {notice} {onpick} onclose={onclosepopover} />
	{/if}
	{#if popover === "settings"}
		<SettingsPopover {mode} {fit} {dir} {turn} onmode={onsetmode} onfit={onsetfit} ondir={onsetdir} onturn={onsetturn} onclose={onclosepopover} />
	{/if}
	{#if popover === "help"}
		<HelpSheet onclose={onclosepopover} />
	{/if}
</div>

<style>
	.controls { position: absolute; inset: 0; pointer-events: none; transition: opacity 180ms ease-out; container-type: inline-size; }
	.controls > :global(*) { pointer-events: auto; }
	.is-hidden { opacity: 0; }
	@media (prefers-reduced-motion: reduce) { .controls { transition: none; } }
</style>
