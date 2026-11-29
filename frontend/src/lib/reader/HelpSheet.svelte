<script lang="ts">
  import { trapFocus } from "./focus";
  import Icon from "../components/Icon.svelte";
  import Dialog from "../ui/Dialog.svelte";

  interface Props {
    onclose: () => void;
  }

  let { onclose }: Props = $props();

  const keys = [
    ["← / →", "Turn page (follows direction)"],
    ["Space / Shift+Space", "Next / previous page"],
    ["PageDown / PageUp", "Next / previous page"],
    ["Home / End", "First / last page"],
    ["[ / ]", "Previous / next book"],
    ["b", "Book list"],
    ["s", "View settings"],
    ["f", "Step fit"],
    ["m", "Step mode"],
    ["1 2 3", "Single / spread / scroll"],
    ["Shift+F", "Fullscreen"],
    ["t", "Thumbnails"],
    ["- + 0", "Zoom out / in / reset"],
    ["h", "Hide or show controls"],
    ["r", "Reading direction"],
    ["?", "This help"],
    ["Esc", "Close / leave"],
  ] as const;

  // Flag on (D-54): the ui/Dialog primitive (scrim, focus trap, aria-modal). The capture-phase
  // Escape handler below is the only one that fires: it keeps the Dialog and the reader key handler out.
  let open = $state(true);
  $effect(() => {
    if (!open) onclose();
  });

  function onKeydown(e: KeyboardEvent) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onclose();
    }
  }

  $effect(() => {
    window.addEventListener("keydown", onKeydown, true);
    return () => window.removeEventListener("keydown", onKeydown, true);
  });
</script>

  <Dialog bind:open title="Keyboard shortcuts" class="d54-help z-[1100]! w-[min(460px,92vw)]! max-h-[calc(100dvh-32px)] overflow-y-auto">
    <button class="d54-close" aria-label="Close" onclick={() => onclose()}>
      <Icon name="x" size={20} />
    </button>
    <table class="d54-table">
      <tbody>
        {#each keys as [key, desc] (key)}
          <tr>
            <td class="d54-key">{key}</td>
            <td class="d54-desc">{desc}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </Dialog>

<style>
  button {
    min-width: 44px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: none;
    border: none;
    border-radius: var(--r-md, 10px);
    cursor: pointer;
    color: var(--text, #ECECEF);
    padding: 0;
  }

  button:hover {
    background: var(--line, #26262B);
  }

  :focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }

  table {
    width: 100%;
    border-collapse: collapse;
  }

  td {
    padding: 4px 0;
    vertical-align: top;
    font-size: var(--t-13, 13px);
  }

  .key {
    font-family: ui-monospace, Consolas, monospace;
    color: var(--accent, #7FB0FF);
    white-space: nowrap;
    padding-right: 16px;
  }

  .desc {
    color: var(--t-13, var(--muted));
  }

  .d54-close {
    position: absolute;
    top: 8px;
    right: 8px;
    min-width: 44px;
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    background: transparent;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    color: var(--foreground);
    padding: 0;
  }

  .d54-close:hover {
    background: var(--border);
  }

  .d54-close:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }

  .d54-table {
    width: 100%;
    border-collapse: collapse;
  }

  .d54-table td {
    padding: 4px 0;
    vertical-align: top;
    font-size: 13px;
  }

  .d54-table td.d54-key {
    font-family: ui-monospace, Consolas, monospace;
    color: var(--primary);
    white-space: nowrap;
    padding-right: 16px;
  }

  .d54-table td.d54-desc {
    color: var(--foreground);
    white-space: normal;
    overflow-wrap: anywhere;
  }
</style>
