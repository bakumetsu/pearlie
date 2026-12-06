import { describe, it, expect } from "vitest";
import { readPlace, writePlace, atOfKey } from "./urlPlace";

describe("readPlace", () => {
  it("reads page and at", () => {
    expect(readPlace(new URLSearchParams("page=3&at=1234"))).toEqual({ page: 3, at: "1234" });
  });
  it("page alone is valid", () => {
    expect(readPlace(new URLSearchParams("page=3"))).toEqual({ page: 3, at: null });
  });
  it("at without page is ignored", () => {
    expect(readPlace(new URLSearchParams("at=1234"))).toEqual({ page: 1, at: null });
  });
  it("empty or over-long at is ignored", () => {
    expect(readPlace(new URLSearchParams("page=2&at=")).at).toBeNull();
    expect(readPlace(new URLSearchParams("page=2&at=" + "a".repeat(65))).at).toBeNull();
    expect(readPlace(new URLSearchParams("page=2&at=" + "a".repeat(64))).at).toBe("a".repeat(64));
  });
});

describe("writePlace", () => {
  it("sets both and keeps other params", () => {
    const s = writePlace(new URLSearchParams("source=danbooru&q=cat"), 3, "99");
    expect(new URLSearchParams(s).get("page")).toBe("3");
    expect(new URLSearchParams(s).get("at")).toBe("99");
    expect(new URLSearchParams(s).get("q")).toBe("cat");
  });
  it("page 1 writes neither", () => {
    expect(writePlace(new URLSearchParams("q=a&page=4&at=7"), 1, "7")).toBe("q=a");
  });
  it("encodes at", () => {
    expect(writePlace(new URLSearchParams(), 2, "a b")).toBe("page=2&at=a+b");
  });
});

describe("atOfKey", () => {
  it("strips the source prefix", () => {
    expect(atOfKey("danbooru:55", "danbooru")).toBe("55");
    expect(atOfKey("gelbooru:55", "danbooru")).toBeNull();
  });
});
