import library from "../routes/Library.svelte?raw";
import queue from "../routes/Queue.svelte?raw";
import rules from "../routes/Rules.svelte?raw";
import search from "../routes/Search.svelte?raw";
import seeAll from "../routes/SeeAll.svelte?raw";
import trash from "../routes/Trash.svelte?raw";
import bookPage from "./book/BookPage.svelte?raw";
import { describe, expect, it } from "vitest";

// jsdom does not run layout, so the page-width contract (D-41) is checked on the source text of each page.
// (vitest serves tokens.css empty, so the token values are not asserted here.)
const pages = { library, queue, rules, search, seeAll, trash, bookPage };
// Pages that pad themselves with the shared gutter token.
const gutterPages = { library, search, seeAll, bookPage };
// Queue and Trash use their own 960 px column with fixed padding. Rules is padded by the shell.

describe("page width tokens", () => {
  it.each(Object.entries(pages))("%s has no 720 px width cap", (_name, src) => {
    expect(src).not.toContain("--content-max");
    expect(src).not.toMatch(/max-width:\s*720px/);
    expect(src).not.toMatch(/max-w-\[720px\]/);
  });

  it.each(Object.entries(gutterPages))("%s uses the gutter", (_name, src) => {
    expect(src).toContain("var(--gutter)");
  });

  it.each(Object.entries({ queue, trash }))("%s is a centred 960 px column with side padding", (_name, src) => {
    expect(src).toContain("max-w-[960px]");
    expect(src).toContain("px-4");
  });
});
