// @vitest-environment jsdom
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, cleanup, fireEvent, screen, waitFor } from "@testing-library/svelte";
import UpdateCard from "./UpdateCard.svelte";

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

interface UpdateStatus {
  installed: { version: string; channel: string; commit: string };
  latest: { version: string; commit: string; url: string } | null;
  available: boolean;
  checked_at: string;
  check_enabled: boolean;
  channel: string;
  state: string;
  step: string | null;
  error: string | null;
  retry_after: number | null;
  can_apply: boolean;
  rollback: { version: string; schema: string; backup_at: string | null } | null;
  jobs_running: number;
  started_at: string;
  can_restart: boolean;
}

function makeStatus(overrides: Partial<UpdateStatus> = {}): UpdateStatus {
  return {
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
    rollback: { version: "1.2.2", schema: "same", backup_at: null },
    jobs_running: 0,
    started_at: "2026-06-01T11:00:00Z",
    can_restart: true,
    ...overrides,
  };
}

describe("UpdateCard", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    vi.clearAllMocks();
    hoisted.api = {
      getUpdateStatus: vi.fn(),
      putUpdateSettings: vi.fn(),
    };
  });

  it("renders Installed version, channel pill, and Latest version", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());

    render(UpdateCard);

    expect(await screen.findByText("1.2.3")).toBeTruthy();
    expect(screen.getByText("main")).toBeTruthy();
    expect(await screen.findByText("1.2.4")).toBeTruthy();
  });

  it("shows the installed version with the short commit as a tooltip", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({ installed: { version: "0.4.0-dev", channel: "dev", commit: "abc1234def5678" } }),
    );
    render(UpdateCard);
    const el = await screen.findByText("0.4.0-dev");
    expect(el.getAttribute("title")).toBe("abc1234");
  });

  it("has no tooltip when the commit is absent", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({ installed: { version: "0.4.0-dev", channel: "dev", commit: "" } }),
    );
    render(UpdateCard);
    const el = await screen.findByText("0.4.0-dev");
    expect(el.hasAttribute("title")).toBe(false);
  });

  it("Update opens the confirm sheet; Cancel closes it without applying", async () => {
    hoisted.api.applyUpdate = vi.fn().mockResolvedValue({ state: "running" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: /^Update/ }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toBeTruthy();
    await fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(hoisted.api.applyUpdate).not.toHaveBeenCalled();
  });

  it("Roll back and Restart are disabled when the server cannot restart", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ can_restart: false }));
    render(UpdateCard);
    const rb = (await screen.findByRole("button", { name: /^Roll back/ })) as HTMLButtonElement;
    expect(rb.disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Restart server" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("Roll back is disabled with a reason line when no earlier version is kept", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ rollback: null }));
    render(UpdateCard);
    const rb = (await screen.findByRole("button", { name: "Roll back" })) as HTMLButtonElement;
    expect(rb.disabled).toBe(true);
    expect(screen.getByText("Roll back is off: no earlier version is kept.")).toBeTruthy();
  });

  it("Restart sheet confirms, then calls restartServer without force", async () => {
    hoisted.api.restartServer = vi.fn().mockResolvedValue({ state: "restarting" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Restart server" }));
    expect(await screen.findByRole("alertdialog", { name: "Restart server" })).toBeTruthy();
    await fireEvent.click(screen.getByRole("button", { name: "Restart" }));
    expect(hoisted.api.restartServer).toHaveBeenCalledWith({ force: false });
  });

  it("Restart sheet with running jobs shows the count and only Restart anyway (force)", async () => {
    hoisted.api.restartServer = vi.fn().mockResolvedValue({ state: "restarting" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ jobs_running: 2 }));
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Restart server" }));
    expect(screen.getByText(/2 jobs are running/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Restart" })).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Restart anyway" }));
    expect(hoisted.api.restartServer).toHaveBeenCalledWith({ force: true });
  });

  it("Roll back sheet, schema same: no restore checkbox", async () => {
    hoisted.api.rollbackUpdate = vi.fn().mockResolvedValue({ state: "running" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Roll back to 1.2.2" }));
    expect(await screen.findByRole("alertdialog", { name: "Roll back to 1.2.2" })).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    await fireEvent.click(screen.getByRole("button", { name: "Roll back" }));
    expect(hoisted.api.rollbackUpdate).toHaveBeenCalledWith({ restore_db: false, force: false });
  });

  it("Roll back sheet, schema changed: checkbox switches the button to Roll back and restore", async () => {
    hoisted.api.rollbackUpdate = vi.fn().mockResolvedValue({ state: "running" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({ rollback: { version: "1.2.2", schema: "changed", backup_at: "2026-06-01T11:02:00Z" } }),
    );
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Roll back to 1.2.2" }));
    const box = screen.getByRole("checkbox") as HTMLInputElement;
    expect(box.checked).toBe(false);
    await fireEvent.click(box);
    await fireEvent.click(screen.getByRole("button", { name: "Roll back and restore" }));
    expect(hoisted.api.rollbackUpdate).toHaveBeenCalledWith({ restore_db: true, force: false });
  });

  it("Roll back sheet, schema changed but no backup: no checkbox", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({ rollback: { version: "1.2.2", schema: "unknown", backup_at: null } }),
    );
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: "Roll back to 1.2.2" }));
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByText(/database layout may have changed/)).toBeTruthy();
  });

  it("does not show the reverse-proxy hint", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    render(UpdateCard);
    await screen.findByText("1.2.3");
    expect(screen.queryByText(/PEARLIE_ALLOWED_HOSTS/)).toBeNull();
  });

  it("Confirm calls applyUpdate and shows the progress strip", async () => {
    hoisted.api.applyUpdate = vi.fn().mockResolvedValue({ state: "running" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: /^Update/ }));
    await fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(hoisted.api.applyUpdate).toHaveBeenCalledTimes(1);
    const strip = await screen.findByRole("status");
    expect(strip).toBeTruthy();
  });

  it("status load fails: Retry button and Restarting strip show, Retry recovers", async () => {
    hoisted.api.health = vi.fn().mockRejectedValue(new Error("down"));
    hoisted.api.getUpdateStatus
      .mockRejectedValueOnce(new Error("Failed to fetch"))
      .mockResolvedValue(makeStatus());
    render(UpdateCard);
    const retry = await screen.findByRole("button", { name: "Retry" });
    expect((await screen.findByRole("status")).textContent).toContain("Restarting");
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    await fireEvent.click(retry);
    await screen.findByText("1.2.3");
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });

  it("failed_rollback status shows a persistent alert", async () => {
    hoisted.api.applyUpdate = vi.fn().mockResolvedValue({ state: "running" });
    hoisted.api.health = vi.fn().mockResolvedValue({ status: "ok" });
    hoisted.api.getUpdateStatus = vi.fn().mockResolvedValue(
      makeStatus({ state: "failed_rollback", error: "bad" }),
    );
    render(UpdateCard);
    await fireEvent.click(await screen.findByRole("button", { name: /^Update/ }));
    await fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await vi.waitFor(
      () => expect(screen.queryByRole("alert")).toBeTruthy(),
      { timeout: 5000 },
    );
  }, 10000);

  it("shows 'Switch to X' when channel differs from installed", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ channel: "dev" }));
    render(UpdateCard);
    expect(await screen.findByRole("button", { name: "Switch to 1.2.4" })).toBeTruthy();
  });

  it("shows 'Up to date' when no update is available", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({
        latest: { version: "1.2.3", commit: "abc1234", url: "https://example.com/v1.2.3" },
        available: false,
        state: "up_to_date",
      }),
    );

    render(UpdateCard);

    expect(await screen.findByText("Up to date")).toBeTruthy();
  });

  it("shows 'Check later' on rate_limited with no latest", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(
      makeStatus({
        latest: null,
        error: "rate_limited",
        available: false,
        state: "rate_limited",
      }),
    );

    render(UpdateCard);

    expect(await screen.findByText("Check later")).toBeTruthy();
  });

  it("disables Update button with title when can_apply is false", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ can_apply: false }));

    render(UpdateCard);

    const btn = await screen.findByRole("button", { name: /^Update/ });
    expect((btn as HTMLButtonElement).disabled).toBe(true);
    expect(btn.getAttribute("title")).toBe("Updating is not available here");
  });

  it("opens the confirm sheet when Update is clicked and can_apply is true", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());

    render(UpdateCard);

    const btn = await screen.findByRole("button", { name: /^Update/ });
    expect((btn as HTMLButtonElement).disabled).toBe(false);

    await fireEvent.click(btn);
    expect(screen.getByRole("alertdialog", { name: "Confirm update" })).toBeTruthy();
  });

  it('calls putUpdateSettings with {channel:"dev"} when "Dev" is clicked', async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());
    hoisted.api.putUpdateSettings.mockResolvedValue(undefined);

    render(UpdateCard);

    const devBtn = await screen.findByRole("button", { name: "Dev" });
    await fireEvent.click(devBtn);
    expect(hoisted.api.putUpdateSettings).toHaveBeenCalledWith({ channel: "dev" });
  });

  it("calls getUpdateStatus with {refresh:true,manual:true} on the check button", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus());

    render(UpdateCard);

    const checkBtn = await screen.findByRole("button", { name: "Check for updates" });
    await fireEvent.click(checkBtn);
    expect(hoisted.api.getUpdateStatus).toHaveBeenCalledWith({ refresh: true, manual: true });
  });

  it("Update button shows only the icon", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ can_apply: true }));

    render(UpdateCard);

    const btn = await screen.findByRole("button", { name: /^Update/ });
    const el = btn as HTMLButtonElement;
    expect(el.getAttribute("aria-label")?.startsWith("Update")).toBe(true);
    expect(el.textContent?.trim()).toBe("");
  });
});

describe("UpdateCard what's new", () => {
  afterEach(() => cleanup());
  const entry = (version: string, groups: object[]) => ({
    kind: "main",
    version,
    date: null,
    groups,
    more: 0,
    more_url: null,
    source: "release",
  });
  const whatsNew = [
    entry("1.2.4", [
      { type: "fixed", items: [{ area: null, text: "a fix", commits: [] }] },
      { type: "added", items: [{ area: null, text: "a feature", commits: [] }] },
    ]),
  ];
  const changelog = (o: object = {}) => ({
    default_filter: "main",
    unavailable: false,
    stale: false,
    whats_new: whatsNew,
    entries: [],
    has_more: false,
    ...o,
  });
  beforeEach(() => {
    vi.clearAllMocks();
    hoisted.api = {
      getUpdateStatus: vi.fn().mockResolvedValue(makeStatus()),
      putUpdateSettings: vi.fn(),
      getUpdateChangelog: vi.fn().mockResolvedValue(changelog()),
    };
  });

  it("shows a separate card with the version change and groups when behind", async () => {
    render(UpdateCard);
    expect(await screen.findAllByText("What's new since your version")).toHaveLength(1);
    expect(screen.getByText("1.2.3 → 1.2.4")).toBeTruthy();
    expect(screen.getByText("a fix")).toBeTruthy();
    expect(screen.getByText("a feature")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "See what's new" })).toBeNull();
  });

  it("shows no box and never loads the changelog when up to date", async () => {
    hoisted.api.getUpdateStatus.mockResolvedValue(makeStatus({ available: false }));
    render(UpdateCard);
    await screen.findByText("Up to date");
    expect(screen.queryByText("You have the latest version.")).toBeNull();
    expect(screen.queryByText("What's new since your version")).toBeNull();
    expect(screen.queryByRole("link", { name: "See changelog" })).toBeNull();
    expect(hoisted.api.getUpdateChangelog).not.toHaveBeenCalled();
  });

  it("shows no box when the changelog has no whats_new", async () => {
    hoisted.api.getUpdateChangelog.mockResolvedValue(changelog({ whats_new: null }));
    render(UpdateCard);
    await vi.waitFor(() => expect(hoisted.api.getUpdateChangelog).toHaveBeenCalled());
    expect(screen.queryByText("What's new since your version")).toBeNull();
  });
});
