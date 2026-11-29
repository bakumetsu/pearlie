<script lang="ts">
  import type { Snippet } from "svelte";
  import TopTabBar from "./TopTabBar.svelte";
  import PhoneTopBar from "./PhoneTopBar.svelte";
  import PhoneBottomBar from "./PhoneBottomBar.svelte";
  import ToastRegion from "./ToastRegion.svelte";
  import { hidesBars } from "./nav";

  // Today's screens stay outside .(only the bars and toast region carry it).
  let {
    current,
    queueBadge,
    onnavigate,
    onback = () => history.back(),
    children,
  }: { current: string; queueBadge?: number; onnavigate: (e: MouseEvent) => void; onback?: () => void; children: Snippet } = $props();

  const bars = $derived(!hidesBars(current));
</script>

<div class="min-h-dvh" data-shell>
  {#if bars}
    <TopTabBar {current} {queueBadge} {onnavigate} {onback} />
    <PhoneTopBar {current} {onback} />
    <PhoneBottomBar {current} {queueBadge} {onnavigate} />
  {/if}
  <div class={bars ? "pt-12 pb-14 lg:pb-0" : ""}>
    {@render children()}
  </div>
  <ToastRegion {bars} />
</div>
