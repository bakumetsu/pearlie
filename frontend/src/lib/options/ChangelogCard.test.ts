// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, cleanup, fireEvent, screen } from "@testing-library/svelte";
import ChangelogCard from "./ChangelogCard.svelte";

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

const status = (o: object = {}) => ({
  installed: { version: "1.2.3", channel: "main", commit: "abc1234" },
  latest: { version: "1.2.4", commit: "def5678", url: "https://example.com/v1.2.4" },
  available: true,
  checked_at: "2026-06-01T12:00:00Z",
  check_enabled: true,
  channel: "main",
  state: "update_available",
  step: null,
  error: null,
  retry_after: null,
  can_apply: true,
  ...o,
});

const block = (title: string, extra: object = {}) => ({
  kind: "main",
  version: title.startsWith("v") ? title.slice(1) : title,
  date: "2026-11-13",
  groups: [{ type: "added", items: [{ area: null, text: `${title} item`, commits: [] }] }],
  more: 0,
  more_url: null,
  source: "release",
  ...extra,
});

const page = (o: object = {}) => ({
  default_filter: "main",
  unavailable: false,
  stale: false,
  whats_new: null,
  entries: [block("v1.2.4"), block("v1.2.3")],
  has_more: false,
  ...o,
});

describe("ChangelogCard", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    vi.clearAllMocks();
    hoisted.api = {
      getUpdateStatus: vi.fn().mockResolvedValue(status({ available: false })),
      putUpdateSettings: vi.fn(),
      getUpdateChangelog: vi.fn().mockResolvedValue(page()),
    };
  });

  it("shows date and channel badge; newest open, others closed", async () => {
    const { container } = render(ChangelogCard);
    await screen.findByText("v1.2.4 item");
    expect(screen.getAllByText("Main").length).toBeGreaterThan(2);
        const details = [...container.querySelectorAll("details")];
    expect(details.map((d) => d.open)).toEqual([true, false]);
  });

  it("does not show a What's new box, and opens the newest release", async () => {
    hoisted.api.getUpdateChangelog.mockResolvedValue(
      page({ whats_new: [block("v1.2.4")] }),
    );
    const { container } = render(ChangelogCard);
    await screen.findByText("v1.2.4 item");
    expect(screen.queryByText("What's new since your version")).toBeNull();
    expect([...container.querySelectorAll("details")].map((d) => d.open)).toEqual([true, false]);
  });

  const devEntry = () => block("0.12.0-dev.3", { kind: "dev", version: "0.12.0-dev.3", source: "commits" });

  it("filter starts on default_filter and Main/Dev/Both change the list with no request", async () => {
    hoisted.api.getUpdateChangelog.mockResolvedValue(page({ default_filter: "dev", entries: [devEntry(), block("v1.2.4")] }));
    render(ChangelogCard);
    await screen.findByText("0.12.0-dev.3 item");
    expect(screen.getByRole("button", { name: "Changelog Dev" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByText("v1.2.4 item")).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Changelog Main" }));
    expect(screen.getByText("v1.2.4 item")).toBeTruthy();
    expect(screen.queryByText("0.12.0-dev.3 item")).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Changelog Both" }));
    expect(screen.getByText("v1.2.4 item")).toBeTruthy();
    expect(screen.getByText("0.12.0-dev.3 item")).toBeTruthy();
    expect(hoisted.api.getUpdateChangelog).toHaveBeenCalledTimes(1);
    expect(hoisted.api.putUpdateSettings).not.toHaveBeenCalled();
  });

  it("says so when the filter leaves nothing", async () => {
    render(ChangelogCard);
    await screen.findByText("v1.2.4 item");
    await fireEvent.click(screen.getByRole("button", { name: "Changelog Dev" }));
    expect(screen.getByText("No Dev changes yet.")).toBeTruthy();
  });

  it("shows ISO dates, no counts and no Show all", async () => {
    render(ChangelogCard);
    await screen.findByText("v1.2.4 item");
    expect(screen.getAllByText("2026-11-13").length).toBe(2);
    expect(screen.queryByText(/\d+ changes?/)).toBeNull();
    expect(screen.queryByText(/Show all/i)).toBeNull();
  });

  it("Load more appends, dedupes a repeated tag and hides at the end", async () => {
    hoisted.api.getUpdateChangelog
      .mockResolvedValueOnce(page({ has_more: true }))
      .mockResolvedValueOnce(page({ entries: [block("v1.2.3"), block("v1.2.2")], has_more: false }));
    render(ChangelogCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
    await screen.findByText("v1.2.2 item");
    expect(screen.getAllByText("v1.2.3 item").length).toBe(1);
    expect(hoisted.api.getUpdateChangelog).toHaveBeenLastCalledWith({ offset: 2, limit: 10 });
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("keeps shown cards and offers Retry when Load more fails", async () => {
    hoisted.api.getUpdateChangelog
      .mockResolvedValueOnce(page({ has_more: true }))
      .mockRejectedValueOnce(new Error("boom"));
    render(ChangelogCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
    expect(await screen.findByRole("button", { name: "Retry" })).toBeTruthy();
    expect(screen.getByText("v1.2.4 item")).toBeTruthy();
  });

  it("shows the check-off note and no Load more", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(status({ check_enabled: false }));
    render(ChangelogCard);
    expect(await screen.findByText("Update check is off. Showing saved data.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("shows Changelog unavailable with Retry", async () => {
    hoisted.api.getUpdateChangelog.mockResolvedValue(page({ unavailable: true, entries: [] }));
    render(ChangelogCard);
    expect(await screen.findByText(/Changelog unavailable/)).toBeTruthy();
    await fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(hoisted.api.getUpdateChangelog).toHaveBeenCalledTimes(2);
  });

  it("does not fetch while its section is not open (Options search)", async () => {
    render(ChangelogCard, { active: false });
    await Promise.resolve();
    expect(hoisted.api.getUpdateChangelog).not.toHaveBeenCalled();
    expect(hoisted.api.getUpdateStatus).not.toHaveBeenCalled();
  });
});
