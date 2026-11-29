// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import App from "../App.svelte";
import queueSrc from "./Queue.svelte?raw";

// The Source cell: a truncated tabular-nums span with the full text in title.
const SRC = "span.tabular-nums[title]";

function job(id: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    state: "queued",
    created_at: "2025-01-01T00:00:00Z",
    title: "Post " + id,
    source: "danbooru",
    target: "stash",
    progress: 0,
    ...extra,
  };
}

describe("Queue wide row", () => {
  beforeEach(() => {
    history.replaceState({}, "", "/queue");
    globalThis.fetch = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            items: [job("a", { post_id: "12345" }), job("b"), job("c", { source: null, post_id: null })],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows 'source #post_id' in the Source column, with the full text in title", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelectorAll(SRC).length).toBe(3));
    const cols = [...document.querySelectorAll<HTMLElement>(SRC)];
    expect(cols[0].textContent).toBe("danbooru #12345");
    expect(cols[0].getAttribute("title")).toBe("danbooru #12345");
  });

  it("is null-safe: no post id, or no source, leaves clean text", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelectorAll(SRC).length).toBe(3));
    const cols = [...document.querySelectorAll<HTMLElement>(SRC)];
    expect(cols[1].textContent).toBe("danbooru");
    expect(cols[2].textContent).toBe("");
    expect(document.body.textContent).not.toMatch(/undefined|null|#undefined/);
  });

  it("keeps 'source → target' in the narrow row, with the source word in its own span", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelectorAll(".capitalize").length).toBe(3));
    const dest = [...document.querySelectorAll<HTMLElement>(".capitalize")].map((e) => e.parentElement as HTMLElement);
    expect(dest[0].textContent?.trim()).toBe("danbooru → Stash");
    expect(dest[0].querySelector(".capitalize")).toBeTruthy();
    expect(dest[2].textContent?.trim()).toBe("→ Stash");
  });

  it("CSS: container query at 640px adds the Source column", () => {
    expect(queueSrc).toContain("@container");
    expect(queueSrc).toContain("@[640px]:grid-cols-[56px_minmax(0,1fr)_200px_92px]");
    expect(queueSrc).toContain("@[640px]:block");
    expect(queueSrc).toContain("@[640px]:hidden");
  });
});
