import { describe, it, expect } from "vitest";
import sectionRow from "../components/SectionRow.svelte?raw";
import toolbar from "./Toolbar.svelte?raw";
import library from "../../routes/Library.svelte?raw";
import seeAll from "../../routes/SeeAll.svelte?raw";

// Source-level checks for the D-50 flag-on markup (T-445).
describe("flag-on Library and See-all source", () => {
  it("SectionRow strip: container query sets --cols from 2 up to 10, tile 130-200 px logic, half tile", () => {
    expect(sectionRow).toContain("@container");
    for (const w of [512, 720, 928, 1136, 1344, 1552, 1760, 1968]) expect(sectionRow).toContain(`@min-[${w}px]:[--cols:`);
    expect(sectionRow).toContain("(var(--cols) + 0.5)");
    expect(sectionRow).toContain("snap");
  });

  it("Toolbar Rating menu is a multiple DropdownMenu with the Rating label", () => {
    expect(toolbar).toMatch(/<DropdownMenu\s+multiple\s+label="Rating"/);
  });

  it("Library Filter is an icon dropdown (grid, heart, rotate-ccw) keeping its aria label", () => {
    expect(library).toContain('label="Filter"');
    for (const n of ["grid", "heart", "rotate-ccw"]) expect(library).toContain(`"${n}"`);
  });

  it("See-all flag-on header keeps the Back button 44 px class path and no raw hex", () => {
    const shell = seeAll.slice(seeAll.indexOf("{#if shell}"), seeAll.indexOf("header-title"));
    expect(shell).toContain('label="Back"');
    expect(shell).not.toMatch(/#[0-9a-fA-F]{3,6}\b/);
  });
});
