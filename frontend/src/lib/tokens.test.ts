import { describe, it, expect } from "vitest";

const svelte = import.meta.glob("/src/**/*.svelte", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("old token names", () => {
  it("no .svelte file reads an old token (--bg --surface --line --text --on-accent --accent-bg --rail --r-* --s-* --t-*)", () => {
    const old = /var\(--(bg|surface|rail|line-strong|line|text|accent-bg|on-accent|r-(?:sm|md|lg)|s-\d+|t-\d+)[\s,)]/g;
    const used: string[] = [];
    for (const [file, text] of Object.entries(svelte)) {
      for (const m of text.matchAll(old)) used.push(`${file}: --${m[1]}`);
    }
    expect(Object.keys(svelte).length).toBeGreaterThan(0);
    expect(used).toEqual([]);
  });
});
