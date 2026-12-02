// @vitest-environment jsdom
import { describe, it, expect, afterEach } from "vitest";
import { render, cleanup, fireEvent } from "@testing-library/svelte";
import ChangelogList from "./ChangelogList.svelte";
import type { ChangeEntry } from "../api/client";

afterEach(cleanup);

const entry = (version: string, over: Partial<ChangeEntry> = {}): ChangeEntry => ({
  kind: "main",
  version,
  date: "2026-11-30",
  groups: [
    { type: "fixed", items: [{ area: "Trash", text: "a purge no longer races.", commits: ["abc1234", "def5678"] }] },
    { type: "added", items: [{ area: null, text: "plain line", commits: [] }] },
    { type: "security", items: [] },
  ],
  more: 0,
  more_url: null,
  source: "release",
  ...over,
});

const entries = (n: number) => Array.from({ length: n }, (_, i) => entry(`0.${n - i}.0`));

describe("ChangelogList", () => {
  it("renders groups in the given order with bold area, ISO date and badge", () => {
    const { container } = render(ChangelogList, { props: { entries: [entry("0.11.0")] } });
    const heads = [...container.querySelectorAll("h3")].map((h) => h.textContent);
    expect(heads).toEqual(["Fixed", "Added", "Security"]);
    expect(container.querySelector("b.area")?.textContent).toBe("Trash:");
    expect(container.textContent).toContain("2026-11-30");
    expect(container.querySelector(".pill")?.textContent).toBe("Main");
    expect(container.textContent).not.toMatch(/Highlights|Show all|\d+ changes?/);
  });

  it("shows the Dev badge for a dev entry", () => {
    const { container } = render(ChangelogList, { props: { entries: [entry("0.12.0-dev.3", { kind: "dev" })] } });
    const pill = container.querySelector(".pill")!;
    expect(pill.textContent).toBe("Dev");
    expect(pill.classList.contains("dev")).toBe(true);
  });

  it("links each commit id to GitHub and skips a malformed one", () => {
    const e = entry("0.11.0");
    e.groups[0].items[0].commits.push("not a sha");
    const { container } = render(ChangelogList, { props: { entries: [e] } });
    const links = [...container.querySelectorAll<HTMLAnchorElement>("a.sha")];
    expect(links.map((a) => a.textContent)).toEqual(["abc1234", "def5678"]);
    expect(links[0].href).toBe("https://github.com/bakumetsu/pearlie/commit/abc1234");
    expect(links[0].rel).toContain("noopener");
  });

  it("shows the more link only for https and when lines were cut", () => {
    const ok = render(ChangelogList, { props: { entries: [entry("0.11.0", { more: 3, more_url: "https://github.com/x/y/compare/a...b" })] } });
    expect(ok.getByText("+ 3 more on GitHub")).toBeTruthy();
    cleanup();
    const bad = render(ChangelogList, { props: { entries: [entry("0.11.0", { more: 3, more_url: "javascript:alert(1)" })] } });
    expect(bad.queryByText(/more on GitHub/)).toBeNull();
  });

  it("options mode: newest open, opening a row closes the other (accordion)", async () => {
    const { container } = render(ChangelogList, { props: { entries: entries(3) } });
    const rows = () => [...container.querySelectorAll("details")];
    expect(rows().map((d) => d.open)).toEqual([true, false, false]);
    rows()[2].open = true;
    await fireEvent(rows()[2], new Event("toggle"));
    await Promise.resolve();
    expect(rows().map((d) => d.open)).toEqual([false, false, true]);
  });

  it("compact mode: all open, the fourth and later closed", () => {
    const { container } = render(ChangelogList, { props: { entries: entries(5), mode: "compact" } });
    expect([...container.querySelectorAll("details")].map((d) => d.open)).toEqual([true, true, true, false, false]);
  });
});
