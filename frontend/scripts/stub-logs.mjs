// Stub for the log viewer routes (T-520, D-60): GET /api/logs, GET /api/logs/{date}, PUT /api/logs/settings.
// Today's file grows by one line per call to a poll with `after`, so Follow shows new lines.
const SOURCES = ["jobs", "sites", "stash", "stump", "browse", "update", "system"];
const LEVELS = ["debug", "info", "warning", "error"];
const RANK = { debug: 0, info: 1, warning: 2, error: 3 };
const DAYS = ["2026-12-02", "2026-12-01", "2026-11-30"];

let debug = false;
let extra = 0;

function make(day, i) {
  const level = i % 23 === 0 ? "error" : i % 7 === 0 ? "warning" : i % 5 === 0 ? "debug" : "info";
  const source = SOURCES[i % SOURCES.length];
  const job = source === "jobs" ? `j${(i % 4) + 1}` : null;
  const sec = (i * 37) % 86400;
  const hh = String(Math.floor(sec / 3600)).padStart(2, "0");
  const mm = String(Math.floor((sec % 3600) / 60)).padStart(2, "0");
  const ss = String(sec % 60).padStart(2, "0");
  const msg =
    level === "error"
      ? `Download failed for post ${i} code=429`
      : source === "jobs"
        ? `Job step ${i} step=fetch done`
        : `${source} request ${i} completed`;
  const fields = level === "error" ? [["code", "429"]] : [];
  return {
    pos: i * 100,
    ts: `${day} ${hh}:${mm}:${ss}.000`,
    level,
    logger: `pearlie.${source}`,
    source,
    job,
    ref: null,
    step: source === "jobs" ? "fetch" : null,
    msg,
    fields,
    text: msg,
  };
}

function dayLines(day) {
  const n = day === DAYS[0] ? 400 + extra : 250;
  return Array.from({ length: n }, (_, i) => make(day, i + 1)).sort((a, b) => (a.ts < b.ts ? -1 : 1));
}

export function logsRoute(url, method, body) {
  if (url.pathname === "/api/logs" && method === "GET") {
    return {
      debug,
      keep_days: 7,
      dir_name: "logs",
      cap_bytes: 20971520,
      files: DAYS.map((date) => ({ date, size_bytes: 64000, lines: date === DAYS[0] ? 400 + extra : 250 })),
    };
  }
  if (url.pathname === "/api/logs/settings" && method === "PUT") {
    debug = !!JSON.parse(body || "{}").debug;
    return { debug };
  }
  const m = url.pathname.match(/^\/api\/logs\/([\d-]+)$/);
  if (!m || method !== "GET") return null;
  const day = m[1];
  const p = url.searchParams;
  const level = p.get("level") || "info";
  const limit = Number(p.get("limit") || 200);
  const q = (p.get("q") || "").toLowerCase();
  const src = p.get("source") ? p.get("source").split(",") : null;
  const job = p.get("job");
  const from = p.get("from");
  const to = p.get("to");
  const after = p.get("after");
  if (after !== null && day === DAYS[0]) extra += 1;
  const all = dayLines(day);
  const tail = all.length * 100;
  let hit = all.filter(
    (l) =>
      RANK[l.level] >= RANK[level] &&
      (!q || l.text.toLowerCase().includes(q)) &&
      (!src || src.includes(l.source)) &&
      (!job || l.job === job) &&
      (!from || l.ts.slice(11, 19) >= (from.length === 5 ? `${from}:00` : from)) &&
      (!to || l.ts.slice(11, 19) <= (to.length === 5 ? `${to}:00` : to)),
  );
  const base = { date: day, level, partial: false, scanned_to: null, reset: false, next_day: null, tail };
  if (after !== null) {
    const lines = hit.filter((l) => l.pos > Number(after)).slice(0, limit);
    return { ...base, lines, next_cursor: null };
  }
  const cursor = p.get("cursor");
  if (cursor) hit = hit.filter((l) => l.pos < Number(cursor));
  const lines = hit.slice(-limit);
  return { ...base, lines, next_cursor: hit.length > limit ? String(lines[0].pos) : null };
}

export { LEVELS };
