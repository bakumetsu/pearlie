import { isOffline, errorText, ApiError } from "../api/client";
import type { Api, ChangeEntry, UpdateChangelog, UpdateStatus } from "../api/client";
import { toasts } from "./toasts.svelte";

export type ChangelogFilter = "main" | "dev" | "both";

export function createUpdate(api: Api, opts: { intervalMs?: number; timeoutMs?: number; maxMs?: number; retryMs?: number; restartMs?: number; reload?: () => void } = {}) {
  let status: UpdateStatus | null = $state(null);
  let loaded = $state(false);
  let offline = $state(false);
  let checking = $state(false);
  let busy = $state(false);
  let lastLatest: UpdateStatus["latest"] = $state(null);
  let error: string | null = $state(null);
  let phase: "idle" | "running" | "restarting" | "failed_rollback" = $state("idle");
  let step: string | null = $state(null);
  let applyError: string | null = $state(null);
  let changelog: UpdateChangelog | null = $state(null);
  let entries: ChangeEntry[] = $state([]);
  let hasMore = $state(false);
  let loadingMore = $state(false);
  let moreError = $state(false);
  let changelogLoading = $state(false);
  let changelogFailed = $state(false);
  let changelogGen = 0;
  let filterOverride: ChangelogFilter | null = $state(null);
  let timer: ReturnType<typeof setTimeout> | null = null;
  let failureStart: number | null = null;
  let startedAt: number | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let loadRestart = false;
  let disposed = false;
  let pending: "restart" | "rollback" | null = $state(null);
  let startedMark: string | null = null;
  let note: string | null = $state(null);

  const latestState = $derived.by(() => {
    if (status?.available) return "available";
    if (status?.error === "rate_limited" || status?.retry_after != null) return "check_later";
    if (status?.error === "unreachable") return "unreachable";
    if (status?.latest != null) return "up_to_date";
    return "none";
  });

  const latest = $derived.by(() => status?.latest ?? lastLatest);

  // Client-side filter: starts on the server default, kept while the store lives.
  const filter = $derived.by((): ChangelogFilter => filterOverride ?? changelog?.default_filter ?? status?.channel ?? "main");
  const visibleEntries = $derived(filter === "both" ? entries : entries.filter((e) => e.kind === filter));
  const whatsNew = $derived.by(() => {
    const list = (changelog as UpdateChangelog | null)?.whats_new;
    return list && list.length > 0 ? list : null;
  });

  function setFilter(f: ChangelogFilter) {
    filterOverride = f;
  }

  const PAGE = 10;

  function appendEntries(list: ChangeEntry[]) {
    const seen = entries.map((e) => `${e.kind}:${e.version}`);
    const fresh = list.filter((e) => !seen.includes(`${e.kind}:${e.version}`));
    entries = [...entries, ...fresh];
  }

  async function loadChangelog(refresh = false) {
    const gen = ++changelogGen;
    changelogLoading = true;
    changelogFailed = false;
    moreError = false;
    loadingMore = false;
    try {
      const c = await api.getUpdateChangelog({ refresh, offset: 0, limit: PAGE });
      if (gen !== changelogGen) return;
      changelog = c;
      entries = [];
      appendEntries(c.entries);
      hasMore = c.has_more;
    } catch {
      if (gen !== changelogGen) return;
      changelogFailed = true;
    } finally {
      if (gen === changelogGen) changelogLoading = false;
    }
  }

  /** Status first (the view starts on the installed channel), then page 0. */
  async function openChangelog() {
    await load(false);
    await loadChangelog(false);
  }

  async function loadMore() {
    if (loadingMore || !hasMore) return;
    const gen = changelogGen;
    const offset = entries.filter((e) => e.kind === "main").length;
    loadingMore = true;
    moreError = false;
    try {
      const c = await api.getUpdateChangelog({ offset, limit: PAGE });
      if (gen !== changelogGen) return;
      if (c.entries.length === 0 && (c.unavailable || c.stale)) {
        moreError = true;
      } else {
        appendEntries(c.entries);
        hasMore = c.has_more;
      }
    } catch {
      if (gen === changelogGen) moreError = true;
    } finally {
      if (gen === changelogGen) loadingMore = false;
    }
  }

  function stopPolling() {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
  }

  function giveUp(message: string) {
    stopPolling();
    phase = "idle";
    pending = null;
    toasts.push({ kind: "error", message });
  }

  async function tick() {
    const limit = pending === "restart" ? (opts.restartMs ?? 90_000) : (opts.maxMs ?? 600_000);
    if (startedAt !== null && Date.now() - startedAt > limit) {
      giveUp(
        pending !== null
          ? "Pearlie did not come back. Check the console."
          : "Update did not finish. Check /opt/pearlie/update.log.",
      );
      return;
    }
    try {
      await api.health();
      failureStart = null;
    } catch {
      if (failureStart === null) {
        failureStart = Date.now();
      } else if (Date.now() - failureStart > (opts.timeoutMs ?? 180_000)) {
        giveUp("Pearlie did not come back. Check the console.");
        return;
      }
      phase = "restarting";
      timer = setTimeout(tick, opts.intervalMs ?? 2000);
      return;
    }

    try {
      const s = await api.getUpdateStatus();
      status = s;
      step = s.step;
      if (pending === "restart") {
        if (s.started_at === startedMark) {
          phase = "restarting";
          timer = setTimeout(tick, opts.intervalMs ?? 2000);
          return;
        }
        await finishPending(null);
        return;
      }
      if (pending === "rollback" && (s.state === "done" || s.state === "rolled_back")) {
        // stale result of the last update: the rollback has not written its own yet
        phase = "running";
        timer = setTimeout(tick, opts.intervalMs ?? 2000);
        return;
      }
      switch (s.state) {
        case "reverted":
          await finishPending("Rolled back to " + s.installed.version);
          return;
        case "running":
        case "idle":
          phase = "running";
          break;
        case "done":
          stopPolling();
          phase = "idle";
          try {
            sessionStorage.setItem("pearlie.update.notice", "Updated to " + s.installed.version);
          } catch {
            // storage blocked: the toast below still shows
          }
          toasts.push({ kind: "info", message: "Updated to " + s.installed.version });
          (opts.reload ?? (() => window.location.reload()))();
          return;
        case "rolled_back":
        case "failed":
          if (pending === "rollback") {
            await finishPending(null);
            applyError = s.error;
            toasts.push({ kind: "error", message: s.error ?? "Rollback failed. The current version was kept." });
            return;
          }
          stopPolling();
          phase = "idle";
          applyError = s.error;
          toasts.push({
            kind: "error",
            message:
              s.state === "failed"
                ? s.error
                  ? "Update failed: " + s.error
                  : "Update failed"
                : s.error
                  ? "Update failed and was rolled back: " + s.error
                  : "Update failed and was rolled back",
          });
          return;
        case "failed_rollback":
          pending = null;
          stopPolling();
          phase = "failed_rollback";
          applyError = s.error;
          return;
      }
    } catch {
      if (failureStart === null) {
        failureStart = Date.now();
      } else if (Date.now() - failureStart > (opts.timeoutMs ?? 180_000)) {
        giveUp("Pearlie did not come back. Check the console.");
        return;
      }
      phase = "restarting";
    }

    timer = setTimeout(tick, opts.intervalMs ?? 2000);
  }

  async function finishPending(message: string | null) {
    stopPolling();
    pending = null;
    phase = "idle";
    note = message;
    await load();
  }

  function startPolling() {
    if (timer !== null) return;
    failureStart = null;
    startedAt = Date.now();
    timer = setTimeout(tick, opts.intervalMs ?? 2000);
  }

  async function apply() {
    if (phase !== "idle") return;
    try {
      await api.applyUpdate();
      phase = "running";
      applyError = null;
      startPolling();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        const code = e.code;
        if (code === "already_running") {
          phase = "running";
          applyError = null;
          startPolling();
        } else {
          toasts.push({ kind: "info", message: "Already up to date." });
          await load();
        }
      } else if (e instanceof ApiError && e.status === 503) {
        toasts.push({ kind: "error", message: "Updating is not available here." });
      } else {
        toasts.push({ kind: "error", message: "Could not start the update. Try again." });
      }
    }
  }

  async function runAction(
    kind: "restart" | "rollback",
    call: () => Promise<unknown>,
    failMessage: string,
  ) {
    if (phase !== "idle") return;
    try {
      await call();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        // jobs started or an update runs: show the fresh state in the card
        toasts.push({
          kind: "error",
          message:
            e.code === "already_running" ? "An update is already running." : "Could not start. Check the card and try again.",
        });
        await load();
      } else if (e instanceof ApiError && e.status === 503) {
        toasts.push({ kind: "error", message: "This is not available here." });
      } else {
        toasts.push({ kind: "error", message: failMessage });
      }
      return;
    }
    pending = kind;
    note = null;
    applyError = null;
    startedMark = status?.started_at ?? null;
    phase = kind === "restart" ? "restarting" : "running";
    startPolling();
  }

  function restart(force = false) {
    return runAction("restart", () => api.restartServer({ force }), "Could not restart the server. Try again.");
  }

  function rollback(p: { restoreDb?: boolean; force?: boolean } = {}) {
    return runAction(
      "rollback",
      () => api.rollbackUpdate({ restore_db: p.restoreDb ?? false, force: p.force ?? false }),
      "Could not start the rollback. Try again.",
    );
  }

  function resume() {
    if (status?.state === "running" && phase === "idle") {
      phase = "running";
      startPolling();
    }
  }

  function stopRetry() {
    if (retryTimer !== null) {
      clearTimeout(retryTimer);
      retryTimer = null;
    }
  }

  function dispose() {
    disposed = true;
    stopPolling();
    stopRetry();
  }

  // A failed status load is never a dead end: probe health (a restart shows
  // "Restarting…") and keep retrying until the status arrives.
  async function loadFailed(refresh: boolean) {
    try {
      await api.health();
    } catch {
      if (phase === "idle") {
        phase = "restarting";
        loadRestart = true;
      }
    }
    if (disposed || retryTimer !== null) return;
    retryTimer = setTimeout(() => {
      retryTimer = null;
      void load(refresh);
    }, opts.retryMs ?? 5000);
  }

  async function retry() {
    stopRetry();
    await load(true);
  }

  async function load(refresh = false) {
    try {
      const notice = sessionStorage.getItem("pearlie.update.notice");
      if (notice) {
        sessionStorage.removeItem("pearlie.update.notice");
        toasts.push({ kind: "info", message: notice });
      }
    } catch {
      // storage blocked
    }
    try {
      const result = await api.getUpdateStatus(refresh ? { refresh: true } : undefined);
      status = result;
      if (result.latest) lastLatest = result.latest;
      offline = false;
      error = null;
      stopRetry();
      if (loadRestart) {
        loadRestart = false;
        if (phase === "restarting") phase = "idle";
      }
      if (phase === "idle") resume();
    } catch (e) {
      if (isOffline(e)) {
        offline = true;
      } else {
        error = errorText(e);
      }
      await loadFailed(refresh);
    } finally {
      loaded = true;
    }
  }

  async function checkNow() {
    checking = true;
    try {
      const result = await api.getUpdateStatus({ refresh: true, manual: true });
      status = result;
      if (result.latest) lastLatest = result.latest;
      offline = false;
      error = null;
    } catch (e) {
      if (isOffline(e)) {
        offline = true;
      } else {
        error = errorText(e);
      }
    } finally {
      checking = false;
    }
  }

  async function setChannel(ch: "main" | "dev") {
    if (status?.channel === ch) return;
    busy = true;
    try {
      const result = await api.putUpdateSettings({ channel: ch });
      status = result;
      await checkNow();
    } catch {
      toasts.push({ kind: "error", message: "Could not switch channel. Try again." });
    } finally {
      busy = false;
    }
  }

  async function setCheckEnabled(on: boolean) {
    busy = true;
    try {
      const result = await api.putUpdateSettings({ check_enabled: on });
      status = result;
    } catch {
      toasts.push({ kind: "error", message: "Could not save. Try again." });
    } finally {
      busy = false;
    }
  }

  return {
    get status() { return status; },
    get loaded() { return loaded; },
    get offline() { return offline; },
    get checking() { return checking; },
    get busy() { return busy; },
    get lastLatest() { return lastLatest; },
    get error() { return error; },
    get latest() { return latest; },
    get latestState() { return latestState; },
    get changelog() { return changelog; },
    get entries() { return entries; },
    get visibleEntries() { return visibleEntries; },
    get whatsNew() { return whatsNew; },
    get filter() { return filter; },
    setFilter,
    get hasMore() { return hasMore; },
    get loadingMore() { return loadingMore; },
    get moreError() { return moreError; },
    get changelogLoading() { return changelogLoading; },
    get changelogFailed() { return changelogFailed; },
    get phase() { return phase; },
    get pending() { return pending; },
    get note() { return note; },
    get step() { return step; },
    get applyError() { return applyError; },
    // last run ended in failure (also an interrupted run found after a restart)
    get failure(): string | null {
      const s = status;
      if (phase !== "idle" || (s?.state !== "failed" && s?.state !== "rolled_back")) return null;
      return s.error ?? "Update failed";
    },
    load,
    retry,
    apply,
    restart,
    rollback,
    resume,
    dispose,
    checkNow,
    setChannel,
    openChangelog,
    loadMore,
    loadChangelog,
    setCheckEnabled,
  };
}

export type Update = ReturnType<typeof createUpdate>;
