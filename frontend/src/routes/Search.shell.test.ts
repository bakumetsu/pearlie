// @vitest-environment jsdom
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import App from "../App.svelte";

describe("Search with VITE_UI_SHELL on", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_UI_SHELL", "1");
    vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} unobserve() {} });
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    window.scrollTo = vi.fn();
    history.replaceState({}, "", "/");
    globalThis.fetch = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url, "http://localhost");
      const body = url.pathname === "/api/search" ? { sections: [] } : {};
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
    });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("renders the Discover header with the same controls and 44 px targets", async () => {
    render(App);
    await vi.waitFor(() => expect(document.querySelector(".ui-root button[aria-label^=\"Filters\"]")).not.toBeNull());
    expect(document.querySelector('.ui-root button[aria-label="Search"]')).not.toBeNull();
    expect(document.querySelector('button[aria-label^="Filters"]')!.className).toContain("size-11");
  });
});
