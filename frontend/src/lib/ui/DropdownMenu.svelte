<script lang="ts">
  import { DropdownMenu } from "bits-ui";
  import type { Snippet } from "svelte";
  import { menuItemClass, menuPanelClass } from "./variants";
  import { cn } from "$lib/utils";

  type Option = { value: string; label: string };
  let {
    value = $bindable(""),
    values = $bindable([]),
    multiple = false,
    options,
    label,
    trigger,
    onchange,
    onvalues,
    align = "start",
    class: className = "",
  }: {
    value?: string;
    values?: string[];
    multiple?: boolean;
    options: Option[];
    label: string;
    trigger: Snippet<[string]>;
    onchange?: (v: string) => void;
    onvalues?: (v: string[]) => void;
    align?: "start" | "center" | "end";
    class?: string;
  } = $props();
  const current = $derived(
    multiple
      ? options.filter((o) => values.includes(o.value)).map((o) => o.label).join(", ")
      : (options.find((o) => o.value === value)?.label ?? ""),
  );

  function toggle(v: string, on: boolean) {
    values = on ? [...values.filter((x) => x !== v), v] : values.filter((x) => x !== v);
    onvalues?.(values);
  }
</script>

<!-- Menu button. Default: radio items. `multiple`: checkbox items, the menu stays open on a pick.
     Arrows, Home, End move; Escape and outside tap close. -->
<DropdownMenu.Root>
  <DropdownMenu.Trigger
    aria-label={label}
    class={cn(
      "inline-flex h-11 min-w-11 items-center justify-center gap-2 rounded-md border border-input bg-card px-3 hover:bg-border focus-visible:outline-2 focus-visible:outline-ring",
      className,
    )}>{@render trigger(current)}</DropdownMenu.Trigger
  >
  <DropdownMenu.Content sideOffset={6} {align} collisionPadding={8} class={cn(menuPanelClass, "static z-30")}>
    {#if multiple}
      {#each options as o (o.value)}
        <DropdownMenu.CheckboxItem
          checked={values.includes(o.value)}
          closeOnSelect={false}
          onCheckedChange={(c) => toggle(o.value, c)}
          class={cn(menuItemClass, "justify-between data-[highlighted]:bg-border")}
        >
          {#snippet children({ checked })}
            <span aria-checked={checked} class="contents">{o.label}{#if checked}<span aria-hidden="true">✓</span>{/if}</span>
          {/snippet}
        </DropdownMenu.CheckboxItem>
      {/each}
    {:else}
      <DropdownMenu.RadioGroup bind:value onValueChange={(v) => onchange?.(v)}>
        {#each options as o (o.value)}
          <DropdownMenu.RadioItem value={o.value} class={cn(menuItemClass, "data-[highlighted]:bg-border")}>
            {#snippet children({ checked })}
              <span aria-checked={checked} class="contents">{o.label}</span>
            {/snippet}
          </DropdownMenu.RadioItem>
        {/each}
      </DropdownMenu.RadioGroup>
    {/if}
  </DropdownMenu.Content>
</DropdownMenu.Root>
