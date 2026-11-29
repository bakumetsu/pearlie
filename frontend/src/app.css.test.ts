import { describe, it, expect } from "vitest";

// vitest serves CSS empty, so read app.css from disk (no @types/node here)
async function readCss(): Promise<string> {
  const fs = await import(/* @vite-ignore */ "node:" + "fs");
  return fs.readFileSync("src/app.css", "utf-8");
}

describe("app.css base", () => {
  it("has a global reset in the base layer and no .ui-root scope", async () => {
    const css = (await readCss()).replace(/\/\*[\s\S]*?\*\//g, "");
    expect(css).not.toContain(".ui-root");
    expect(css).not.toMatch(/@import\s+["']tailwindcss["']/);
    const base = css.slice(css.indexOf("@layer base"));
    expect(base).toMatch(/box-sizing:\s*border-box/);
    expect(base).toMatch(/body\s*\{/);
  });
  it("defines every Ink Top token on :root", async () => {
    const css = await readCss();
    const block = css.slice(css.indexOf("/* Dark: the Ink Top default. */"), css.indexOf(':root[data-theme="light"]'));
    for (const n of ["background", "foreground", "card", "popover", "muted", "muted-foreground", "border", "input", "ring", "primary", "primary-foreground", "accent", "destructive", "ok", "warn", "progress", "scrim"]) {
      expect(block).toMatch(new RegExp(`--${n}:`));
    }
  });
  it("keeps the helper tokens and the 44 px button rule", async () => {
    const css = await readCss();
    for (const n of ["gutter", "measure", "player-bottom-offset", "font", "danger-bg", "ok-bg", "progress"]) expect(css).toMatch(new RegExp(`--${n}:`));
    expect(css).toMatch(/button\s*\{[^}]*min-height:\s*44px/);
    expect(css).toContain(".sr-only");
    expect(css).toContain("@keyframes skeleton-pulse");
  });
});
