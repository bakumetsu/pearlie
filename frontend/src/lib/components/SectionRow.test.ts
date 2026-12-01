import { describe, it, expect } from "vitest";
import source from "./SectionRow.svelte?raw";

describe("SectionRow", () => {
  it("strip is a horizontal scroll container", () => {
    expect(source).toContain("overflow-x-auto");
    expect(source).toContain("min-w-0");
  });

  it("cards take the --tw width: N whole tiles plus half a tile, shrink and grow off", () => {
    expect(source).toContain("*:basis-[var(--tw)]");
    expect(source).toContain("*:shrink-0");
    expect(source).toContain("*:grow-0");
    expect(source).toContain("calc((100cqw - var(--cols) * 8px) / (var(--cols) + 0.5))");
  });

  it("the strip item count comes from container-query --cols rules", () => {
    expect(source).toContain("[--cols:2]");
    expect(source).toContain("var(--cols)");
    expect(source).toContain("style:--tw={TILE_W}");
  });

  it("wrappers do not widen the page", () => {
    expect(source).toContain('class="@container flex min-w-0 flex-col gap-2"');
    expect(source).toContain('"group/strip relative min-w-0 "');
  });

  it("See all is an arrow-right icon link with a label and a 44px target", () => {
    expect(source).toContain('aria-label="See all"');
    expect(source).toContain('<Icon name="arrow-right"');
    expect(source).not.toContain(">See all<");
    const i = source.indexOf('aria-label="See all"');
    const link = source.slice(source.lastIndexOf("<a", i), i);
    expect(link).toContain("size-11");
  });

  it("arrows are round translucent discs, 44px, shown on row hover or focus-visible", () => {
    expect(source).toContain("size-11");
    expect(source).toContain("rounded-full");
    expect(source).toContain("bg-black/55");
    expect(source).toContain("opacity-0");
    expect(source).toContain("-translate-y-1/2");
    expect(source).toContain("group-hover/strip:opacity-100");
    expect(source).toContain("focus-visible:opacity-100");
  });

  it("arrows are hidden on touch devices", () => {
    expect(source).toContain("pointer-coarse:hidden");
  });

  it("strip: N whole tiles plus half a tile from container queries", () => {
    for (const [min, n] of [[304, 2], [512, 3], [720, 4], [1136, 6], [1760, 9]]) {
      expect(source).toContain(`@min-[${min}px]:[--cols:${n}]`);
    }
    expect(source).toContain("calc((100cqw - var(--cols) * 8px) / (var(--cols) + 0.5))");
  });

  it("arrow state refreshes when tiles load or change, not only on strip scroll or resize", () => {
    expect(source).toContain("new MutationObserver(watchChildren)");
    expect(source).toContain("childList: true");
    expect(source).toContain("roInst.observe(el)");
  });

  it("strip uses the dragScroll action and keeps the scroll metrics hook", () => {
    expect(source).toContain("use:dragScroll");
    expect(source).toContain("onscroll={updateMetrics}");
    expect(source).toContain("pointer-fine:cursor-grab");
  });
});
