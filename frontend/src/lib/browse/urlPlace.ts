import { SvelteURLSearchParams } from "svelte/reactivity";
import { pageOf } from "./pager";

// Where an infinite web list stands, kept in the URL: `page` = page of the top tile, `at` = its post id.
export type Place = { page: number; at: string | null };

const MAX_AT = 64;

// `at` without `page`, an empty `at` or one over 64 characters is ignored (top of page N).
export function readPlace(query: URLSearchParams): Place {
  const raw = query.get("page");
  const page = pageOf(raw);
  const at = query.get("at");
  const ok = raw !== null && at !== null && at.length > 0 && at.length <= MAX_AT;
  return { page, at: ok ? at : null };
}

// The query string (no "?") with `page` and `at` set. Page 1 writes neither; other params pass through.
export function writePlace(query: URLSearchParams, page: number, at: string | null): string {
  const qs = new SvelteURLSearchParams(query);
  qs.delete("page");
  qs.delete("at");
  if (page > 1) {
    qs.set("page", String(page));
    if (at && at.length <= MAX_AT) qs.set("at", at);
  }
  return qs.toString();
}

// The post id of a grid key `source:post_id`.
export function atOfKey(key: string, source: string): string | null {
  const prefix = source + ":";
  return key.startsWith(prefix) ? key.slice(prefix.length) : null;
}
