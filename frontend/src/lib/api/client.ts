import { getContext, setContext } from "svelte";
import type { components } from "./schema.gen";
import { hostBlock } from "../stores/hostBlock.svelte";
import { sfw } from "../stores/sfw.svelte";

type S = components["schemas"];

export type LibraryItem = S["LibraryItem"];
export type WebItem = S["WebItem"];
export type WebBook = S["WebBook"];
export type Section = S["Section"];
export type SearchResponse = S["SearchResponse"];
export type MergedRow = S["MergedRow"];
export type MergedPage = S["MergedPage"];
export type MergedSite = S["MergedSite"];
export type SaveBody = S["SaveBody"];
export type PlacementSuggestion = S["PlacementSuggestion"];
export type SaveAccepted = S["SaveAccepted"];
export type Health = S["Health"];
export type LibraryPage = S["Page_LibraryItem_"];
export type LibraryItemDetail = S["LibraryItemDetail"];
export type PatchBody = S["PatchBody"];
export type TrashResult = S["TrashResult"];
export type TrashList = S["TrashList"];
export type TrashEmptied = S["TrashEmptied"];
export type TrashBatchResult = S["TrashBatchResult"];
export type GroupRestoreResult = S["GroupRestoreResult"];
export type MoveTargets = S["MoveTargets"];
export type RemoveBooksBody = S["RemoveBooksBody"];
export type RemoveBooksResult = S["RemoveBooksResult"];
export type UndoMoveResult = S["UndoMoveResult"];
export type TrashRoot = { index: number; stash_path: string; state: "ok" | "not_reachable" | "other_volume" };
export type TrashStatus = { roots: TrashRoot[] };
export type TrashFolder = {
  path: string;
  source: "env" | "stored";
  env_path: string;
  state: "ok" | "missing" | "not_writable";
  items: number;
};
export type ThumbCacheCleared = S["ThumbCacheCleared"];
export type ScanResult = S["ScanResult"];
export type TrashPurgePreview = S["TrashPurgePreview"];
export type RestoreResult = S["RestoreResult"];
export type RulesBody = S["RulesBody"];
export type RulesPut = S["RulesPut"];
export type Tag = S["Tag"];
export type Job = S["Job"];
export type JobList = S["JobList"];
export type RulesTestResult = S["RulesTestResult"];
export type ProgressResult = S["ProgressResult"];
export type ViewSettings = S["ViewSettings"];
export type ViewSettingItem = S["ViewSettingItem"];
export type ViewSettingBody = S["ViewSettingBody"];
export type PlayerSettings = S["PlayerSettings"];
export type ReaderSettings = S["ReaderSettings"];
export type ReaderSettingsState = S["ReaderSettingsState"];
export type Options = S["Options"];
export type OptionsUpdate = S["OptionsUpdate"];
export type ConnectionOut = S["ConnectionOut"];
export type ConnectionsOut = S["ConnectionsOut"];
export type ConnectionIn = S["ConnectionIn"];
export type ConnectionTest = S["TestOut"];
export type UpdateStatus = S["StatusOut"];
export type UpdateSettingsIn = S["SettingsIn"];
export type UpdateApplied = S["ApplyOut"];
export type UpdateRestartIn = S["RestartIn"];
export type UpdateRestarted = S["RestartOut"];
export type UpdateRollbackIn = S["RollbackIn"];
export type UpdateChangelog = S["ChangelogOut"];
export type ChangeEntry = S["ChangeEntryOut"];
export type Destinations = S["Destinations"];
export type DebugKeyStatus = S["DebugKeyStatus"];
export type CreatedDebugKey = S["CreatedKey"];
export type DebugKeyTtl = S["CreateBody"]["ttl"];
export type LogLevel = "error" | "warning" | "info" | "debug";
export type LogFileInfo = { date: string; size_bytes: number; lines: number };
export type LogFiles = { debug: boolean; keep_days: number; dir_name: string; files: LogFileInfo[]; cap_bytes: number };
export type LogSource = "jobs" | "sites" | "stash" | "stump" | "browse" | "update" | "system";
export type LogLine = {
  pos: number;
  ts: string;
  level: LogLevel;
  logger: string;
  source: LogSource;
  job: string | null;
  ref: string | null;
  step: string | null;
  msg: string;
  fields: [string, string][];
  text: string;
};
export type LogPage = {
  date: string;
  level: LogLevel;
  lines: LogLine[];
  next_cursor: string | null;
  tail: number;
  partial: boolean;
  scanned_to: string | null;
  reset: boolean;
  next_day: string | null;
};
export type LogQuery = {
  level: LogLevel;
  cursor?: string | null;
  limit?: number;
  q?: string;
  source?: string;
  job?: string;
  from?: string;
  to?: string;
  after?: string | number;
};

export type RecommendResponse = S["RecommendResponse"];
export type RecommendItem = S["RecommendItem"];

export type Kind = "images" | "videos" | "series" | "books";

export class ApiError extends Error {
  public status: number;
  public code: string;
  public libraryRef?: { kind: string; id: string };
  // Set on 409 in_trash: the trash token that restores the saved item.
  public trashToken?: string;
  // Set on 429/503 when the server says how long to wait (seconds).
  public retryAfter?: number;

  constructor(
    status: number,
    code: string,
    message: string,
    libraryRef?: { kind: string; id: string },
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.libraryRef = libraryRef;
  }
}

// True when the error represents a network failure (no HTTP response).
export function isOffline(e: unknown): boolean {
  return !(e instanceof ApiError) || e.status === 0;
}

// Human-readable message for an API error; falls back to "Error <status>".
export function errorText(e: unknown): string {
  return e instanceof ApiError && e.status > 0
    ? e.message && e.message !== "Something went wrong" ? e.message : `Error ${e.status}`
    : "Something went wrong";
}

export type ListParams = {
  page?: number;
  page_size?: number;
  q?: string;
  sort?: "newest" | "rating" | "random";
  favorite?: boolean;
  seed?: number;
};

// GET /api/search/filters: what each source supports (design D-16 section 5).
export type SourceFilters = {
  search?: boolean; // the source can take a search
  order?: string[];
  rating?: string[];
  per_page_options?: number[];
  per_page_max?: number;
  sort?: string[];
  favorite?: boolean;
  // Order is off when the search has at least this many words (Danbooru tag cap); null = never.
  order_blocked_when?: number | null;
  title_search?: boolean; // the source can search by title (title:"..." chip)
  title_exclude?: boolean; // ... and can exclude one
};
export type SearchFilters = Record<string, SourceFilters>;

export interface Api {
  search(
    p: { q: string; sources?: string[]; page?: number; page_size?: number; order?: string; rating?: string[] },
    signal?: AbortSignal,
  ): Promise<SearchResponse>;
  // The merged Discover row; `have` = site ids the page already shows (keeps their tiles in place).
  mergedRow(p: { have?: string[] }, signal?: AbortSignal): Promise<MergedRow>;
  mergedList(p: { page?: number }, signal?: AbortSignal): Promise<MergedPage>;
  searchFilters(signal?: AbortSignal): Promise<SearchFilters>;
  list(kind: Kind, p: ListParams, signal?: AbortSignal): Promise<LibraryPage>;
  save(body: SaveBody, signal?: AbortSignal): Promise<SaveAccepted>;
  getPlacement(source: string, postId: string, signal?: AbortSignal): Promise<PlacementSuggestion>;
  health(signal?: AbortSignal): Promise<Health>;
  getItem(kind: Kind, id: string, signal?: AbortSignal): Promise<LibraryItemDetail>;
  webBook(source: string, id: string, signal?: AbortSignal): Promise<WebBook>;
  patchItem(kind: Kind, id: string, body: PatchBody, signal?: AbortSignal): Promise<LibraryItemDetail>;
  deleteItem(kind: Kind, id: string, signal?: AbortSignal): Promise<TrashResult>;
  restore(token: string, signal?: AbortSignal): Promise<RestoreResult>;
  trashItems(items: S["TrashBatchItem"][], signal?: AbortSignal): Promise<TrashBatchResult>;
  restoreGroup(group: string, signal?: AbortSignal): Promise<GroupRestoreResult>;
  moveTargets(seriesId: string, p: { q?: string; limit?: number; bookIds?: string[] }, signal?: AbortSignal): Promise<MoveTargets>;
  removeBooks(seriesId: string, body: RemoveBooksBody, signal?: AbortSignal): Promise<RemoveBooksResult>;
  undoMove(group: string, signal?: AbortSignal): Promise<UndoMoveResult>;
  deleteForGood(token: string, signal?: AbortSignal): Promise<void>;
  trashStatus(signal?: AbortSignal): Promise<TrashStatus>;
  trashFolder(signal?: AbortSignal): Promise<TrashFolder>;
  setTrashFolder(path: string, signal?: AbortSignal): Promise<TrashFolder>;
  createTrashFolder(path: string, signal?: AbortSignal): Promise<TrashFolder>;
  listTrash(signal?: AbortSignal): Promise<TrashList>;
  emptyTrash(signal?: AbortSignal): Promise<TrashEmptied>;
  purgePreview(days: number, signal?: AbortSignal): Promise<TrashPurgePreview>;
  clearThumbCache(signal?: AbortSignal): Promise<ThumbCacheCleared>;
  scanRule34(signal?: AbortSignal): Promise<ScanResult>;
  getRules(signal?: AbortSignal): Promise<RulesBody>;
  putRules(body: RulesPut, signal?: AbortSignal): Promise<RulesBody>;
  recommend(p: { source: string; id: string; kind?: "book" | "series"; limit?: number }, signal?: AbortSignal): Promise<RecommendResponse>;
  recommendRandom(p: { source: string; limit?: number; exclude?: string }, signal?: AbortSignal): Promise<RecommendResponse>;
  rejectTag(tag: string, signal?: AbortSignal): Promise<{ added: boolean; version: number }>;
  unrejectTag(tag: string, signal?: AbortSignal): Promise<{ removed: boolean; version: number }>;
  jobs(p: { state?: string[] }, signal?: AbortSignal): Promise<JobList>;
  retryJob(id: string, signal?: AbortSignal): Promise<Job>;
  getViewSettings(signal?: AbortSignal): Promise<ViewSettings>;
  putViewSetting(source: string, body: ViewSettingBody, signal?: AbortSignal): Promise<ViewSettingItem>;
  getPlayerSettings(signal?: AbortSignal): Promise<PlayerSettings>;
  putPlayerSettings(body: PlayerSettings, signal?: AbortSignal): Promise<PlayerSettings>;
  getReaderSettings(signal?: AbortSignal): Promise<ReaderSettingsState>;
  putReaderSettings(body: ReaderSettings, signal?: AbortSignal): Promise<ReaderSettings>;
  getOptions(signal?: AbortSignal): Promise<Options>;
  putOptions(body: OptionsUpdate, signal?: AbortSignal): Promise<Options>;
  getConnections(signal?: AbortSignal): Promise<ConnectionsOut>;
  putConnection(name: string, body: Partial<ConnectionIn>, signal?: AbortSignal): Promise<ConnectionOut>;
  testConnection(name: string, signal?: AbortSignal): Promise<ConnectionTest>;
  removeJob(id: string, signal?: AbortSignal): Promise<void>;
  getDestinations(signal?: AbortSignal): Promise<Destinations>;
  putDefaultFolder(folder: string, signal?: AbortSignal): Promise<Destinations>;
  putSiteFolder(site: string, folder: string, signal?: AbortSignal): Promise<Destinations>;
  deleteSiteFolder(site: string, signal?: AbortSignal): Promise<Destinations>;
  putPathMapping(prefixPearlie: string, prefixStash: string, signal?: AbortSignal): Promise<Destinations>;
  resetPathMapping(signal?: AbortSignal): Promise<Destinations>;
  getUpdateStatus(p?: { refresh?: boolean; manual?: boolean }, signal?: AbortSignal): Promise<UpdateStatus>;
  putUpdateSettings(body: UpdateSettingsIn, signal?: AbortSignal): Promise<UpdateStatus>;
  applyUpdate(signal?: AbortSignal): Promise<UpdateApplied>;
  restartServer(body: UpdateRestartIn, signal?: AbortSignal): Promise<UpdateRestarted>;
  rollbackUpdate(body: UpdateRollbackIn, signal?: AbortSignal): Promise<UpdateApplied>;
  getUpdateChangelog(p?: { refresh?: boolean; offset?: number; limit?: number }, signal?: AbortSignal): Promise<UpdateChangelog>;
  getLogs(signal?: AbortSignal): Promise<LogFiles>;
  getLogLines(date: string, p: LogQuery, signal?: AbortSignal): Promise<LogPage>;
  putLogDebug(debug: boolean, signal?: AbortSignal): Promise<{ debug: boolean }>;
  logDownloadUrl(date: string, level: LogLevel): string;
  getDebugKey(signal?: AbortSignal): Promise<DebugKeyStatus>;
  createDebugKey(ttl: DebugKeyTtl, signal?: AbortSignal): Promise<CreatedDebugKey>;
  deleteDebugKey(signal?: AbortSignal): Promise<void>;
  testRules(tags: string[], signal?: AbortSignal): Promise<RulesTestResult>;
  saveProgress(bookId: string, page: number, signal?: AbortSignal, opts?: { keepalive?: boolean }): Promise<ProgressResult>;
}

const KIND_PATHS: Record<Kind, string> = {
  images: "/api/library/stash/images",
  videos: "/api/library/stash/videos",
  series: "/api/library/stump/series",
  books: "/api/library/stump/books",
};

let _deviceClass: "touch" | "desktop" | null = null;

export function deviceClass(): "touch" | "desktop" {
  if (_deviceClass !== null) return _deviceClass;
  _deviceClass =
    typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches
      ? "touch"
      : "desktop";
  return _deviceClass;
}

export function createApi(baseUrl = "", f: typeof fetch = (...a) => fetch(...a)): Api {
  async function request<T>(url: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
    let res: Response;
    try {
      res = await f(url, { ...init, signal });
    } catch (e: unknown) {
      if (typeof e === "object" && e !== null && (e as { name?: unknown }).name === "AbortError") {
        throw e;
      }
      throw new ApiError(0, "network", "Cannot reach the server");
    }

    if (!res.ok) {
      let code = "error";
      let message = "Something went wrong";
      let libraryRef: { kind: string; id: string } | undefined;
      let trashToken: string | undefined;
      let retryAfter: number | undefined;
      const header = Number(res.headers?.get?.("Retry-After"));
      if (Number.isFinite(header) && header > 0) retryAfter = header;
      try {
        const body: unknown = await res.json();
        if (body !== null && typeof body === "object") {
          const b = body as Record<string, unknown>;
          if (typeof b.code === "string") code = b.code;
          if (typeof b.message === "string") message = b.message;
          if (typeof b.token === "string") trashToken = b.token;
          if (typeof b.retry_after === "number" && b.retry_after > 0) retryAfter = b.retry_after;
          if (b.library_ref !== null && typeof b.library_ref === "object") {
            const ref = b.library_ref as Record<string, unknown>;
            if (typeof ref.kind === "string" && typeof ref.id === "string") {
              libraryRef = { kind: ref.kind, id: ref.id };
            }
          }
        }
      } catch {
        // non-JSON or empty error body – keep defaults
      }
      if (res.status === 403 && code === "host_not_allowed") hostBlock.set(message);
      const err = new ApiError(res.status, code, message, libraryRef);
      if (code === "in_trash") err.trashToken = trashToken;
      if (retryAfter !== undefined) err.retryAfter = retryAfter;
      throw err;
    }

    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }

  function buildUrl(path: string, params: Record<string, string | undefined>): string {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined) {
        qs.set(k, v);
      }
    }
    const suffix = qs.toString();
    return baseUrl + path + (suffix ? "?" + suffix : "");
  }

  return {
    search(p, signal) {
      return request<SearchResponse>(
        buildUrl("/api/search", {
          q: p.q,
          sources: p.sources?.length ? p.sources.join(",") : undefined,
          page: p.page !== undefined ? String(p.page) : undefined,
          page_size: p.page_size !== undefined ? String(p.page_size) : undefined,
          order: p.order,
          rating: p.rating?.length ? p.rating.join(",") : undefined,
          // The server drops the safe-mode posts; unknown value fails closed.
          safe: (sfw?.on ?? true) ? "1" : "0",
        }),
        // T-534: send time only, so the server log can show how long the request travelled
        { headers: { "X-Sent-At": String(Date.now()) } },
        signal,
      );
    },
    mergedRow(p, signal) {
      return request<MergedRow>(
        buildUrl("/api/discover/merged", {
          have: p.have?.length ? p.have.join(",") : undefined,
          safe: (sfw?.on ?? true) ? "1" : "0",
        }),
        undefined,
        signal,
      );
    },
    mergedList(p, signal) {
      return request<MergedPage>(
        buildUrl("/api/discover/merged/list", {
          page: p.page !== undefined ? String(p.page) : undefined,
          safe: (sfw?.on ?? true) ? "1" : "0",
        }),
        undefined,
        signal,
      );
    },
    async searchFilters(signal) {
      const r = await request<{ sources: SearchFilters }>(baseUrl + "/api/search/filters", undefined, signal);
      return r.sources ?? {};
    },
    list(kind, p, signal) {
      return request<LibraryPage>(
        buildUrl(KIND_PATHS[kind], {
          page: p.page !== undefined ? String(p.page) : undefined,
          page_size: p.page_size !== undefined ? String(p.page_size) : undefined,
          q: p.q,
          sort: p.sort,
          favorite: p.favorite !== undefined ? String(p.favorite) : undefined,
          seed: p.seed !== undefined ? String(p.seed) : undefined,
        }),
        undefined,
        signal,
      );
    },
    save(body, signal) {
      return request<SaveAccepted>(
        baseUrl + "/api/save",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    getPlacement(source, postId, signal) {
      return request<PlacementSuggestion>(
        buildUrl("/api/save/placement", { source, post_id: postId }),
        undefined,
        signal,
      );
    },
    health(signal) {
      return request<Health>(baseUrl + "/api/health", undefined, signal);
    },
    getItem(kind, id, signal) {
      return request<LibraryItemDetail>(
        baseUrl + "/api/library/" + kind + "/" + encodeURIComponent(id),
        undefined,
        signal,
      );
    },
    webBook(source, id, signal) {
      return request<WebBook>(
        baseUrl + "/api/media/web/" + encodeURIComponent(source) + "/" + encodeURIComponent(id) + "/book",
        undefined,
        signal,
      );
    },
    patchItem(kind, id, body, signal) {
      return request<LibraryItemDetail>(
        baseUrl + "/api/library/" + kind + "/" + encodeURIComponent(id),
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    deleteItem(kind, id, signal) {
      return request<TrashResult>(
        baseUrl + "/api/library/" + kind + "/" + encodeURIComponent(id),
        { method: "DELETE" },
        signal,
      );
    },
    restore(token, signal) {
      return request<RestoreResult>(
        baseUrl + "/api/trash/" + encodeURIComponent(token) + "/restore",
        { method: "POST" },
        signal,
      );
    },
    trashItems(items, signal) {
      return request<TrashBatchResult>(
        baseUrl + "/api/library/trash",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ items }) },
        signal,
      );
    },
    restoreGroup(group, signal) {
      return request<GroupRestoreResult>(
        baseUrl + "/api/trash/group/" + encodeURIComponent(group) + "/restore",
        { method: "POST" },
        signal,
      );
    },
    moveTargets(seriesId, p, signal) {
      const qs = new URLSearchParams();
      if (p.q) qs.set("q", p.q);
      if (p.limit) qs.set("limit", String(p.limit));
      if (p.bookIds?.length) qs.set("book_ids", p.bookIds.join(","));
      const tail = qs.size > 0 ? "?" + qs.toString() : "";
      return request<MoveTargets>(
        baseUrl + "/api/library/stump/series/" + encodeURIComponent(seriesId) + "/move-targets" + tail,
        undefined,
        signal,
      );
    },
    removeBooks(seriesId, body, signal) {
      return request<RemoveBooksResult>(
        baseUrl + "/api/library/stump/series/" + encodeURIComponent(seriesId) + "/remove-books",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
        signal,
      );
    },
    undoMove(group, signal) {
      return request<UndoMoveResult>(
        baseUrl + "/api/library/stump/moves/" + encodeURIComponent(group) + "/undo",
        { method: "POST" },
        signal,
      );
    },
    deleteForGood(token, signal) {
      return request<void>(baseUrl + "/api/trash/" + encodeURIComponent(token), { method: "DELETE" }, signal);
    },
    trashStatus(signal) {
      return request<TrashStatus>(baseUrl + "/api/trash/status", undefined, signal);
    },
    trashFolder(signal) {
      return request<TrashFolder>(baseUrl + "/api/trash/folder", undefined, signal);
    },
    setTrashFolder(path, signal) {
      return request<TrashFolder>(
        baseUrl + "/api/trash/folder",
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }) },
        signal,
      );
    },
    createTrashFolder(path, signal) {
      return request<TrashFolder>(
        baseUrl + "/api/trash/folder/create",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }) },
        signal,
      );
    },
    listTrash(signal) {
      return request<TrashList>(baseUrl + "/api/trash", undefined, signal);
    },
    emptyTrash(signal) {
      return request<TrashEmptied>(baseUrl + "/api/trash", { method: "DELETE" }, signal);
    },
    purgePreview(days, signal) {
      return request<TrashPurgePreview>(baseUrl + "/api/trash/purge-preview?days=" + encodeURIComponent(String(days)), undefined, signal);
    },
    clearThumbCache(signal) {
      return request<ThumbCacheCleared>(baseUrl + "/api/thumb-cache/clear", { method: "POST" }, signal);
    },
    scanRule34(signal) {
      return request<ScanResult>(baseUrl + "/api/library/scan-rule34", { method: "POST" }, signal);
    },
    getRules(signal) {
      return request<RulesBody>(baseUrl + "/api/rules", undefined, signal);
    },
    putRules(body, signal) {
      return request<RulesBody>(
        baseUrl + "/api/rules",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    recommend(p, signal) {
      const q = new URLSearchParams({ source: p.source, id: p.id });
      if (p.kind) q.set("kind", p.kind);
      if (p.limit !== undefined) q.set("limit", String(p.limit));
      return request<RecommendResponse>(baseUrl + "/api/recommend?" + q.toString(), undefined, signal);
    },
    recommendRandom(p, signal) {
      const q = new URLSearchParams({ source: p.source });
      if (p.limit !== undefined) q.set("limit", String(p.limit));
      if (p.exclude) q.set("exclude", p.exclude);
      return request<RecommendResponse>(baseUrl + "/api/recommend/random?" + q.toString(), undefined, signal);
    },
    rejectTag(tag, signal) {
      return request<{ added: boolean; version: number }>(
        baseUrl + "/api/rules/reject",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tag }) },
        signal,
      );
    },
    unrejectTag(tag, signal) {
      return request<{ removed: boolean; version: number }>(
        baseUrl + "/api/rules/reject",
        { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tag }) },
        signal,
      );
    },
    jobs(p, signal) {
      return request<JobList>(
        buildUrl("/api/jobs", {
          state: p.state?.length ? p.state.join(",") : undefined,
        }),
        undefined,
        signal,
      );
    },
    retryJob(id, signal) {
      return request<Job>(
        baseUrl + "/api/jobs/" + encodeURIComponent(id) + "/retry",
        { method: "POST" },
        signal,
      );
    },
    getViewSettings(signal) {
      return request<ViewSettings>(baseUrl + "/api/view-settings", undefined, signal);
    },
    putViewSetting(source, body, signal) {
      return request<ViewSettingItem>(
        baseUrl + "/api/view-settings/" + encodeURIComponent(source),
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    getPlayerSettings(signal) {
      return request<PlayerSettings>(baseUrl + "/api/player-settings", undefined, signal);
    },
    putPlayerSettings(body, signal) {
      return request<PlayerSettings>(
        baseUrl + "/api/player-settings",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    getReaderSettings(signal) {
      return request<ReaderSettingsState>(baseUrl + "/api/reader-settings", undefined, signal);
    },
    putReaderSettings(body, signal) {
      return request<ReaderSettings>(
        baseUrl + "/api/reader-settings",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    getOptions(signal) {
      return request<Options>(
        baseUrl + "/api/options",
        {
          headers: { "X-Pearlie-Device": deviceClass() },
        },
        signal,
      );
    },
    putOptions(body, signal) {
      return request<Options>(
        baseUrl + "/api/options",
        {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            "X-Pearlie-Device": deviceClass(),
          },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    getConnections(signal) {
      return request<ConnectionsOut>(
        baseUrl + "/api/connections",
        undefined,
        signal,
      );
    },
    putConnection(name, body, signal) {
      return request<ConnectionOut>(
        baseUrl + "/api/connections/" + encodeURIComponent(name),
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    testConnection(name, signal) {
      return request<ConnectionTest>(
        baseUrl + "/api/connections/" + encodeURIComponent(name) + "/test",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        },
        signal,
      );
    },
    getLogs(signal) {
      return request<LogFiles>(baseUrl + "/api/logs", undefined, signal);
    },
    getLogLines(date, p, signal) {
      return request<LogPage>(
        buildUrl(`/api/logs/${encodeURIComponent(date)}`, {
          level: p.level,
          limit: p.limit ? String(p.limit) : undefined,
          cursor: p.cursor ?? undefined,
          q: p.q || undefined,
          source: p.source || undefined,
          job: p.job || undefined,
          from: p.from || undefined,
          to: p.to || undefined,
          after: p.after === undefined ? undefined : String(p.after),
        }),
        undefined,
        signal,
      );
    },
    putLogDebug(debug, signal) {
      return request<{ debug: boolean }>(
        baseUrl + "/api/logs/settings",
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ debug }) },
        signal,
      );
    },
    getDebugKey(signal) {
      return request<DebugKeyStatus>(baseUrl + "/api/options/debug-key", undefined, signal);
    },
    createDebugKey(ttl, signal) {
      return request<CreatedDebugKey>(
        baseUrl + "/api/options/debug-key",
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ttl }) },
        signal,
      );
    },
    deleteDebugKey(signal) {
      return request<void>(baseUrl + "/api/options/debug-key", { method: "DELETE" }, signal);
    },
    logDownloadUrl(date, level) {
      return buildUrl(`/api/logs/${encodeURIComponent(date)}/download`, { level });
    },
    getUpdateStatus(p, signal) {
      return request<UpdateStatus>(
        buildUrl("/api/update/status", {
          refresh: p?.refresh ? "1" : undefined,
          manual: p?.manual ? "1" : undefined,
        }),
        undefined,
        signal,
      );
    },
    getUpdateChangelog(p, signal) {
      return request<UpdateChangelog>(
        buildUrl("/api/update/changelog", {
          refresh: p?.refresh ? "1" : undefined,
          offset: p?.offset ? String(p.offset) : undefined,
          limit: p?.limit ? String(p.limit) : undefined,
        }),
        undefined,
        signal,
      );
    },
    putUpdateSettings(body, signal) {
      return request<UpdateStatus>(
        baseUrl + "/api/update/settings",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    applyUpdate(signal) {
      return request<UpdateApplied>(
        baseUrl + "/api/update/apply",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        },
        signal,
      );
    },
    restartServer(body, signal) {
      return request<UpdateRestarted>(
        baseUrl + "/api/update/restart",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    rollbackUpdate(body, signal) {
      return request<UpdateApplied>(
        baseUrl + "/api/update/rollback",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
        signal,
      );
    },
    removeJob(id, signal) {
      return request<void>(
        baseUrl + "/api/jobs/" + encodeURIComponent(id),
        { method: "DELETE" },
        signal,
      );
    },
    getDestinations(signal) {
      return request<Destinations>(baseUrl + "/api/destinations", undefined, signal);
    },
    putDefaultFolder(folder, signal) {
      return request<Destinations>(
        baseUrl + "/api/destinations/default",
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folder }) },
        signal,
      );
    },
    putSiteFolder(site, folder, signal) {
      return request<Destinations>(
        baseUrl + "/api/destinations/" + encodeURIComponent(site),
        { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folder }) },
        signal,
      );
    },
    putPathMapping(prefixPearlie, prefixStash, signal) {
      return request<Destinations>(
        baseUrl + "/api/destinations/mapping",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prefix_pearlie: prefixPearlie, prefix_stash: prefixStash }),
        },
        signal,
      );
    },
    resetPathMapping(signal) {
      return request<Destinations>(baseUrl + "/api/destinations/mapping", { method: "DELETE" }, signal);
    },
    deleteSiteFolder(site, signal) {
      return request<Destinations>(
        baseUrl + "/api/destinations/" + encodeURIComponent(site),
        { method: "DELETE" },
        signal,
      );
    },
    testRules(tags, signal) {
      return request<RulesTestResult>(
        baseUrl + "/api/rules/test",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tags }),
        },
        signal,
      );
    },
    saveProgress(bookId, page, signal, opts) {
      return request<ProgressResult>(
        baseUrl + "/api/library/stump/books/" + encodeURIComponent(bookId) + "/progress",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ page }),
          keepalive: opts?.keepalive,
        },
        signal,
      );
    },
  };
}

export const API_CONTEXT_KEY = Symbol("api");

export function setApi(api: Api): void {
  setContext(API_CONTEXT_KEY, api);
}

export function getApi(): Api {
  const api = getContext<Api>(API_CONTEXT_KEY);
  if (!api) {
    throw new Error("Api context missing");
  }
  return api;
}
