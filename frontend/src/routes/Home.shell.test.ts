// @vitest-environment jsdom
import { describe, it, expect, afterEach, vi } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import Home from "./Home.svelte";

describe("Home", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
  });

  it("keeps the title and the empty text with the flag off", () => {
    const { container } = render(Home);
    expect(container.querySelector("h1")?.textContent).toBe("Home");
    expect(container.textContent).toContain("Nothing here yet");
    expect(container.querySelector(".ui-root")).toBeNull();
  });

  it("keeps the title and the empty text with the flag on", () => {
    vi.stubEnv("VITE_UI_SHELL", "1");
    const { container } = render(Home);
    expect(container.querySelector(".ui-root h1")?.textContent).toBe("Home");
    expect(container.textContent).toContain("Nothing here yet");
  });
});
