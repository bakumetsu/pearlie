<script lang="ts">
  import type { Pill, SiteId } from "../query";
  import { PILLS, SITE_ORDER, toggleSiteIn } from "../query";
  import Icon from "./Icon.svelte";
  import Sheet from "../ui/Sheet.svelte";
  import Button from "../ui/Button.svelte";

  let {
    pill,
    sites,
    hidden = [],
    onpill,
    onsites,
    onclear,
    onclose,
    phone = false,
  }: {
    pill: Pill;
    sites: SiteId[];
    hidden?: readonly string[];
    onpill: (p: Pill) => void;
    onsites: (s: SiteId[]) => void;
    onclear: () => void;
    onclose: () => void;
    /** The panel is a bottom sheet on a phone, a side sheet elsewhere. */
    phone?: boolean;
  } = $props();

  let open = $state(true);
  $effect(() => {
    if (!open) onclose();
  });
</script>

<!-- Sheet renders in place, outside the shell's .ui-root bars: this wrapper gives it the tokens. The shell bars sit at z 900 above the Sheet: the sheet stops at the 48 px top bar (side) or the 56 px bottom bar (phone). -->
<div class="ui-root contents">
<Sheet bind:open title="Filters" side={phone ? "bottom" : "right"} class={phone ? "bottom-14" : "top-12 bottom-0"}>
  <Button variant="ghost" size="icon" class="absolute right-2 top-2 rounded-full" aria-label="Close" onclick={onclose}><Icon name="x" size={20} /></Button>
  <h3 class="mb-2 mt-3 text-sm font-semibold text-muted-foreground!">Scope</h3>
  <div class="flex flex-wrap gap-2" data-testid="scope-opts">
    {#each PILLS as p (p.id)}
      <Button variant="pill" class="px-4" aria-pressed={pill === p.id} onclick={() => onpill(p.id)}>{p.label}</Button>
    {/each}
  </div>
  <h3 class="mb-2 mt-4 text-sm font-semibold text-muted-foreground!">Sites</h3>
  <div class="flex flex-wrap gap-2" data-testid="site-opts">
    {#each SITE_ORDER.filter((d) => !hidden.includes(d.id)) as s (s.id)}
      <Button variant="pill" class="px-4" aria-pressed={sites.includes(s.id)} onclick={() => onsites(toggleSiteIn(sites, s.id))}>{s.label}</Button>
    {/each}
  </div>
  <div class="mt-5 flex gap-2">
    <Button variant="outline" class="flex-1" onclick={onclear}>Clear all</Button>
    <Button variant="default" class="flex-1" onclick={onclose}>Done</Button>
  </div>
</Sheet>
</div>
