// @vitest-environment jsdom
import { describe, it, expect, afterEach, beforeEach, vi } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import BookPage from "../book/BookPage.svelte";
import TagChips from "./TagChips.svelte";
import ItemPanel from "./ItemPanel.svelte";
import ZoomControls from "./ZoomControls.svelte";
import { createZoom } from "./zoomModel.svelte";

describe("detail page with VITE_UI_SHELL on", () => {
  beforeEach(() => vi.stubEnv("VITE_UI_SHELL", "1"));
  afterEach(() => {
    cleanup();
    vi.unstubAllEnvs();
  });

  it("BookPage gets the ui-root d52 wrapper and keeps Back and the title", async () => {
    const onback = vi.fn();
    const { container, getByLabelText, getByText } = render(BookPage, { props: { cover: "/c", title: "Big", onback } });
    expect(container.querySelector(".bp.ui-root.d52")).toBeTruthy();
    expect(getByText("Big")).toBeTruthy();
    await fireEvent.click(getByLabelText("Back"));
    expect(onback).toHaveBeenCalled();
  });

  it("TagChips drop the old class names", () => {
    const { container, getByLabelText } = render(TagChips, { props: { tags: [{ name: "cat" }], mode: "remove" } });
    expect(container.querySelector("ul.chips")).toBeNull();
    expect(container.querySelector("li.chip")).toBeNull();
    expect(getByLabelText("Remove cat")).toBeTruthy();
  });

  it("ItemPanel drops the old panel class and rating stars are 44 px", () => {
    const { container, getAllByRole } = render(ItemPanel, {
      props: {
        detail: { kind: "image", id: "1", title: "Pic", thumb_url: "/t", full_url: "/f", favorite: false, tags: [], rating: 3 } as never,
        tags: [], onrate: () => {}, onaddtag: () => {}, onremovetag: () => {}, onrejecttag: () => {},
      },
    });
    expect(container.querySelector(".panel")).toBeNull();
    const stars = getAllByRole("radio");
    expect(stars).toHaveLength(5);
    expect(stars[0].className).toContain("size-11");
  });

  it("ZoomControls render the zoom pill after a zoom", async () => {
    const zoom = createZoom();
    const { container } = render(ZoomControls, { props: { zoom } });
    zoom.setSizes(1000, 500, 2000, 1000);
    zoom.zoomAt(1, 0, 0);
    await vi.waitFor(() => expect(container.querySelector("[data-zoombar]")).toBeTruthy());
  });
});

describe("detail page with the flag off", () => {
  afterEach(cleanup);
  it("BookPage keeps today's root", () => {
    const { container } = render(BookPage, { props: { cover: "/c", title: "T", onback: () => {} } });
    expect(container.querySelector(".bp.d52")).toBeNull();
  });
});
