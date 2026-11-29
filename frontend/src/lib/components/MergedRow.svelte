<script lang="ts">
  import SectionRow from "./SectionRow.svelte";
  import Tile from "./Tile.svelte";
  import type { WebItem } from "../api/client";
  import { SITE_ORDER } from "../query";
    import Skeleton from "../ui/Skeleton.svelte";

  let { items, status, error, hidden = 0, seeAllHref = "/see-all?source=merged", rulesHref = "/rules", onretry, onnavigate, tileHref, saveState, savedHref, onsave, onopen }: {
    items: WebItem[];
    status: "idle" | "loading" | "done" | "error";
    error?: string | null;
    hidden?: number;
    seeAllHref?: string;
    rulesHref?: string;
    onretry?: () => void;
    onnavigate?: (e: MouseEvent) => void;
    tileHref?: (item: WebItem) => string | undefined;
    saveState?: (item: WebItem) => "idle" | "queued" | "in_library";
    savedHref?: (item: WebItem) => string | undefined;
    onsave?: (item: WebItem) => void;
    onopen?: (item: WebItem) => void;
  } = $props();

  const SKELETONS = [0, 1, 2, 3, 4, 5, 6, 7];
  const letter = (source: string) => SITE_ORDER.find((s) => s.id === source)?.label[0] ?? source[0]?.toUpperCase() ?? "";
</script>

{#if status === "loading" || status === "idle"}
  <div aria-busy="true">
    <SectionRow thumbRatio={3 / 4} title="Latest from your sites" {seeAllHref}>
      {#each SKELETONS as s (s)}
        <Skeleton class="aspect-[3/4] bg-border" />
      {/each}
    </SectionRow>
  </div>
{:else}
  <SectionRow thumbRatio={3 / 4} title="Latest from your sites" {seeAllHref} {hidden} {rulesHref} {error} {onretry} {onnavigate}>
    {#if items.length === 0 && status === "done"}
      <p class="m-0 text-sm text-muted-foreground" style="flex: 1 1 100%">Nothing to show. The sites gave no posts, or rules hid them.</p>
    {:else}
      {#each items as item (item.source + ":" + item.post_id)}
        <Tile {item} badge={letter(item.source)} badgeIcon={item.source} href={tileHref?.(item)} saveState={saveState?.(item)} savedHref={savedHref?.(item)} onsave={() => onsave?.(item)} onopen={() => onopen?.(item)} />
      {/each}
    {/if}
  </SectionRow>
{/if}
