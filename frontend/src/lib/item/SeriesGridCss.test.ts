import { describe, it, expect } from "vitest";

// vitest serves CSS empty, so read the source from disk (no @types/node here)
async function readSrc(): Promise<string> {
  const fs = await import(/* @vite-ignore */ "node:" + "fs");
  return fs.readFileSync("src/lib/item/SeriesGrid.svelte", "utf-8");
}

describe("SeriesGrid selected ring", () => {
  it("keeps the selected ring after the hover and cont rules in both themes", async () => {
    const css = await readSrc();
    const at = (sel: string) => css.indexOf(sel);
    expect(at(".tile.on .th {")).toBeGreaterThan(at(".tile:hover .th {"));
    expect(at(".tile.on .th {")).toBeGreaterThan(at(".tile.cont .th {"));
    expect(at(":global(.d52) .tile.on .th {")).toBeGreaterThan(at(":global(.d52) .tile:hover .th {"));
    expect(at(":global(.d52) .tile.on .th {")).toBeGreaterThan(at(":global(.d52) .tile.cont .th {"));
  });
});
