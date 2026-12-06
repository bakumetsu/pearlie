<script lang="ts">
  import { Popover } from "bits-ui";
  import type { Snippet } from "svelte";
  import { buttonVariants } from "../ui/variants";
  import { cn } from "$lib/utils";

  // A bar button that opens a panel. Escape and outside tap close it and focus returns to the button.
  let {
    open = $bindable(false),
    label,
    trigger,
    children,
    class: className = "",
  }: { open?: boolean; label: string; trigger: Snippet; children: Snippet; class?: string } = $props();

  let content: HTMLElement | null = $state(null);

  // Focus the checked or pressed control first, else the first enabled one.
  function focusFirst(e: Event) {
    e.preventDefault();
    const el =
      content?.querySelector<HTMLElement>('[aria-checked="true"]:not(:disabled), [aria-pressed="true"]:not(:disabled)') ??
      content?.querySelector<HTMLElement>("button:not(:disabled), input:not(:disabled), select:not(:disabled)");
    el?.focus({ preventScroll: true });
  }
</script>

<!-- The header hides on scroll; the panel goes with it. -->
<svelte:window onscroll={() => { if (open) open = false; }} />

<Popover.Root bind:open>
  <Popover.Trigger
    aria-label={label}
    title={label}
    class={cn(buttonVariants({ variant: "pill", size: "icon" }), "relative data-[state=open]:border-primary data-[state=open]:text-primary")}
    >{@render trigger()}</Popover.Trigger
  >
  <Popover.Content
    bind:ref={content}
    sideOffset={8}
    align="end"
    collisionPadding={8}
    onOpenAutoFocus={focusFirst}
    class={cn("z-30 w-[300px] max-w-[calc(100vw-16px)] rounded-lg border border-input bg-popover p-4 text-popover-foreground shadow-[var(--shadow-float)] motion-safe:animate-in motion-safe:fade-in", className)}
    >{@render children()}</Popover.Content
  >
</Popover.Root>
