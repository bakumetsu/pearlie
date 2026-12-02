// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, cleanup, fireEvent, screen, waitFor } from "@testing-library/svelte";
import LogsCard from "./LogsCard.svelte";
import src from "./LogsCard.svelte?raw";
import { toasts } from "../stores/toasts.svelte";

const hoisted = vi.hoisted(() => ({
  api: {} as Record<string, ReturnType<typeof vi.fn>>,
}));

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getApi: () => hoisted.api,
}));

vi.mock("../stores/toasts.svelte", () => ({
  toasts: { push: vi.fn() },
}));

const line = (n: number, level = "info", msg = `line ${n}`) => ({
  pos: n * 100,
  ts: `2026-11-13 10:00:${String(n).padStart(2, "0")}.000`,
  level,
  logger: "pearlie.test",
  source: "system",
  job: null,
  ref: null,
  step: null,
  msg,
  fields: [] as [string, string][],
  text: msg,
});

const page = (lines: unknown[], extra = {}) => ({
  date: "2026-11-13",
  level: "info",
  lines,
  next_cursor: null,
  tail: 500,
  partial: false,
  scanned_to: null,
  reset: false,
  next_day: null,
  ...extra,
});

const files = (extra = {}) => ({
  debug: false,
  keep_days: 7,
  dir_name: "logs",
  cap_bytes: 20971520,
  files: [
    { date: "2026-11-13", size_bytes: 2048, lines: 5 },
    { date: "2026-11-12", size_bytes: 100, lines: 1 },
  ],
  ...extra,
});

const texts = (c: HTMLElement) => [...c.querySelectorAll("li .m")].map((e) => e.textContent);

describe("LogsCard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    hoisted.api = {
      getLogs: vi.fn().mockResolvedValue(files()),
      getLogLines: vi.fn().mockResolvedValue(page([line(1), line(2, "error", "boom")])),
      putLogDebug: vi.fn().mockResolvedValue({ debug: true }),
      logDownloadUrl: vi.fn((d: string, l: string) => `/api/logs/${d}/download?level=${l}`),
    };
  });
  afterEach(() => cleanup());

  it("loads the newest day at info level, oldest first", async () => {
    const { container } = render(LogsCard);
    expect(await screen.findByText("boom")).toBeTruthy();
    expect(hoisted.api.getLogLines).toHaveBeenCalledWith("2026-11-13", { level: "info", limit: 200 });
    expect(texts(container)).toEqual(["line 1", "boom"]);
    expect(screen.getByText("Start of 2026-11-13")).toBeTruthy();
    expect(screen.queryByText("Load older")).toBeNull();
  });

  it("reloads from the start when the level changes", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    await fireEvent.click(screen.getByRole("button", { name: "Error" }));
    await waitFor(() =>
      expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", { level: "error", limit: 200 }),
    );
    expect(screen.getByRole("button", { name: "Error" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "Info" }).getAttribute("aria-pressed")).toBe("false");
  });

  it("reloads when another day is picked and disables Follow for it", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    await fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2026-11-12" } });
    await waitFor(() =>
      expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-12", { level: "info", limit: 200 }),
    );
    expect((screen.getByRole("button", { name: "Follow" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("prepends older lines with the cursor", async () => {
    hoisted.api.getLogLines
      .mockResolvedValueOnce(page([line(5)], { next_cursor: "123" }))
      .mockResolvedValueOnce(page([line(4)]));
    const { container } = render(LogsCard);
    await screen.findByText("line 5");
    await fireEvent.click(screen.getByRole("button", { name: "Load older" }));
    expect(await screen.findByText("line 4")).toBeTruthy();
    expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", {
      level: "info",
      cursor: "123",
      limit: 200,
    });
    expect(texts(container)).toEqual(["line 4", "line 5"]);
    expect(screen.queryByText("Load older")).toBeNull();
  });

  it("copies the shown lines and says Copied", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(LogsCard);
    await screen.findByText("boom");
    await fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(writeText).toHaveBeenCalled());
    const text = writeText.mock.calls[0][0] as string;
    expect(text.split("\n")).toHaveLength(2);
    expect(text).toContain("ERROR  pearlie.test  boom");
    expect(toasts.push).toHaveBeenCalledWith({ kind: "info", message: "Copied" });
  });

  it("links Download to the day and level", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    expect(screen.getByRole("link", { name: "Download" }).getAttribute("href")).toBe(
      "/api/logs/2026-11-13/download?level=info",
    );
    await fireEvent.click(screen.getByRole("button", { name: "Debug" }));
    expect(screen.getByRole("link", { name: "Download" }).getAttribute("href")).toBe(
      "/api/logs/2026-11-13/download?level=debug",
    );
  });

  it("refresh reads the file list and lines again", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    await fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(hoisted.api.getLogs).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(hoisted.api.getLogLines).toHaveBeenCalledTimes(2));
  });

  it("shows the empty state for a day with no lines at this level", async () => {
    hoisted.api.getLogLines.mockResolvedValue(page([]));
    render(LogsCard);
    expect(await screen.findByText("No lines at this level for this day.")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Copy" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows No logs yet when there are no files", async () => {
    hoisted.api.getLogs.mockResolvedValue(files({ files: [] }));
    render(LogsCard);
    expect(await screen.findByText("No logs yet.")).toBeTruthy();
    expect(hoisted.api.getLogLines).not.toHaveBeenCalled();
  });

  it("shows an error with Retry that loads again", async () => {
    hoisted.api.getLogLines.mockRejectedValueOnce(new Error("x"));
    render(LogsCard);
    expect(await screen.findByText("Could not load the log")).toBeTruthy();
    await fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("boom")).toBeTruthy();
  });

  it("keeps the loaded lines when Load older fails", async () => {
    hoisted.api.getLogLines
      .mockResolvedValueOnce(page([line(5)], { next_cursor: "9" }))
      .mockRejectedValueOnce(new Error("x"));
    render(LogsCard);
    await screen.findByText("line 5");
    await fireEvent.click(screen.getByRole("button", { name: "Load older" }));
    expect(await screen.findByText("Could not load older lines.")).toBeTruthy();
    expect(screen.getByText("line 5")).toBeTruthy();
  });

  it("turns Debug on with the chip and reverts with a toast on failure", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    const sw = screen.getByRole("switch", { name: "Debug" });
    expect(sw.getAttribute("aria-checked")).toBe("false");
    await fireEvent.click(sw);
    await waitFor(() => expect(hoisted.api.putLogDebug).toHaveBeenCalledWith(true));
    expect(await screen.findByText("Debug is on")).toBeTruthy();

    hoisted.api.putLogDebug.mockRejectedValueOnce(new Error("nope"));
    await fireEvent.click(screen.getByRole("switch", { name: "Debug" }));
    await waitFor(() =>
      expect(toasts.push).toHaveBeenCalledWith(expect.objectContaining({ kind: "error" })),
    );
    await waitFor(() =>
      expect(screen.getByRole("switch", { name: "Debug" }).getAttribute("aria-checked")).toBe("true"),
    );
  });

  it("shows a line without a timestamp as a continuation and expands a row", async () => {
    hoisted.api.getLogLines.mockResolvedValue(
      page([{ ...line(0), pos: 1, ts: "", text: "  File trace.py, line 3" }, line(1)]),
    );
    const { container } = render(LogsCard);
    await screen.findByText("line 1");
    expect(container.querySelector("li.cont")).toBeTruthy();
    const btn = container.querySelector("button.toggle") as HTMLButtonElement;
    expect(btn.getAttribute("aria-expanded")).toBe("false");
    await fireEvent.click(btn);
    expect(btn.getAttribute("aria-expanded")).toBe("true");
    expect(container.querySelector(".detail")).toBeTruthy();
  });

  it("searches only from two characters, after a delay, and sends q", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    const input = screen.getByLabelText("Search this day");
    await fireEvent.input(input, { target: { value: "b" } });
    await new Promise((r) => setTimeout(r, 400));
    expect(hoisted.api.getLogLines).toHaveBeenCalledTimes(1);
    await fireEvent.input(input, { target: { value: "bo" } });
    await waitFor(() =>
      expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", {
        level: "info",
        limit: 200,
        q: "bo",
      }),
    );
  });

  it("filters by source and shows a chip that removes the filter", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await fireEvent.click(await screen.findByRole("button", { name: /Jobs/ }));
    await waitFor(() =>
      expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", {
        level: "info",
        limit: 200,
        source: "jobs",
      }),
    );
    await fireEvent.click(await screen.findByRole("button", { name: "Remove filter Source: Jobs" }));
    await waitFor(() =>
      expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", { level: "info", limit: 200 }),
    );
  });

  it("shows a no-match state with Clear filters when filtered", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    hoisted.api.getLogLines.mockResolvedValue(page([]));
    await fireEvent.click(screen.getByRole("button", { name: "Filters" }));
    await fireEvent.click(await screen.findByRole("button", { name: /Jobs/ }));
    expect(await screen.findByText("No lines match these filters on 2026-11-13.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeTruthy();
  });

  it("follows today: polls with after and appends new lines", async () => {
    render(LogsCard);
    await screen.findByText("boom");
    hoisted.api.getLogLines.mockResolvedValueOnce(page([line(3, "info", "fresh")], { tail: 600 }));
    await fireEvent.click(screen.getByRole("button", { name: "Follow" }));
    expect(await screen.findByText("fresh", {}, { timeout: 4000 })).toBeTruthy();
    expect(hoisted.api.getLogLines).toHaveBeenLastCalledWith("2026-11-13", {
      level: "info",
      limit: 200,
      after: 500,
    });
  });

  it("gives every toolbar control a label and a 44 px minimum size", async () => {
    const { container } = render(LogsCard);
    await screen.findByText("boom");
    const controls = container.querySelectorAll(".toolbar button, .toolbar a, .toolbar select");
    expect(controls.length).toBe(10);
    for (const c of controls) {
      expect(c.getAttribute("aria-label")).toBeTruthy();
    }
    // jsdom does not lay out scoped styles: assert the rules in the source
    for (const sel of [".day", ".seg", ".iconbtn", ".textbtn"]) {
      const block = src.slice(src.indexOf(`	${sel} {`));
      const body = block.slice(0, block.indexOf("}"));
      expect(body, sel).toMatch(/min-height: 44px/);
    }
  });
});
