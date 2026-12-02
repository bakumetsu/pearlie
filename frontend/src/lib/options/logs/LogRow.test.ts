// @vitest-environment jsdom
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, cleanup, fireEvent, screen } from "@testing-library/svelte";
import LogRow from "./LogRow.svelte";
import LogFilters from "./LogFilters.svelte";
import type { LogLine, LogSource } from "../../api/client";

const base: LogLine = {
  pos: 1,
  ts: "2026-11-13 10:20:30.123",
  level: "error",
  logger: "pearlie.jobs",
  source: "jobs",
  job: "j7",
  ref: null,
  step: null,
  msg: "Download failed",
  fields: [["code", "429"]],
  text: "Download failed code=429",
};

function row(extra = {}) {
  const p = { line: base, open: false, query: "", ontoggle: vi.fn(), onjob: vi.fn(), oncopy: vi.fn(), ...extra };
  return { ...render(LogRow, p), p };
}

describe("LogRow", () => {
  afterEach(() => cleanup());

  it("shows time, level word, source and job in the collapsed row", () => {
    const { container } = row();
    expect(screen.getByText("10:20:30")).toBeTruthy();
    expect(container.querySelector(".l.error")?.textContent).toContain("error");
    expect(screen.getByText("jobs")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Show only job j7" })).toBeTruthy();
    expect(container.querySelector(".detail")).toBeNull();
  });

  it("calls ontoggle from the row button and onjob from the job tag", async () => {
    const { p } = row();
    await fireEvent.click(screen.getByRole("button", { name: /error Download failed/ }));
    expect(p.ontoggle).toHaveBeenCalled();
    await fireEvent.click(screen.getByRole("button", { name: "Show only job j7" }));
    expect(p.onjob).toHaveBeenCalledWith("j7");
  });

  it("shows fields and actions when open", async () => {
    const { container, p } = row({ open: true });
    expect(container.querySelector(".detail")?.textContent).toContain("429");
    await fireEvent.click(screen.getByRole("button", { name: "Copy line" }));
    expect(p.oncopy).toHaveBeenCalledWith(base);
    await fireEvent.click(screen.getByRole("button", { name: "Only job j7" }));
    expect(p.onjob).toHaveBeenCalledWith("j7");
  });

  it("marks the search text", () => {
    const { container } = row({ query: "fail" });
    expect(container.querySelector("mark")?.textContent).toBe("fail");
  });

  it("renders a line without a timestamp as a continuation", () => {
    const { container } = row({ line: { ...base, ts: "", text: "  File x.py" } });
    expect(container.querySelector("li.cont")?.textContent).toContain("File x.py");
  });
});

describe("LogFilters", () => {
  afterEach(() => cleanup());

  function panel(extra = {}) {
    const p = {
      sources: [] as LogSource[],
      from: "",
      to: "",
      ontoggle: vi.fn(),
      onfrom: vi.fn(),
      onto: vi.fn(),
      onclear: vi.fn(),
      onclose: vi.fn(),
      ...extra,
    };
    return { ...render(LogFilters, p), p };
  }

  it("toggles a source and shows the pressed state", async () => {
    const { p } = panel({ sources: ["stash"] as LogSource[] });
    expect(screen.getByRole("button", { name: "Stash" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "Jobs" }).getAttribute("aria-pressed")).toBe("false");
    await fireEvent.click(screen.getByRole("button", { name: "Jobs" }));
    expect(p.ontoggle).toHaveBeenCalledWith("jobs");
  });

  it("reports time changes and clears", async () => {
    const { p, container } = panel();
    const [from, to] = container.querySelectorAll("input[type=time]");
    await fireEvent.change(from, { target: { value: "09:00" } });
    await fireEvent.change(to, { target: { value: "10:00" } });
    expect(p.onfrom).toHaveBeenCalledWith("09:00");
    expect(p.onto).toHaveBeenCalledWith("10:00");
    await fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect(p.onclear).toHaveBeenCalled();
  });

  it("warns when From is after To and closes on Escape", async () => {
    const { p, container } = panel({ from: "10:00", to: "09:00" });
    expect(screen.getByRole("alert").textContent).toContain("From must be before To");
    await fireEvent.keyDown(container.querySelector("#log-filters")!, { key: "Escape" });
    expect(p.onclose).toHaveBeenCalled();
  });
});
