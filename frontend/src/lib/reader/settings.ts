import type { Mode, Fit, Dir, Turn } from "./pages";
import type { Api } from "../api/client";

export type Settings = { mode: Mode | null; fit: Fit; dir: Dir; zoom: number; turn: Turn };

export const SETTINGS_KEY = "pearlie.reader.settings";
export const OLD_MODE_KEY = "pearlie.reader.mode";

export const DEFAULT_SETTINGS: Settings = { mode: null, fit: "both", dir: "ltr", zoom: 100, turn: "slide" };

function isMode(value: unknown): value is Mode {
  return value === "single" || value === "spread" || value === "scroll";
}

function isFit(value: unknown): value is Fit {
  return value === "width" || value === "height" || value === "both" || value === "actual";
}

function isDir(value: unknown): value is Dir {
  return value === "ltr" || value === "rtl";
}

function isTurn(value: unknown): value is Turn {
  return value === "none" || value === "slide" || value === "swipe";
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function zoomFrom(value: unknown): number {
  if (typeof value === "number" && Number.isFinite(value)) {
    return Math.min(Math.max(Math.round(value), 50), 300);
  }
  return DEFAULT_SETTINGS.zoom;
}

function fromRaw(raw: string | null): Settings | null {
  if (raw === null) return null;
  try {
    const parsed = JSON.parse(raw);
    if (!isPlainObject(parsed)) return null;
    return {
      mode: isMode(parsed.mode) ? parsed.mode : null,
      fit: isFit(parsed.fit) ? parsed.fit : DEFAULT_SETTINGS.fit,
      dir: isDir(parsed.dir) ? parsed.dir : DEFAULT_SETTINGS.dir,
      zoom: zoomFrom(parsed.zoom),
      turn: isTurn(parsed.turn) ? parsed.turn : DEFAULT_SETTINGS.turn,
    };
  } catch {
    return null;
  }
}

function fromOldRaw(oldRaw: string | null): Settings | null {
  if (oldRaw === null) return null;
  try {
    const parsed = JSON.parse(oldRaw);
    if (!isPlainObject(parsed)) return null;
    return {
      mode: parsed.spread === true ? "spread" : "single",
      fit: isFit(parsed.fit) ? parsed.fit : DEFAULT_SETTINGS.fit,
      dir: parsed.rtl === true ? "rtl" : "ltr",
      zoom: DEFAULT_SETTINGS.zoom,
      turn: DEFAULT_SETTINGS.turn,
    };
  } catch {
    return null;
  }
}

function globalStorage(): Pick<Storage, "getItem" | "setItem"> | undefined {
  return (globalThis as { localStorage?: Pick<Storage, "getItem" | "setItem"> }).localStorage;
}

export function parseSettings(raw: string | null, oldRaw: string | null): Settings {
  return fromRaw(raw) ?? fromOldRaw(oldRaw) ?? { ...DEFAULT_SETTINGS };
}

export function loadSettings(storage?: Pick<Storage, "getItem">): Settings {
  const store = storage ?? globalStorage();
  if (!store) return { ...DEFAULT_SETTINGS };
  try {
    return parseSettings(store.getItem(SETTINGS_KEY), store.getItem(OLD_MODE_KEY));
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(s: Settings, storage?: Pick<Storage, "setItem">): void {
  const store = storage ?? globalStorage();
  if (!store) return;
  try {
    store.setItem(SETTINGS_KEY, JSON.stringify(s));
  } catch {
    // Ignore storage failures.
  }
}

type ReaderApi = Pick<Api, "getReaderSettings" | "putReaderSettings">;

function hasLocal(store: Pick<Storage, "getItem">): boolean {
  try {
    return store.getItem(SETTINGS_KEY) !== null || store.getItem(OLD_MODE_KEY) !== null;
  } catch {
    return false;
  }
}

// The server holds the one global set. A browser value moves to the server once, when the server has none.
// If the server cannot be reached, the browser copy is the fallback.
export async function loadReaderSettings(
  api: ReaderApi,
  storage?: Pick<Storage, "getItem" | "setItem">,
): Promise<Settings> {
  const store = storage ?? globalStorage();
  try {
    const res = await api.getReaderSettings();
    if (res.stored) {
      const s = fromRaw(JSON.stringify(res.settings)) ?? { ...DEFAULT_SETTINGS };
      saveSettings(s, store);
      return s;
    }
    if (store && hasLocal(store)) {
      const local = loadSettings(store);
      try {
        await api.putReaderSettings(local);
      } catch {
        // Try again on the next load.
      }
      return local;
    }
    return { ...DEFAULT_SETTINGS };
  } catch {
    return store ? loadSettings(store) : { ...DEFAULT_SETTINGS };
  }
}

export function saveReaderSettings(api: ReaderApi, s: Settings, storage?: Pick<Storage, "setItem">): void {
  saveSettings(s, storage);
  void api.putReaderSettings(s).catch(() => {});
}
