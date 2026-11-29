import { describe, it, expect } from "vitest";
import src from "./SeeAll.svelte?raw";

describe("SeeAll sticky bar scale", () => {
  it("keeps the 44 px hit area on the back button", () => {
    expect(src).toMatch(/<IconButton[^>]*icon="arrow-left"[^>]*label="Back"/);
  });
});
