// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import App from "../App.svelte";

function job(id: string, extra: Record<string, unknown> = {}) {
  return { id, state: "queued", created_at: "2025-01-01T00:00:00Z", title: "Post " + id, source: "danbooru", target: "stash", progress: 0, ...extra };
}

describe("Queue with VITE_UI_SHELL on", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_UI_SHELL", "1");
    history.replaceState({}, "", "/queue");
    globalThis.fetch = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({ items: [job("a", { state: "running", progress: 0.4 }), job("b", { state: "failed" }), job("c", { state: "done" })] }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("renders the D-07 rows with the same controls and labels", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelectorAll(".ui-root li").length).toBe(3));
    expect(document.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow")).toBe("40");
    expect(document.querySelector('button[aria-label="Retry"]')).not.toBeNull();
    expect(document.querySelector('button[aria-label="Cancel"], button[aria-label="Remove"]')).not.toBeNull();
    expect([...document.querySelectorAll("button")].some((b) => b.textContent?.includes("Clear finished"))).toBe(true);
  });
});
