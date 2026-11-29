import { createSubscriber } from "svelte/reactivity";
import type { IconName } from "$lib/components/Icon.svelte";

/** Same six tabs, names and paths as Nav.svelte:13-20. */
export const TABS: readonly { name: string; label: string; icon: IconName; path: string }[] = [
  { name: "discover", label: "Discover", icon: "search", path: "/" },
  { name: "home", label: "Home", icon: "home", path: "/home" },
  { name: "library", label: "Library", icon: "library", path: "/library" },
  { name: "queue", label: "Queue", icon: "queue", path: "/queue" },
  { name: "trash", label: "Trash", icon: "trash", path: "/trash" },
  { name: "options", label: "Options", icon: "wrench", path: "/options" },
];

/** Same rule as Nav.svelte:50-55: library_* routes keep the Library tab lit. */
export function isActive(name: string, current: string): boolean {
  if (name === "library") return current === "library" || current.startsWith("library_");
  return current === name;
}

/** Routes that draw their own full-screen view: the bars hide (Reader). */
export function hidesBars(current: string): boolean {
  return current === "read" || current === "read-web";
}

// /options/<id> on a phone is a page below the Options list. The route name stays "options",
// so Options.svelte reports it here and the top bar re-reads isDeep() when it changes.
let optionsDeep = false;
let notifyOptionsDeep: (() => void) | undefined;
const watchOptionsDeep = createSubscriber((update) => {
  notifyOptionsDeep = update;
  return () => {
    notifyOptionsDeep = undefined;
  };
});

let optionsTitle = "";

/** `title` is the section label shown in the top bar next to the back arrow. */
export function setOptionsDeep(deep: boolean, title = ""): void {
  if (deep === optionsDeep && title === optionsTitle) return;
  optionsDeep = deep;
  optionsTitle = deep ? title : "";
  notifyOptionsDeep?.();
}

let seeAllTitle = "";

/** See-all pages report their title (for example "Images"); the phone top bar shows it next to the back arrow. */
export function setSeeAllTitle(title: string): void {
  if (title === seeAllTitle) return;
  seeAllTitle = title;
  notifyOptionsDeep?.();
}

let itemTitle = "";

/** The item page reports its title; the phone top bar shows it next to the back arrow. Empty clears it. */
export function setItemTitle(title: string): void {
  if (title === itemTitle) return;
  itemTitle = title;
  notifyOptionsDeep?.();
}

const isSeeAll = (current: string) => current === "seeall" || current.startsWith("library_");

/** Pages below a tab: the phone top bar shows a back arrow. */
export function isDeep(current: string): boolean {
  if (current === "options") {
    watchOptionsDeep();
    return optionsDeep;
  }
  return current === "item" || current === "seeall" || current === "web-book" || current.startsWith("library_");
}

export function titleFor(current: string): string {
  if (current === "options") {
    watchOptionsDeep();
    if (optionsDeep && optionsTitle) return optionsTitle;
  }
  if (isSeeAll(current)) {
    watchOptionsDeep();
    if (seeAllTitle) return seeAllTitle;
  }
  if (current === "item") {
    watchOptionsDeep();
    if (itemTitle) return itemTitle;
  }
  const tab = TABS.find((t) => isActive(t.name, current));
  if (tab) return tab.label;
  if (current === "item") return "Item";
  if (current === "seeall") return "See all";
  if (current === "web-book") return "Book";
  return "Pearlie";
}

/** Build-time flag read; a function so tests can pass a value. */
export function shellEnabled(value: string | undefined = import.meta.env.VITE_UI_SHELL): boolean {
  return value === "1" || value === "true";
}
