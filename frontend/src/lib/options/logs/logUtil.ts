import type { LogLevel, LogLine, LogSource } from "../../api/client";

export const SOURCES: { id: LogSource; label: string }[] = [
  { id: "jobs", label: "Jobs" },
  { id: "sites", label: "Sites" },
  { id: "stash", label: "Stash" },
  { id: "stump", label: "Stump" },
  { id: "browse", label: "Browse" },
  { id: "update", label: "Update" },
  { id: "system", label: "System" },
];

export const MIN_QUERY = 2;

export function time(ts: string): string {
  return ts.slice(11, 19);
}

export function asText(l: LogLine): string {
  return l.ts ? `${l.ts} ${l.level.toUpperCase()}  ${l.logger}  ${l.text}` : l.text;
}

export function levelWord(level: LogLevel): string {
  return level;
}

/** "09:30" -> "09:30:00", so two time inputs compare as strings. */
export function clock(v: string): string {
  return v.length === 5 ? `${v}:00` : v;
}

export function badRange(from: string, to: string): boolean {
  return !!from && !!to && clock(from) > clock(to);
}

/** The message for the collapsed row: ref, step= and key=value fields are shown elsewhere. */
export function shortMsg(l: LogLine): string {
  const drop = new Set(l.fields.map(([k, v]) => `${k}=${v}`));
  const out: string[] = [];
  for (const tok of l.msg.split(/\s+/)) {
    if (!tok) continue;
    if (l.ref && tok === l.ref) continue;
    if (l.step && tok === `step=${l.step}`) {
      out.push(l.step);
      continue;
    }
    if (drop.has(tok)) continue;
    out.push(tok);
  }
  return out.length ? out.join(" ") : l.msg;
}

export type Segment = { text: string; hit: boolean };

/** Split text on case-insensitive matches of q, for <mark> display. */
export function segments(text: string, q: string): Segment[] {
  if (q.length < MIN_QUERY) return [{ text, hit: false }];
  const out: Segment[] = [];
  const hay = text.toLowerCase();
  const needle = q.toLowerCase();
  let at = 0;
  for (;;) {
    const i = hay.indexOf(needle, at);
    if (i < 0) break;
    if (i > at) out.push({ text: text.slice(at, i), hit: false });
    out.push({ text: text.slice(i, i + needle.length), hit: true });
    at = i + needle.length;
  }
  if (at < text.length || out.length === 0) out.push({ text: text.slice(at), hit: false });
  return out;
}
