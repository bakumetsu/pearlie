import { describe, it, expect } from "vitest";
import { asText, badRange, clock, levelWord, segments, shortMsg, time } from "./logUtil";
import type { LogLine } from "../../api/client";

const base: LogLine = {
  pos: 1,
  ts: "2026-11-13 10:20:30.123",
  level: "warning",
  logger: "pearlie.x",
  source: "jobs",
  job: null,
  ref: null,
  step: null,
  msg: "hello",
  fields: [],
  text: "hello",
};

describe("logUtil", () => {
  it("formats time, level word and copy text", () => {
    expect(time(base.ts)).toBe("10:20:30");
    expect(levelWord("warning")).toBe("warning");
    expect(levelWord("error")).toBe("error");
    expect(asText(base)).toBe("2026-11-13 10:20:30.123 WARNING  pearlie.x  hello");
    expect(asText({ ...base, ts: "", text: "  trace" })).toBe("  trace");
  });

  it("compares time ranges as clock strings", () => {
    expect(clock("09:30")).toBe("09:30:00");
    expect(clock("09:30:15")).toBe("09:30:15");
    expect(badRange("10:00", "09:00")).toBe(true);
    expect(badRange("09:00", "09:00:00")).toBe(false);
    expect(badRange("", "09:00")).toBe(false);
  });

  it("splits text on case-insensitive matches", () => {
    expect(segments("Foo bar foo", "foo")).toEqual([
      { text: "Foo", hit: true },
      { text: " bar ", hit: false },
      { text: "foo", hit: true },
    ]);
    expect(segments("abc", "x")).toEqual([{ text: "abc", hit: false }]);
    expect(segments("abc", "b")).toEqual([{ text: "abc", hit: false }]);
  });

  it("drops ref, fields and step= from the short message", () => {
    const l = {
      ...base,
      ref: "T-1",
      step: "fetch",
      fields: [["n", "3"]] as [string, string][],
      msg: "T-1 step=fetch n=3 done",
    };
    expect(shortMsg(l)).toBe("fetch done");
    expect(shortMsg({ ...base, msg: "plain text" })).toBe("plain text");
    expect(shortMsg({ ...base, ref: "x", msg: "x" })).toBe("x");
  });
});
