import { describe, it, expect, vi } from "vitest";
import type { Settings } from "./settings";
import {
  SETTINGS_KEY,

  DEFAULT_SETTINGS,
  parseSettings,
  loadSettings,
  saveSettings,
  loadReaderSettings,
  saveReaderSettings,
} from "./settings";

describe("parseSettings", () => {
  it("returns defaults for null/null", () => {
    expect(parseSettings(null, null)).toEqual(DEFAULT_SETTINGS);
  });

  it("parses a valid JSON object", () => {
    const raw = JSON.stringify({ mode: "spread", fit: "width", dir: "rtl", zoom: 150, turn: "slide" });
    expect(parseSettings(raw, null)).toEqual({ mode: "spread", fit: "width", dir: "rtl", zoom: 150, turn: "slide" });
  });

  it("falls back per-field when fields are invalid", () => {
    const raw = JSON.stringify({ mode: "bogus", fit: "bogus", dir: "bogus", zoom: "nope" });
    expect(parseSettings(raw, null)).toEqual({ mode: null, fit: "both", dir: "ltr", zoom: 100, turn: "slide" });
  });

  it("clamps zoom 10 to 50", () => {
    const raw = JSON.stringify({ zoom: 10 });
    expect(parseSettings(raw, null).zoom).toBe(50);
  });

  it("clamps zoom 999 to 300", () => {
    const raw = JSON.stringify({ zoom: 999 });
    expect(parseSettings(raw, null).zoom).toBe(300);
  });

  it("rounds zoom 120.4 to 120", () => {
    const raw = JSON.stringify({ zoom: 120.4 });
    expect(parseSettings(raw, null).zoom).toBe(120);
  });

  it("returns defaults for invalid JSON", () => {
    expect(parseSettings("not json{", null)).toEqual(DEFAULT_SETTINGS);
  });

  it("migrates from old key: spread+rtl+height", () => {
    const oldRaw = JSON.stringify({ spread: true, rtl: true, fit: "height" });
    expect(parseSettings(null, oldRaw)).toEqual({ mode: "spread", fit: "height", dir: "rtl", zoom: 100, turn: "slide" });
  });

  it("migrates from old key: non-spread width", () => {
    const oldRaw = JSON.stringify({ spread: false, rtl: false, fit: "width" });
    expect(parseSettings(null, oldRaw)).toEqual({ mode: "single", fit: "width", dir: "ltr", zoom: 100, turn: "slide" });
  });

  it("new key wins over old key", () => {
    const raw = JSON.stringify({ mode: "scroll", fit: "actual", dir: "ltr", zoom: 200 });
    const oldRaw = JSON.stringify({ spread: true, rtl: true, fit: "height" });
    expect(parseSettings(raw, oldRaw)).toEqual({ mode: "scroll", fit: "actual", dir: "ltr", zoom: 200, turn: "slide" });
  });
});

describe("loadSettings", () => {
  it("returns defaults when storage getItem throws", () => {
    const fakeStorage: Pick<Storage, "getItem"> = {
      getItem: () => {
        throw new Error("storage unavailable");
      },
    };
    expect(loadSettings(fakeStorage)).toEqual(DEFAULT_SETTINGS);
  });
});

describe("saveSettings", () => {
  it("writes JSON under SETTINGS_KEY", () => {
    const items: Record<string, string> = {};
    const fakeStorage: Pick<Storage, "setItem"> = {
      setItem: (key, value) => {
        items[key] = value;
      },
    };
    const s: Settings = { mode: "spread", fit: "width", dir: "rtl", zoom: 200, turn: "swipe" };
    saveSettings(s, fakeStorage);
    expect(items[SETTINGS_KEY]).toBe(JSON.stringify(s));
  });

  it("swallows a throwing setItem", () => {
    const fakeStorage: Pick<Storage, "setItem"> = {
      setItem: () => {
        throw new Error("quota exceeded");
      },
    };
    expect(() => saveSettings(DEFAULT_SETTINGS, fakeStorage)).not.toThrow();
  });
});

describe("page turn setting", () => {
  it("defaults to slide", () => {
    expect(DEFAULT_SETTINGS.turn).toBe("slide");
    expect(parseSettings(JSON.stringify({ mode: "single" }), null).turn).toBe("slide");
  });

  it("keeps a valid turn and rejects a bad one", () => {
    expect(parseSettings(JSON.stringify({ turn: "swipe" }), null).turn).toBe("swipe");
    expect(parseSettings(JSON.stringify({ turn: "none" }), null).turn).toBe("none");
    expect(parseSettings(JSON.stringify({ turn: "bogus" }), null).turn).toBe("slide");
  });
});

function memStore(init: Record<string, string> = {}) {
  const m = { ...init };
  return {
    m,
    getItem: (k: string) => (k in m ? m[k] : null),
    setItem: (k: string, v: string) => {
      m[k] = v;
    },
  };
}

const RTL: Settings = { mode: "spread", fit: "width", dir: "rtl", zoom: 150, turn: "swipe" };

describe("loadReaderSettings", () => {
  it("uses the server value over a browser value", async () => {
    const st = memStore({ [SETTINGS_KEY]: JSON.stringify(DEFAULT_SETTINGS) });
    const api = { getReaderSettings: vi.fn(async () => ({ stored: true, settings: RTL })), putReaderSettings: vi.fn() };
    expect(await loadReaderSettings(api as never, st)).toEqual(RTL);
    expect(api.putReaderSettings).not.toHaveBeenCalled();
    expect(JSON.parse(st.m[SETTINGS_KEY])).toEqual(RTL);
  });

  it("moves a browser value to the server when the server has none", async () => {
    const st = memStore({ [SETTINGS_KEY]: JSON.stringify(RTL) });
    const api = {
      getReaderSettings: vi.fn(async () => ({ stored: false, settings: DEFAULT_SETTINGS })),
      putReaderSettings: vi.fn(async (b: Settings) => b),
    };
    expect(await loadReaderSettings(api as never, st)).toEqual(RTL);
    expect(api.putReaderSettings).toHaveBeenCalledWith(RTL);
  });

  it("returns defaults when neither side has a value", async () => {
    const api = {
      getReaderSettings: vi.fn(async () => ({ stored: false, settings: DEFAULT_SETTINGS })),
      putReaderSettings: vi.fn(),
    };
    expect(await loadReaderSettings(api as never, memStore())).toEqual(DEFAULT_SETTINGS);
    expect(api.putReaderSettings).not.toHaveBeenCalled();
  });

  it("falls back to the browser value when the server fails", async () => {
    const st = memStore({ [SETTINGS_KEY]: JSON.stringify(RTL) });
    const api = { getReaderSettings: vi.fn(async () => Promise.reject(new Error("net"))), putReaderSettings: vi.fn() };
    expect(await loadReaderSettings(api as never, st)).toEqual(RTL);
  });
});

describe("saveReaderSettings", () => {
  it("saves to the browser and the server, and ignores a server failure", () => {
    const st = memStore();
    const api = { getReaderSettings: vi.fn(), putReaderSettings: vi.fn(async () => Promise.reject(new Error("net"))) };
    expect(() => saveReaderSettings(api as never, RTL, st)).not.toThrow();
    expect(api.putReaderSettings).toHaveBeenCalledWith(RTL);
    expect(JSON.parse(st.m[SETTINGS_KEY])).toEqual(RTL);
  });
});
