/* global console, process, URL */
// Dev-only fixture API for the UI checks. No real Stash, Stump or site calls, no secrets.
// Start: node scripts/stub-api.mjs [port]  (default 8010; Vite: --config vite.stub.config.ts)
// /__expire: debug key expired. /__error: real 500 on it and on later GETs; DELETE debug-key clears it.
import http from "node:http";
import fs from "node:fs";
import { fileURLToPath } from "node:url";
import { logsRoute } from "./stub-logs.mjs";

const JSON_HEADERS = { "content-type": "application/json" };
const TTL = { never: null, "1h": 3600e3, "24h": 86400e3, "7d": 7 * 86400e3 };
const OFF = { state: "off", id: null, created_at: null, expires_at: null, last_used_at: null, uses_approx: 0 };

// Merged Discover row fixtures (D-38). Flat placeholder thumbs, no real site.
const RAIL = [
  ["danbooru", "Danbooru", "#4f8cff"],
  ["gelbooru", "Gelbooru", "#3fb97f"],
  ["rule34", "Rule34", "#d9a441"],
  ["nhentai", "nhentai", "#e0568a"],
];
const thumb = (color, label) =>
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="300" height="400"><rect width="300" height="400" fill="${color}" opacity="0.35"/><text x="150" y="210" font-size="40" text-anchor="middle" fill="#888">${label}</text></svg>`,
  );
const webItem = (source, color, n) => ({
  source,
  post_id: String(1000 + n),
  thumb_url: thumb(color, `${source[0].toUpperCase()}${n}`),
  preview_url: thumb(color, `${source[0].toUpperCase()}${n}`),
  media_kind: source === "danbooru" && n === 2 ? "video" : "image", // danbooru:1002 is the video post
  title: null,
  tags: source === "danbooru" && n === 1 ? [{ name: "cat" }, { name: "solo" }, { name: "outdoors" }, { name: "looking_at_viewer" }] : [],
  width: 300,
  height: 400,
  page_count: null,
  target: "stash",
  saveable: true,
  saved: null,
  owned: false,
  blur: null,
  gif_url: null,
});
// Other sources: created on first PUT from the images defaults.
const viewOther = {};
let viewImages = { mode: "grid", per_page: 60, zoom: 3, per_page_options: [60], per_page_max: 200, modes: ["grid", "wall", "masonry", "list"] };
// Scenarios: ok, partial (Gelbooru failed), slow (Rule34 late: pending on the first call), failed, empty, loading (never answers).
// Set with /__merged?mode=<name>; the default is ok.
function mergedRow(mode, have, call) {
  const per = 12;
  const states = Object.fromEntries(RAIL.map(([id]) => [id, "ok"]));
  if (mode === "partial") states.gelbooru = "error";
  if (mode === "slow") states.rule34 = "pending";
  if (mode === "failed") for (const id of Object.keys(states)) states[id] = "error";
  if (mode === "empty") for (const id of Object.keys(states)) states[id] = "empty";
  const slowDone = mode === "slow" && call > 1; // the poll after the first answer
  if (slowDone) states.rule34 = "ok";
  const lists = RAIL.map(([id, , color]) => (states[id] === "ok" ? Array.from({ length: per }, (_, i) => webItem(id, color, i + 1)) : []));
  // `have` sites keep their rounds first; a late site is appended after them.
  const order = RAIL.map((_, i) => i).sort((a, b) => Number(have.includes(RAIL[b][0])) - Number(have.includes(RAIL[a][0])));
  const items = [];
  for (let i = 0; i < per; i++) for (const k of order) if (lists[k][i]) items.push(lists[k][i]);
  return {
    items,
    sites: RAIL.map(([id, title]) => ({
      id,
      title,
      state: states[id],
      count: states[id] === "ok" ? per : 0,
      message: states[id] === "error" ? "The site did not answer" : null,
    })),
    hidden: mode === "empty" ? 3 : 0,
    pending: states.rule34 === "pending",
  };
}

// Library fixtures (T-445): deterministic items for Library strips and See-all. Flat placeholder thumbs.
// Set with /__library?mode=ok|empty|error|loading; the default is ok.
const LIB = {
  "/api/library/stash/images": ["image", "#4f8cff", 150],
  "/api/library/stash/videos": ["video", "#d9a441", 90],
  "/api/library/stump/series": ["series", "#3fb97f", 60],
  "/api/library/stump/books": ["book", "#e0568a", 80],
};
const libThumb = (color, label, w, h) =>
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="${w}" height="${h}" fill="${color}" opacity="0.35"/><text x="${w / 2}" y="${h / 2}" font-size="40" text-anchor="middle" fill="#888">${label}</text></svg>`,
  );
function libItem(kind, color, n) {
  const sq = kind === "video" ? [640, 360] : [300, 450];
  return {
    kind,
    id: `${kind}-${n}`,
    title: `${kind[0].toUpperCase()}${kind.slice(1)} ${n}`,
    thumb_url: libThumb(color, `${kind[0].toUpperCase()}${n}`, sq[0], sq[1]),
    rating: n % 4 === 0 ? 4 : n % 5 === 0 ? 5 : null,
    favorite: n % 7 === 0,
    tags: ["alpha", "beta"],
    width: sq[0],
    height: sq[1],
    duration_s: kind === "video" ? 60 + n * 13 : null,
    preview_url: null,
    studio: null,
    date: null,
    size_bytes: 1000000 + n,
    file_name: `${kind}-${n}`,
    gif_url: null,
    page_count: kind === "book" || kind === "series" ? 20 + n : null,
    read_page: null,
    book_count: kind === "series" ? 3 + (n % 5) : null,
    read_count: kind === "series" ? n % 3 : null,
    blur: null,
    added_at: new Date(Date.UTC(2026, 0, 1) + n * 86400e3).toISOString(),
  };
}

export function createStub() {
  let key = { ...OFF };
  let failing = false;
  let mergedMode = "ok";
  let mergedCalls = 0;
  let libMode = "ok";
  let moveGroups = 0;
  const movedBooks = new Map();
  let readerMode = "ok"; // reader only: ok, empty (0 pages), pagefail (every page image 404)
  let rulesState = null;
  const rulesBody = () =>
    rulesState ??
    (rulesState =
      process.env.STUB_RULES === "empty"
        ? { version: 1, base_list: { read_only: true, tags: [] }, reject: [], warn: [], require: [], mapping: [] }
        : {
            version: 1,
            base_list: { read_only: true, tags: ["lolicon", "shotacon", "guro"] },
            reject: ["gore", "scat", "netorare"],
            warn: ["ntr", "futanari"],
            require: [],
            mapping: [{ pattern: "original", to: "stash_tag" }, { pattern: "artist:*", to: "comicinfo:Writer" }],
          });
  return http.createServer((req, res) => {
    const url = new URL(req.url, "http://stub");
    let body = "";
    req.on("data", (chunk) => (body += chunk));
    req.on("end", () => {
      const send = (status, payload) => {
        res.writeHead(status, JSON_HEADERS);
        res.end(payload === undefined ? undefined : JSON.stringify(payload));
      };
      if (url.pathname === "/__error") {
        failing = true;
        return send(500, { detail: "stub error" });
      }
      if (url.pathname === "/__expire") {
        key = { ...key, state: "expired", expires_at: new Date(Date.now() - 2 * 3600e3).toISOString() };
        return send(200, { ok: true });
      }
      // View settings (wall overlay shots): kept in memory; PUT merges the body.
      if (url.pathname === "/api/view-settings" && req.method === "GET") return send(200, { sources: { stash_images: viewImages, ...viewOther } });
      const vs = url.pathname.match(/^\/api\/view-settings\/([a-z_]+)$/);
      if (vs && req.method === "PUT") {
        const cur = vs[1] === "stash_images" ? viewImages : (viewOther[vs[1]] ?? { ...viewImages });
        const next = { ...cur, ...JSON.parse(body || "{}") };
        if (vs[1] === "stash_images") viewImages = next; else viewOther[vs[1]] = next;
        return send(200, next);
      }
      if (url.pathname === "/__merged") {
        mergedMode = url.searchParams.get("mode") ?? "ok";
        mergedCalls = 0;
        return send(200, { mode: mergedMode });
      }
      if (url.pathname === "/__reader") {
        readerMode = url.searchParams.get("mode") ?? "ok";
        return send(200, { mode: readerMode });
      }
      if (url.pathname === "/__library") {
        libMode = url.searchParams.get("mode") ?? "ok";
        return send(200, { mode: libMode });
      }
      if (LIB[url.pathname] && req.method === "GET") {
        if (libMode === "loading") return; // never answers: the loading frame
        if (libMode === "error") return send(500, { detail: "stub error" });
        const [kind, color, total] = LIB[url.pathname];
        const size = Number(url.searchParams.get("page_size") ?? "40");
        const page = Number(url.searchParams.get("page") ?? "1");
        const all = libMode === "empty" ? 0 : url.searchParams.get("favorite") === "true" ? Math.floor(total / 7) : total;
        const fav = url.searchParams.get("favorite") === "true";
        const items = [];
        for (let i = (page - 1) * size; i < Math.min(all, page * size); i++) items.push(libItem(kind, color, fav ? (i + 1) * 7 : i + 1));
        const pages = Math.max(1, Math.ceil(all / size));
        return send(200, { items, page, page_size: size, total: all, pages, next_page: page < pages ? page + 1 : null, seed: null });
      }
      if (url.pathname === "/api/stub/video.mp4" && process.env.STUB_VIDEO) {
        const size = fs.statSync(process.env.STUB_VIDEO).size;
        const m = /bytes=(\d*)-(\d*)/.exec(req.headers.range ?? "");
        const a = m ? Number(m[1] || 0) : 0;
        const b = m && m[2] ? Number(m[2]) : size - 1;
        res.writeHead(m ? 206 : 200, { "content-type": "video/mp4", "accept-ranges": "bytes", "content-length": b - a + 1, ...(m ? { "content-range": `bytes ${a}-${b}/${size}` } : {}) });
        return fs.createReadStream(process.env.STUB_VIDEO, { start: a, end: b }).pipe(res);
      }
      const pg = url.pathname.match(/^\/api\/stub\/page\/(\d+)\.svg$/);
      if (pg && readerMode === "pagefail") return send(404, { detail: "stub page fail" });
      if (pg) {
        res.writeHead(200, { "content-type": "image/svg+xml" });
        return res.end(`<svg xmlns="http://www.w3.org/2000/svg" width="200" height="300"><rect width="200" height="300" fill="#2a5a45"/><text x="100" y="160" font-size="40" text-anchor="middle" fill="#fff" opacity=".6">${pg[1]}</text></svg>`);
      }
      // Remove from series (T-501): stateful stub. Moved book ids are hidden from the series detail until Undo.
      const mt = url.pathname.match(/^\/api\/library\/stump\/series\/([\w-]+)\/move-targets$/);
      if (mt && req.method === "GET") {
        const q = (url.searchParams.get("q") ?? "").toLowerCase();
        const all = Array.from({ length: 12 }, (_, i) => ({ id: `s-${i + 20}`, title: `Series ${i + 20} Stub`, thumb_url: libThumb("#3fb97f", `S${i + 20}`, 72, 104), book_count: 3 + (i % 4), matched: i < 4 }));
        const series = q ? all.filter((t) => t.title.toLowerCase().includes(q)).map((t) => ({ ...t, matched: true })) : all;
        return send(200, { oneshots: { available: true, name: "Oneshots" }, series, suggested: !q, pending_moves: 0 });
      }
      const rb = url.pathname.match(/^\/api\/library\/stump\/series\/([\w-]+)\/remove-books$/);
      if (rb && req.method === "POST") {
        let raw = "";
        req.on("data", (c) => (raw += c));
        req.on("end", () => {
          const body = JSON.parse(raw || "{}");
          const group = `g-${++moveGroups}`;
          movedBooks.set(group, { series: rb[1], ids: body.book_ids });
          send(200, { group, moved: body.book_ids.map((id) => ({ book_id: id, new_series_id: body.to.series_id ?? "oneshots", title: id })), failed: [], series_emptied: false });
        });
        return;
      }
      const um = url.pathname.match(/^\/api\/library\/stump\/moves\/([\w-]+)\/undo$/);
      if (um && req.method === "POST") {
        const rec = movedBooks.get(um[1]);
        movedBooks.delete(um[1]);
        return send(200, { restored: (rec?.ids ?? []).map((id) => ({ book_id: id, series_id: rec.series })), failed: [] });
      }
      // Item detail (T-447): one fixture per kind, ids as in the list above. Flat placeholder media.
      const det = url.pathname.match(/^\/api\/library\/(images|videos|series|books)\/([\w-]+)$/);
      if (det && req.method === "GET") {
        if (libMode === "loading") return;
        if (libMode === "error") return send(500, { detail: "stub error" });
        const [, path, id] = det;
        const [kind, color] = Object.values(LIB).find(([k]) => k + (k === "series" ? "" : "s") === path);
        const n = Number(id.split("-").pop()) || 1;
        const item = libItem(kind, color, n);
        if (kind === "book" && readerMode === "empty") item.page_count = 0;
        const names = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu"];
        const detail = {
          ...item,
          id,
          ...(kind === "book" ? { read_page: 7 } : {}),
          author: kind === "series" || kind === "book" ? "Stub Author" : "",
          tags: names.slice(0, kind === "image" ? 12 : 3).map((name) => ({ name })),
          inherited_tags: kind === "series" ? [{ name: "inherited" }] : [],
          full_url: kind === "image" ? libThumb(color, "Full", 1200, 1800) : null,
          stream_url: kind === "video" && process.env.STUB_VIDEO ? "/api/stub/video.mp4" : null,
          mime: kind === "video" ? "video/mp4" : null,
          fallback_streams: [],
          stash_link: null,
          books: kind === "series" ? Array.from({ length: item.book_count ?? 3 }, (_, i) => ({ ...libItem("book", color, i + 1), id: `book-${i + 1}`, read_page: i === 0 ? 20 : i === 1 ? 7 : null })).filter((b) => ![...movedBooks.values()].some((m) => m.series === id && m.ids.includes(b.id))) : [],
          can_edit: kind === "series",
          pending_moves: 0,
          notice: null,
          source_url_text: null,
          page_url: kind === "book" ? "/api/stub/page/{n}.svg" : null,
          page_thumb_url: kind === "book" ? "/api/stub/page/{n}.svg" : null,
        };
        return send(200, detail);
      }
      // Web book (T-475): a nhentai-style book with many tags so the side panel overflows.
      const wb = url.pathname.match(/^\/api\/media\/web\/(\w+)\/([\w-]+)\/book$/);
      if (wb) {
        const tags = { artist: ["artist one"], parody: ["original"], character: ["alice", "bob"], tag: Array.from({ length: 60 }, (_, i) => `tag number ${i + 1}`) };
        return send(200, { title: "Web book stub", title_main: "Web book stub", title_sub: null, name_lines: [], tags, page_count: 24, page_url: "/api/stub/page/{n}.svg", page_thumb_url: "/api/stub/page/{n}.svg", item: webItem(wb[1], "#4f8cff", 1) });
      }
      // Recommendation panel (T-447): flat placeholder rows, a few saved.
      if ((url.pathname === "/api/recommend" || url.pathname === "/api/recommend/random") && req.method === "GET") {
        const lim = Number(url.searchParams.get("limit") ?? "5");
        const items = Array.from({ length: lim }, (_, i) => ({
          id: String(2000 + i),
          source: "nhentai",
          title: `Recommended title number ${i + 1}`,
          author: i % 2 ? "Some Author" : "",
          thumb_url: libThumb("#e0568a", `R${i + 1}`, 300, 450),
          saveable: true,
          saved: i === 1 ? { kind: "book", id: "book-1" } : null,
        }));
        return send(200, { items });
      }
      const icon = url.pathname.match(/^\/api\/site-icons\/(\w+)$/);
      if (icon) {
        const c = (RAIL.find((r) => r[0] === icon[1]) ?? [0, 0, "#888"])[2];
        res.writeHead(200, { "content-type": "image/svg+xml" });
        return res.end(`<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22"><rect width="22" height="22" fill="${c}"/><circle cx="11" cy="11" r="5" fill="#fff"/></svg>`);
      }
      if (url.pathname === "/api/search/filters") {
        const web = { search: true, order: ["newest", "rating"], rating: ["safe", "questionable", "explicit"], per_page_options: [20, 40, 60] };
        return send(200, { sources: { danbooru: web, gelbooru: web, rule34: web } });
      }
      if (url.pathname === "/api/search") {
        const id = (url.searchParams.get("sources") ?? "danbooru").split(",")[0];
        if (id === "stash_images") {
          // T-453 (b): a local image row in Search, for the layer-in-URL check.
          const items = Array.from({ length: 12 }, (_, i) => libItem("image", "#4f8cff", i + 1));
          return send(200, { query: url.searchParams.get("q") ?? "", sections: [{ id, title: "Images", total: 12, pages: 1, page_size: 12, items }] });
        }
        const color = (RAIL.find(([r]) => r === id) ?? RAIL[0])[2];
        const items = Array.from({ length: 24 }, (_, i) => webItem(id, color, i + 1));
        return send(200, { query: url.searchParams.get("q") ?? "", sections: [{ id, title: id, total: 240, pages: 10, page_size: 24, items }] });
      }
      if (url.pathname === "/api/discover/merged") {
        if (mergedMode === "loading") return; // never answers: the loading frame
        const have = (url.searchParams.get("have") ?? "").split(",").filter(Boolean);
        return send(200, mergedRow(mergedMode, have, ++mergedCalls));
      }
      if (url.pathname === "/api/discover/merged/list") {
        const page = Number(url.searchParams.get("page") ?? "1");
        const items = [];
        for (let i = 0; i < 12; i++) for (const [id, , color] of RAIL) items.push(webItem(id, color, (page - 1) * 12 + i + 1));
        return send(200, { items, page, next_page: page < 3 ? page + 1 : null, sites: RAIL.map(([id]) => ({ id, state: "ok", count: 12 })) });
      }
      if (url.pathname === "/api/options/debug-key") {
        if (req.method === "DELETE") {
          key = { ...OFF };
          failing = false;
          res.writeHead(204);
          return res.end();
        }
        if (failing) return send(500, { detail: "stub error" });
        if (req.method === "GET") return send(200, key);
        if (req.method === "POST") {
          let ttl;
          try {
            ttl = JSON.parse(body || "{}").ttl ?? "24h";
          } catch {
            return send(400, { detail: "bad json" });
          }
          if (!(ttl in TTL)) return send(400, { detail: "bad ttl" });
          const now = Date.now();
          key = {
            state: "active",
            id: "dk_7f3a91",
            created_at: new Date(now).toISOString(),
            expires_at: TTL[ttl] === null ? null : new Date(now + TTL[ttl]).toISOString(),
            last_used_at: new Date(now - 420e3).toISOString(),
            uses_approx: 12,
          };
          return send(200, { key: "pdk_stub_not_a_secret", id: key.id, expires_at: key.expires_at });
        }
      }
      // Connections (T-514): without this the catch-all {} left `connections` undefined and Edit crashed.
      if (url.pathname === "/api/connections" && req.method === "GET") {
        const conn = (name, address, set) => ({
          name,
          address,
          key: set ? "set" : "missing",
          address_fixed: false,
          address_locked: false,
          key_locked: false,
          fields: [{ id: "api_key", label: "API key", state: set ? "set" : "missing", locked: false, primary: true }],
        });
        return send(200, {
          can_store: true,
          connections: [
            conn("danbooru", "http://danbooru.stub.invalid", true),
            conn("gelbooru", "http://gelbooru.stub.invalid", false),
            conn("rule34", "http://rule34.stub.invalid", false),
            conn("nhentai", "http://nhentai.stub.invalid", false),
            conn("stash", "http://stash.stub.invalid", true),
            conn("stump", "http://stump.stub.invalid", true),
          ],
        });
      }
      // Jobs (T-466): one running, one failed, two done, for the Queue groups.
      if (url.pathname === "/api/jobs" && req.method === "GET") {
        const job = (n, state) => ({ id: `job-${n}`, source: "danbooru", post_id: String(n), title: `Job ${n}`, thumb_url: "/api/stub/thumb/" + n, target: "stash", state, progress: state === "done" ? 1 : 0.4, eta_s: null, pages_done: null, pages_total: null, error: state === "failed" ? "boom" : null, error_code: null, library_ref: null, created_at: new Date(Date.now() - n * 6e4).toISOString(), finished_at: state === "done" ? new Date(Date.now() - n * 3e4).toISOString() : null });
        return send(200, { items: [job(1, "running"), job(2, "failed"), job(3, "done"), job(4, "done")] });
      }
      // Log viewer (T-520, D-60): files, lines with filters, debug switch.
      if (url.pathname.startsWith("/api/logs")) {
        const out = logsRoute(url, req.method, body);
        if (out) return send(200, out);
      }
      // Changelog (T-515, D-57): ChangelogOut with every group type, commit ids, a Dev entry and What's new.
      if (url.pathname === "/api/update/changelog" && req.method === "GET") {
        const item = (i, area) => ({ area, text: `Change number ${i} with a line long enough to wrap on a narrow phone screen.`, commits: i % 2 ? ["abc1234"] : ["abc1234", "def5678"] });
        const group = (type, n, area) => ({ type, items: Array.from({ length: n }, (_, i) => item(i + 1, i === 2 ? null : area)) });
        const entry = (kind, version, date, groups) => ({ kind, version, date, groups, more: 0, more_url: null, source: kind === "dev" ? "commits" : "release" });
        const full = [group("added", 3, "Discover"), group("changed", 2, "See all"), group("fixed", 4, "Trash"), group("security", 1, "Update")];
        const dev = entry("dev", "0.12.0-dev.7", "2026-12-01", [group("added", 2, "Options"), group("fixed", 2, "Queue")]);
        const v11 = entry("main", "0.11.0", "2026-11-30", full);
        const v10 = entry("main", "0.10.0", "2026-11-29", [group("added", 2, "Search"), group("removed", 1, "Reader"), group("deprecated", 1, "Proxy")]);
        const v9 = entry("main", "0.9.0", "2026-11-20", [group("fixed", 3, "Library")]);
        return send(200, { default_filter: "dev", unavailable: false, stale: false, entries: [dev, v11, v10, v9], whats_new: [v11, v10], has_more: false });
      }
      // Rules (T-450): filled by default, STUB_RULES=empty for empty lists.
      if (url.pathname === "/api/rules" && req.method === "GET") return send(200, rulesBody());
      if (url.pathname === "/api/rules" && req.method === "PUT") {
        try {
          rulesState = { ...JSON.parse(body || "{}") };
        } catch {
          return send(400, { detail: "bad json" });
        }
        rulesState.version = (rulesState.version ?? 1) + 1;
        return send(200, rulesBody());
      }
      if (url.pathname === "/api/rules/test" && req.method === "POST") {
        const tags = JSON.parse(body || "{}").tags ?? [];
        if (tags.some((t) => rulesBody().reject.includes(t))) return send(200, { decision: "reject", layer: "user", rule: tags[0] });
        if (tags.some((t) => rulesBody().warn.includes(t))) return send(200, { decision: "warn", layer: "user", rule: tags[0] });
        return send(200, { decision: "allow", layer: null, rule: null });
      }
      if (failing) return send(500, { detail: "stub error" });
      send(200, {});
    });
  });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const port = Number(process.argv[2] ?? 8010);
  createStub().listen(port, "127.0.0.1", () => console.log(`stub api on 127.0.0.1:${port}`));
}
