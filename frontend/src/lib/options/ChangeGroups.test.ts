// @vitest-environment jsdom
import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup } from "@testing-library/svelte";
import ChangeGroups from "./ChangeGroups.svelte";

afterEach(cleanup);

const block = {
  title: "What's new",
  range: null,
  version: "0.10.0",
  date: null,
  groups: [
    { kind: "Added" as const, items: ["a"] },
    { kind: "Fixed" as const, items: ["b"] },
    { kind: "Reworked" as const, items: ["c"] },
  ],
  total: 3,
  more: 0,
  more_url: null,
};

describe("ChangeGroups", () => {
  // T-460: a dot class named "fixed" picked up Tailwind's .fixed (position: fixed) and drifted on scroll.
  it("gives no group dot a class that is a Tailwind utility", () => {
    const { container } = render(ChangeGroups, { props: { b: block } });
    const dots = [...container.querySelectorAll(".dot")];
    expect(dots).toHaveLength(3);
    for (const d of dots) expect(d.classList.contains("fixed")).toBe(false);
    expect(dots[1].classList.contains("k-fixed")).toBe(true);
  });
});
