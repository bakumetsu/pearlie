<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import { player } from "./player.svelte";
  import { formatTime } from "./geometry";
  import { pipSupported, isPipActive, enterPip, exitPip, type PipVideo } from "./pip";
  import { getRouter } from "../ctx";
  import { linkClick } from "../router";

  const bcls = "d53-ibtn";

  const router = getRouter();
  let pipOk = $state(false);

  $effect(() => {
    const v = document.querySelector<HTMLVideoElement>("video[data-player]");
    if (v) pipOk = pipSupported(document, v as PipVideo);
  });

  const pct = $derived(player.duration > 0 ? (player.time / player.duration) * 100 : 0);

  function onPipClick(): void {
    const v = document.querySelector<HTMLVideoElement>("video[data-player]");
    if (!v) return;
    if (isPipActive(document, v as PipVideo)) {
      exitPip(document, v as PipVideo);
    } else {
      void enterPip(document, v as PipVideo);
    }
  }

  function onKeydown(e: KeyboardEvent): void {
    const t = e.target as HTMLElement;
    if (t.tagName === "INPUT" || t.tagName === "BUTTON") return;
    if (e.key === " ") {
      e.preventDefault();
      player.toggle();
    }
  }
</script>

{#if player.mode === "mini" && player.item !== null && !player.pip}
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
    <section class="ui-root d53-dock" aria-label="Mini player" onkeydown={onKeydown}>
    <div class="d53-spacer"></div>

    <a
      class="d53-title"
      href={player.item.href}
      onclick={(e: MouseEvent) => linkClick(e, router)}
    >
      {player.item.title}
    </a>

    <span class="d53-time">{formatTime(player.time)} / {formatTime(player.duration)}</span>

    <button
      class={bcls}
      aria-label="Previous video"
      disabled={!player.canPrev}
      onclick={() => player.prev()}
    >
      <Icon name="rewind" size={20} />
    </button>

    <button
      class={bcls}
      aria-label={player.playing ? "Pause" : "Play"}
      onclick={() => player.toggle()}
    >
      <Icon name={player.playing ? "pause" : "play"} size={20} />
    </button>

    <button
      class={bcls}
      aria-label="Next video"
      disabled={!player.canNext}
      onclick={() => player.next()}
    >
      <Icon name="fast-forward" size={20} />
    </button>

    {#if pipOk}
      <button class={bcls} aria-label="Picture in picture" onclick={onPipClick}>
        <Icon name="pip" size={20} />
      </button>
    {/if}

    <button class={bcls} aria-label="Close player" onclick={() => player.close()}>
      <Icon name="x" size={20} />
    </button>

    <div class="d53-progress" style="width: {pct}%"></div>
  </section>
{/if}

<style>
  /* Flag on (D-53). Old class names stay unused on this markup. */
  .d53-dock {
    position: fixed;
    left: var(--rail-w);
    right: 0;
    bottom: 0;
    height: 72px;
    z-index: 21;
    background: var(--card);
    border-top: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 0 8px;
    box-sizing: border-box;
    overflow: hidden;
  }

  @media (max-width: 1023.98px) {
    .d53-dock {
      bottom: 56px;
    }
  }
  .d53-spacer {
    width: 104px;
    flex-shrink: 0;
  }
  .d53-title {
    font-size: 13px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    color: var(--foreground);
    flex: 1;
    min-width: 0;
  }
  .d53-time {
    font-size: 12px;
    color: var(--muted-foreground);
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  @media (max-width: 479.98px) {
    .d53-time {
      display: none;
    }
  }
  .d53-ibtn {
    display: grid;
    place-items: center;
    width: 44px;
    min-width: 44px;
    height: 44px;
    min-height: 44px;
    padding: 0;
    border: 0;
    border-radius: 8px;
    background: transparent;
    color: var(--foreground);
    cursor: pointer;
    flex-shrink: 0;
  }
  .d53-ibtn:hover {
    background: var(--border);
  }
  .d53-ibtn:disabled {
    opacity: 0.4;
    cursor: default;
  }
  .d53-ibtn:disabled:hover {
    background: transparent;
  }
  .d53-ibtn:focus-visible,
  .d53-title:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }
  .d53-progress {
    position: absolute;
    bottom: 0;
    left: 0;
    height: 3px;
    background: var(--primary);
    transition: width 0.2s linear;
  }
</style>
