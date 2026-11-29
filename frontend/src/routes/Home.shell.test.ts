// @vitest-environment jsdom
import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import Home from "./Home.svelte";

describe("Home", () => {
  afterEach(() => {
    cleanup();
  });

  it("keeps the title and the empty text", () => {
    const { container } = render(Home);
    expect(container.querySelector(".ui-root h1")?.textContent).toBe("Home");
    expect(container.textContent).toContain("Nothing here yet");
  });
});
