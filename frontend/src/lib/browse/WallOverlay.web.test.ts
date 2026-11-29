// WallOverlay web mode (flag on): Left, Right, Escape, panel, save states, reject menu
// @vitest-environment jsdom
import { describe, it, expect, afterEach, beforeEach, vi } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import WallOverlay from "./WallOverlay.svelte";
import { onePageGrid } from "./onePageGrid";
import type { Api, WebItem } from "../api/client";

beforeEach(() => {
  vi.stubEnv("VITE_UI_SHELL", "1");
});
afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

function post(over: Record<string, unknown> = {}): WebItem {
  return {
    source: "danbooru",
    post_id: "42",
    title: "Post 42",
    thumb_url: "/t/42",
    preview_url: "/p/42",
    width: 800,
    height: 600,
    media_kind: "image",
    tags: [{ name: "cat" }, { name: "dog" }],
    ...over,
  } as unknown as WebItem;
}

function setup(webOver: Record<string, unknown> = {}, item: WebItem = post()) {
  const web = { item, saveState: "idle" as const, onsave: vi.fn(), onprev: vi.fn(), onnext: vi.fn(), ...webOver };
  const onclose = vi.fn();
  const r = render(WallOverlay, {
    id: "",
    grid: onePageGrid([]),
    perPage: 1,
    api: {} as Api,
    toasts: { push: vi.fn(() => 1) },
    onstep: vi.fn(),
    onclose,
    web,
  });
  const layer = r.getByRole("dialog", { name: "Post viewer" });
  return { ...r, web, onclose, layer };
}

describe("WallOverlay web mode", () => {
  it("steps with Left and Right and closes with Escape", async () => {
    const { layer, web, onclose } = setup();
    await fireEvent.keyDown(layer, { key: "ArrowRight" });
    expect(web.onnext).toHaveBeenCalledTimes(1);
    await fireEvent.keyDown(layer, { key: "ArrowLeft" });
    expect(web.onprev).toHaveBeenCalledTimes(1);
    await fireEvent.keyDown(layer, { key: "Escape" });
    expect(onclose).toHaveBeenCalled();
  });

  it("disables Previous and Next without a neighbour", () => {
    const { getByLabelText } = setup({ onprev: undefined, onnext: undefined });
    expect((getByLabelText("Previous") as HTMLButtonElement).disabled).toBe(true);
    expect((getByLabelText("Next") as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows tags and the source line", () => {
    const { getByText } = setup();
    expect(getByText("cat")).toBeTruthy();
    expect(getByText(/Source: danbooru · Post 42/)).toBeTruthy();
  });

  it.each([
    ["idle", "Save"],
    ["in_library", "In library"],
  ] as const)("shows %s save state", (state, label) => {
    const { getByText } = setup({ saveState: state, savedHref: "/item/images/1" });
    expect(getByText(label)).toBeTruthy();
  });

  it("calls onsave from Save", async () => {
    const { getByText, web } = setup();
    await fireEvent.click(getByText("Save"));
    expect(web.onsave).toHaveBeenCalledTimes(1);
  });

  it("opens the reject menu on a tag when onreject is set", async () => {
    const onreject = vi.fn();
    const { getByText } = setup({ onreject });
    await fireEvent.click(getByText("cat"));
    await fireEvent.click(getByText("Reject this tag"));
    expect(onreject).toHaveBeenCalledWith("cat");
  });
});
