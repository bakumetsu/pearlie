import sheet from "./Sheet.svelte?raw";
import { describe, expect, it } from "vitest";

// T-533. jsdom runs no layout, so this test pins the class text of the sheet fix.
// (The 16 px touch-field rule in app.css cannot be read here: vitest empties .css imports.)
describe("bottom sheet above the phone bottom bar", () => {
  it("stops above the 56 px bar below lg, sits on the edge from lg, keeps the safe area and scrolls", () => {
    expect(sheet).toContain("bottom-14");
    expect(sheet).toContain("lg:bottom-0");
    expect(sheet).toContain("safe-area-inset-bottom");
    expect(sheet).toContain("overflow-auto");
    expect(sheet).toContain("dvh");
  });
});
