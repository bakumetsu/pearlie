import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { LogFollow } from "./logFollow.svelte";
import type { LogLine, LogPage } from "../../api/client";

const row = (pos: number): LogLine => ({
  pos,
  ts: "2026-11-13 10:00:00.000",
  level: "info",
  logger: "x",
  source: "system",
  job: null,
  ref: null,
  step: null,
  msg: "m",
  fields: [],
  text: "m",
});

const page = (lines: LogLine[], extra: Partial<LogPage> = {}): LogPage => ({
  date: "2026-11-13",
  level: "info",
  lines,
  next_cursor: null,
  tail: 10,
  partial: false,
  scanned_to: null,
  reset: false,
  next_day: null,
  ...extra,
});

describe("LogFollow", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  function make(poll: (after: number) => Promise<LogPage>, extra = {}) {
    const onLines = vi.fn();
    const onReset = vi.fn();
    const f = new LogFollow({ poll, onLines, onReset, ...extra });
    return { f, onLines, onReset };
  }

  it("polls after the tail and hands over the lines", async () => {
    const poll = vi.fn().mockResolvedValue(page([row(1)], { tail: 20 }));
    const { f, onLines } = make(poll);
    f.start(10);
    expect(f.state).toBe("live");
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenCalledWith(10);
    expect(onLines).toHaveBeenCalledWith([row(1)]);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenLastCalledWith(20);
    f.stop();
  });

  it("pauses when scrolled more than 48 px up and resumes near the bottom", () => {
    const { f } = make(vi.fn().mockResolvedValue(page([])));
    f.start(1);
    f.scrolled(49);
    expect(f.state).toBe("paused");
    f.scrolled(48);
    expect(f.state).toBe("live");
    f.stop();
  });

  it("counts unseen lines only while paused, and Back to live clears them", () => {
    const { f } = make(vi.fn().mockResolvedValue(page([])));
    f.start(1);
    f.added(3);
    expect(f.unseen).toBe(0);
    f.scrolled(200);
    f.added(3);
    f.added(2);
    expect(f.unseen).toBe(5);
    f.resume();
    expect(f.state).toBe("live");
    expect(f.unseen).toBe(0);
    f.stop();
  });

  it("announces the unseen count at most once in 5 seconds", () => {
    vi.setSystemTime(100_000);
    const { f } = make(vi.fn().mockResolvedValue(page([])));
    f.start(1);
    f.scrolled(200);
    f.added(1);
    expect(f.announced).toBe(1);
    f.added(1);
    expect(f.announced).toBe(1);
    vi.setSystemTime(106_000);
    f.added(1);
    expect(f.announced).toBe(3);
    f.stop();
  });

  it("backs off after a failure and says lost after 3", async () => {
    const poll = vi.fn().mockRejectedValue(new Error("x"));
    const { f } = make(poll);
    f.start(1);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenCalledTimes(1);
    expect(f.lost).toBe(false);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(4000);
    expect(poll).toHaveBeenCalledTimes(3);
    expect(f.lost).toBe(true);
    f.stop();
    expect(f.lost).toBe(false);
  });

  it("clears lost after a good poll", async () => {
    const poll = vi
      .fn()
      .mockRejectedValueOnce(new Error("x"))
      .mockRejectedValueOnce(new Error("x"))
      .mockRejectedValueOnce(new Error("x"))
      .mockResolvedValue(page([]));
    const { f } = make(poll);
    f.start(1);
    await vi.advanceTimersByTimeAsync(2000 + 2000 + 4000);
    expect(f.lost).toBe(true);
    f.retry();
    await vi.advanceTimersByTimeAsync(0);
    expect(f.lost).toBe(false);
    f.stop();
  });

  it("polls again at once when a full page came back", async () => {
    const poll = vi
      .fn()
      .mockResolvedValueOnce(page([row(1), row(2)], { tail: 5 }))
      .mockResolvedValue(page([], { tail: 5 }));
    const { f } = make(poll, { limit: 2 });
    f.start(1);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(poll).toHaveBeenCalledTimes(2);
    f.stop();
  });

  it("calls onReset and stops polling when the file shrank", async () => {
    const poll = vi.fn().mockResolvedValue(page([], { reset: true }));
    const { f, onReset } = make(poll);
    f.start(1);
    await vi.advanceTimersByTimeAsync(2000);
    expect(onReset).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(poll).toHaveBeenCalledTimes(1);
    f.setTail(7);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenLastCalledWith(7);
    f.stop();
  });

  it("shows next_day and skips polls while the tab is hidden", async () => {
    let hidden = true;
    const poll = vi.fn().mockResolvedValue(page([], { next_day: "2026-11-14" }));
    const { f } = make(poll, { hidden: () => hidden });
    f.start(1);
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).not.toHaveBeenCalled();
    hidden = false;
    await vi.advanceTimersByTimeAsync(2000);
    expect(poll).toHaveBeenCalledTimes(1);
    expect(f.nextDay).toBe("2026-11-14");
    f.stop();
    expect(f.nextDay).toBeNull();
    expect(f.state).toBe("off");
  });
});
