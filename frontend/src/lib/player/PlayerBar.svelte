<script lang="ts">
  import Icon from "../components/Icon.svelte";
  import GearMenu from "./GearMenu.svelte";
  import { player } from "./player.svelte";
  import { formatTime } from "./geometry";
  import { pipSupported, isPipActive, enterPip, exitPip, type PipVideo } from "./pip";
  import { onMount } from "svelte";
  import { shellEnabled } from "../shell/nav";

  // Flag on (D-53): D-07 card bar, 44 px icon buttons, accent play, narrow 3-row wrap. Flag off: today's look.
  const shell = shellEnabled();
  const bcls = shell ? "d53-ibtn" : "btn";
  const pcls = shell ? "d53-ibtn d53-play" : "btn";
  const seekPct = $derived(player.duration ? Math.min(100, (player.time / player.duration) * 100) : 0);

  let { compact = false, fullscreen = false }: { compact?: boolean; fullscreen?: boolean } = $props();

  let video: HTMLVideoElement | null = $state(null);

  onMount(() => {
    video = document.querySelector<HTMLVideoElement>("video[data-player]");
  });

  const pipOk = $derived(video !== null && pipSupported(document, video as PipVideo));

  function onPipClick(): void {
    const v = document.querySelector<HTMLVideoElement>("video[data-player]");
    if (!v) return;
    if (isPipActive(document, v as PipVideo)) {
      exitPip(document, v as PipVideo);
    } else {
      void enterPip(document, v as PipVideo);
    }
  }

  function onFullscreenClick(): void {
    if (fullscreen) {
      const exit =
        document.exitFullscreen ??
        (document as { webkitExitFullscreen?: () => Promise<void> }).webkitExitFullscreen;
      const p = exit?.call(document);
      if (p) void p.catch(() => {});
      return;
    }
    const root = document.querySelector<HTMLElement>("[data-player-root]");
    if (root) {
      const webkit = (root as { webkitRequestFullscreen?: () => Promise<void> }).webkitRequestFullscreen;
      if (typeof root.requestFullscreen === "function" || typeof webkit === "function") {
        const p = typeof root.requestFullscreen === "function" ? root.requestFullscreen() : webkit?.call(root);
        if (p) void p.catch(() => {});
        return;
      }
    }
    const v = document.querySelector<HTMLVideoElement>("video[data-player]");
    if (!v) return;
    const pv =
      v.requestFullscreen?.() ??
      (v as { webkitEnterFullscreen?: () => Promise<void> }).webkitEnterFullscreen?.();
    if (pv) void pv.catch(() => {});
  }

</script>

{#snippet transport()}
  <button class={bcls} aria-label="Previous video" disabled={!player.canPrev} onclick={() => player.prev()}>
    <Icon name="rewind" size={20} />
  </button>
  <button
    class={bcls}
    aria-label="Back 10 seconds"
    title="Back 10 seconds"
    disabled={!player.duration || player.failed}
    onclick={() => player.skip(-10)}
  >
    <Icon name="replay-10" size={20} />
  </button>
  <button
    class={pcls}
    aria-label={player.playing ? "Pause" : "Play"}
    onclick={() => player.toggle()}
  >
    <Icon name={player.playing ? "pause" : "play"} size={20} />
  </button>
  <button
    class={bcls}
    aria-label="Forward 10 seconds"
    title="Forward 10 seconds"
    disabled={!player.duration || player.failed}
    onclick={() => player.skip(10)}
  >
    <Icon name="forward-10" size={20} />
  </button>
  <button class={bcls} aria-label="Next video" disabled={!player.canNext} onclick={() => player.next()}>
    <Icon name="fast-forward" size={20} />
  </button>
{/snippet}

{#snippet seekrow()}
  <input
    class={shell ? "d53-seek" : "seek"}
    style={shell ? `--p:${seekPct}%` : undefined}
    type="range"
    min={0}
    max={player.duration || 0}
    step={0.1}
    value={player.time}
    aria-label="Seek"
    oninput={(e) => player.seek(Number((e.target as HTMLInputElement).value))}
  />

  <span class={shell ? "d53-time" : "time"}>{formatTime(player.time)} / {formatTime(player.duration)}</span>
{/snippet}

{#snippet utility()}
  <button
    class={bcls}
    aria-label={player.muted ? "Unmute" : "Mute"}
    onclick={() => player.toggleMute()}
  >
    <Icon name={player.muted ? "volume-x" : "volume"} size={20} />
  </button>

  {#if !compact}
    <input
      class={shell ? "d53-vol" : "vol"}
      style={shell ? `--p:${player.volume * 100}%` : undefined}
      type="range"
      min={0}
      max={1}
      step={0.05}
      value={player.volume}
      aria-label="Volume"
      oninput={(e) => player.setVolume(Number((e.target as HTMLInputElement).value))}
    />
  {/if}

  {#if pipOk}
    <button class={bcls} aria-label="Picture in picture" onclick={onPipClick}>
      <Icon name="pip" size={20} />
    </button>
  {/if}

  {#if !compact}
    <GearMenu />
  {/if}

  <button class={bcls} aria-label={fullscreen ? "Exit fullscreen" : "Fullscreen"} onclick={onFullscreenClick}>
    <Icon name={fullscreen ? "minimize" : "maximize"} size={20} />
  </button>
{/snippet}

<div class={shell ? "ui-root d53-wrap" : "bar-wrap"}>
<div class={shell ? "d53-bar" : "bar"} role="group" aria-label="Player controls">
  {#if shell}
    <div class="d53-tp">{@render transport()}</div>
    <div class="d53-seekrow">{@render seekrow()}</div>
    <div class="d53-ut">{@render utility()}</div>
  {:else}
    {@render transport()}
    {@render seekrow()}
    {@render utility()}
  {/if}
</div>
</div>

<style>
  .bar-wrap {
    container-type: inline-size;
    width: 100%;
  }
  .bar {
    position: relative;
    display: flex;
    align-items: center;
    gap: var(--s-1);
    padding: var(--s-1) var(--s-2);
    background: var(--surface);
    border-top: 1px solid var(--line);
    border-radius: var(--r-sm);
    width: 100%;
    box-sizing: border-box;
  }

  .btn {
    display: flex;
    align-items: center;
    justify-content: center;
    min-width: 44px;
    min-height: 44px;
    background: transparent;
    border: none;
    border-radius: var(--r-sm);
    color: var(--text);
    cursor: pointer;
    padding: 0;
  }

  .btn:hover {
    background: var(--line);
  }

  .seek {
    flex: 1;
    min-width: 60px;
    accent-color: var(--accent);
  }

  .vol {
    width: 64px;
    accent-color: var(--accent);
  }

  @container (max-width: 679px) {
    .vol {
      display: none;
    }
  }

  .time {
    font-size: var(--t-12);
    color: var(--muted);
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .btn:disabled {
    opacity: 0.4;
    cursor: default;
  }

  /* Flag on (D-53). Old class names stay unused on this markup. */
  .d53-wrap {
    container-type: inline-size;
    width: 100%;
    position: relative;
    background: transparent;
  }
  .d53-bar {
    display: flex;
    align-items: center;
    gap: 2px;
    padding: 4px 8px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    width: 100%;
    box-sizing: border-box;
    position: relative;
  }
  .d53-tp,
  .d53-ut,
  .d53-seekrow {
    display: contents;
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
  .d53-play,
  .d53-play:hover {
    background: var(--primary);
    color: var(--primary-foreground);
    border-radius: 50%;
  }
  .d53-ibtn:focus-visible,
  .d53-seek:focus-visible,
  .d53-vol:focus-visible {
    outline: 2px solid var(--ring);
    outline-offset: 2px;
  }
  .d53-seek,
  .d53-vol {
    -webkit-appearance: none;
    appearance: none;
    height: 44px;
    margin: 0 6px;
    padding: 0;
    background: transparent;
    cursor: pointer;
  }
  .d53-seek {
    flex: 1;
    min-width: 60px;
  }
  .d53-vol {
    width: 64px;
    margin: 0 4px;
  }
  .d53-seek::-webkit-slider-runnable-track,
  .d53-vol::-webkit-slider-runnable-track {
    height: 4px;
    border-radius: 2px;
    background: linear-gradient(to right, var(--primary) var(--p, 0%), var(--border-strong) var(--p, 0%));
  }
  .d53-seek::-moz-range-track,
  .d53-vol::-moz-range-track {
    height: 4px;
    border-radius: 2px;
    background: var(--border-strong);
  }
  .d53-seek::-moz-range-progress,
  .d53-vol::-moz-range-progress {
    height: 4px;
    border-radius: 2px;
    background: var(--primary);
  }
  .d53-seek::-webkit-slider-thumb,
  .d53-vol::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    border: 0;
    border-radius: 50%;
    background: var(--primary);
    box-shadow: 0 0 0 3px var(--background);
  }
  .d53-seek::-moz-range-thumb,
  .d53-vol::-moz-range-thumb {
    width: 14px;
    height: 14px;
    border: 0;
    border-radius: 50%;
    background: var(--primary);
    box-shadow: 0 0 0 3px var(--background);
  }
  .d53-time {
    margin: 0 4px;
    font-size: 12px;
    color: var(--muted-foreground);
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  @container (max-width: 679px) {
    .d53-vol {
      display: none;
    }
  }
  @container (max-width: 479px) {
    .d53-bar {
      flex-wrap: wrap;
    }
    .d53-tp,
    .d53-ut {
      display: flex;
      width: 100%;
      justify-content: space-around;
    }
    .d53-seekrow {
      order: -1;
      display: flex;
      align-items: center;
      width: 100%;
    }
  }

</style>
