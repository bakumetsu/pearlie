<script lang="ts">
  import { AlertDialog } from "bits-ui";
  import type { Snippet } from "svelte";
  import { buttonVariants } from "./variants";

  let {
    open = $bindable(false),
    title,
    description = "",
    confirmLabel = "",
    cancelLabel = "Cancel",
    destructive = false,
    onconfirm = () => {},
    icon,
    children,
    actions,
    escapeCloses = true,
  }: {
    open?: boolean;
    title: string;
    description?: string;
    confirmLabel?: string;
    cancelLabel?: string;
    destructive?: boolean;
    onconfirm?: () => void;
    // Optional title icon, body and a footer that replaces Cancel/Confirm (its buttons do not close the dialog).
    icon?: Snippet;
    children?: Snippet;
    actions?: Snippet;
    escapeCloses?: boolean;
  } = $props();
</script>

<!-- Focus is trapped, Escape cancels (unless escapeCloses is false), an outside tap does not close it (an alert needs an answer). -->
<AlertDialog.Root bind:open>
  <AlertDialog.Overlay class="fixed inset-0 z-[1000] bg-scrim backdrop-blur-[6px]" />
  <AlertDialog.Content
    interactOutsideBehavior="ignore"
    escapeKeydownBehavior={escapeCloses ? "close" : "ignore"}
    class="fixed left-1/2 top-1/2 z-[1010] w-[min(420px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 rounded-lg border border-input bg-popover p-5 text-popover-foreground shadow-[var(--shadow-float)]"
  >
    <AlertDialog.Title class="flex items-center gap-2 text-base font-semibold">
      {@render icon?.()}{title}
    </AlertDialog.Title>
    {#if description}<AlertDialog.Description class="mt-1 text-muted-foreground">{description}</AlertDialog.Description>{/if}
    {#if children}<div class="mt-3">{@render children()}</div>{/if}
    {#if actions}
      <div class="mt-4 flex justify-end gap-2">{@render actions()}</div>
    {:else}
      <div class="mt-4 flex justify-end gap-2">
        <AlertDialog.Cancel class={buttonVariants({ variant: "outline" })}>{cancelLabel}</AlertDialog.Cancel>
        <AlertDialog.Action class={buttonVariants({ variant: destructive ? "destructive" : "default" })} onclick={onconfirm}
          >{confirmLabel}</AlertDialog.Action
        >
      </div>
    {/if}
  </AlertDialog.Content>
</AlertDialog.Root>
