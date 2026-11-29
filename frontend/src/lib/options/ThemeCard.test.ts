import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/svelte";
import ThemeCard from "./ThemeCard.svelte";
import { SHELL_SECTIONS } from "./sections";
import { isDeep, setOptionsDeep, titleFor } from "../shell/nav";

describe("ThemeCard", () => {
  it("lists Dark only, selected, with the browser-only copy", () => {
    render(ThemeCard);
    const radios = screen.getAllByRole("radio");
    expect(radios.map((r) => r.textContent?.includes("Dark"))).toEqual([true]);
    expect(radios[0].getAttribute("aria-checked")).toBe("true");
    expect(screen.queryByText("Light")).toBeNull();
    expect(screen.getByText("Saved in this browser only.")).toBeTruthy();
  });
});

describe("flag-on sections", () => {
  it("General holds the theme card, Video player is hidden", () => {
    const general = SHELL_SECTIONS.find((s) => s.id === "general")!;
    expect(general.later).toBe(false);
    expect(general.cards.map((c) => c.title)).toEqual(["Theme"]);
    const viewing = SHELL_SECTIONS.find((s) => s.id === "viewing")!;
    expect(viewing.cards.map((c) => c.title)).not.toContain("Video player");
  });
});

describe("options deep page", () => {
  it("isDeep follows setOptionsDeep for the options route only", () => {
    expect(isDeep("options")).toBe(false);
    setOptionsDeep(true);
    expect(isDeep("options")).toBe(true);
    expect(isDeep("queue")).toBe(false);
    expect(titleFor("options")).toBe("Options");
    setOptionsDeep(true, "Update");
    expect(titleFor("options")).toBe("Update");
    setOptionsDeep(false);
    expect(titleFor("options")).toBe("Options");
    expect(isDeep("options")).toBe(false);
  });
});
