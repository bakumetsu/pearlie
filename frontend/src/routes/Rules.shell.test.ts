// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import { screen, fireEvent } from "@testing-library/dom";
import Rules from "./Rules.svelte";

const hoisted = vi.hoisted(() => ({ api: null as unknown }));

vi.mock("../lib/ctx", () => ({ getRouter: () => ({ navigate: vi.fn() }) }));
vi.mock("../lib/api/client", async (orig) => ({
  ...((await orig()) as Record<string, unknown>),
  getApi: () => hoisted.api,
}));

const BODY = {
  version: 1,
  base_list: { read_only: true, tags: ["a"] },
  reject: ["gore"],
  warn: [],
  require: [],
  mapping: [{ pattern: "cat", to: "stash_tag" }],
};

describe("Rules with VITE_UI_SHELL on", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_UI_SHELL", "1");
    hoisted.api = { getRules: vi.fn().mockResolvedValue(BODY), putRules: vi.fn(), testRules: vi.fn() };
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
  });

  it("keeps the labels and shows the save bar after an edit", async () => {
    render(Rules);
    await vi.waitFor(() => expect(screen.queryByLabelText("Add to Reject")).not.toBeNull());
    expect(screen.getByLabelText("Remove gore")).toBeTruthy();
    expect(screen.getByLabelText("Remove mapping cat")).toBeTruthy();
    expect(screen.getByLabelText("Mapping target")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).className).toContain("sr-only");
    await fireEvent.click(screen.getByLabelText("Remove gore"));
    await vi.waitFor(() => expect(screen.queryByRole("region", { name: "Unsaved changes" })).not.toBeNull());
    expect(screen.getByRole("button", { name: "Save" })).toBeTruthy();
  });
});
