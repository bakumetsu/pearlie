// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import App from "../App.svelte";

function entry(token: string, days: number) {
  return {
    token,
    expires_at: new Date(Date.now() + days * 86_400_000 - 3_600_000).toISOString(),
    retention_days: 7,
    item: { kind: "image", id: token, title: "Item " + token, size_bytes: 1000 },
  };
}

describe("Trash", () => {
  beforeEach(() => {
      history.replaceState({}, "", "/trash");
    globalThis.fetch = vi.fn().mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ retention_days: 7, items: [entry("a", 5), entry("b", 2)] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("keeps row actions, the soon chip and the confirm-one row", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelector('button[aria-label="Restore Item a"]')).not.toBeNull());
    expect(document.body.textContent).toContain("2 days left");
    await fireEvent.click(document.querySelector('button[aria-label="Delete Item a for good"]')!);
    await vi.waitFor(() => expect(document.querySelector('[role="alert"]')?.textContent).toContain("Delete Item a for good?"));
    expect([...document.querySelectorAll("[role=\"alert\"] button")].map((b) => b.textContent?.trim())).toContain("Delete");
  });

  it("opens the empty-trash dialog with today's text", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelector('button[aria-label="Empty trash"]')).not.toBeNull());
    await fireEvent.click(document.querySelector('button[aria-label="Empty trash"]')!);
    await vi.waitFor(() => expect(document.body.textContent).toContain("2 items, 2 KB are deleted for good. This cannot be undone."));
  });
});
