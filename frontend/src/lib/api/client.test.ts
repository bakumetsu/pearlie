import { describe, it, expect, vi } from "vitest";
import { createApi, ApiError } from "./client";
import { hostBlock } from "../stores/hostBlock.svelte";

function ok(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("host_not_allowed", () => {
  it("403 host_not_allowed sets the full-page host block message", async () => {
    const msg = "host not allowed: add pearlie.home to PEARLIE_ALLOWED_HOSTS";
    const api = createApi("", vi.fn().mockResolvedValue(ok({ code: "host_not_allowed", message: msg }, 403)));
    hostBlock.clear();
    const err = await api.health().catch((e: unknown) => e as ApiError);
    expect(err).toBeInstanceOf(ApiError);
    expect(hostBlock.message).toBe(msg);
    hostBlock.clear();
  });

  it("other 403s leave the host block unset", async () => {
    const api = createApi("", vi.fn().mockResolvedValue(ok({ code: "forbidden", message: "x" }, 403)));
    hostBlock.clear();
    await api.health().catch(() => undefined);
    expect(hostBlock.message).toBeNull();
  });
});

describe("createApi", () => {
  it("search builds /api/search?q=...&sources=a,b&page=2 and passes signal", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ results: [] }));
    const api = createApi("", fakeFetch);
    const signal = new AbortController().signal;

    await api.search({ q: "hello", sources: ["a", "b"], page: 2 }, signal);

    expect(fakeFetch).toHaveBeenCalledWith(
      expect.stringMatching(/^\/api\/search\?q=hello&sources=a%2Cb&page=2&safe=[01]$/),
      expect.objectContaining({ signal }),
    );
  });

  it("a search request sends X-Sent-At as epoch ms and nothing else extra", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ sections: [] }));
    const api = createApi("", fakeFetch);
    const before = Date.now();
    await api.search({ q: "" });
    const headers = (fakeFetch.mock.calls[0]![1] as RequestInit).headers as Record<string, string>;
    expect(Object.keys(headers)).toEqual(["X-Sent-At"]);
    expect(Number(headers["X-Sent-At"])).toBeGreaterThanOrEqual(before);
  });

  it("every search request carries the safe flag", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ sections: [] }));
    const api = createApi("", fakeFetch);
    await api.search({ q: "" });
    expect(String(fakeFetch.mock.calls[0]![0])).toMatch(/[?&]safe=[01]/);
  });

  it("rejectTag posts and unrejectTag deletes with the tag in the body", async () => {
    const fakeFetch = vi.fn().mockImplementation(async () => ok({ added: true, version: 2 }));
    const api = createApi("", fakeFetch);
    await api.rejectTag("x");
    await api.unrejectTag("x");
    expect(fakeFetch).toHaveBeenNthCalledWith(
      1,
      "/api/rules/reject",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ tag: "x" }) }),
    );
    expect(fakeFetch).toHaveBeenNthCalledWith(
      2,
      "/api/rules/reject",
      expect.objectContaining({ method: "DELETE", body: JSON.stringify({ tag: "x" }) }),
    );
  });

  it("webBook calls the nhentai book route", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ page_count: 3 }));
    const api = createApi("", fakeFetch);
    await api.webBook("nhentai", "12 3");
    expect(fakeFetch).toHaveBeenCalledWith("/api/media/web/nhentai/12%203/book", expect.anything());
  });

  it("list maps each Kind to its path and sends only defined params", async () => {
    const fakeFetch = vi.fn().mockImplementation(() => Promise.resolve(ok({ items: [] })));
    const api = createApi("", fakeFetch);
    const paths: Record<string, string> = {
      images: "/api/library/stash/images",
      videos: "/api/library/stash/videos",
      series: "/api/library/stump/series",
      books: "/api/library/stump/books",
    };

    for (const [kind, path] of Object.entries(paths)) {
      fakeFetch.mockClear();
      await api.list(kind as never, { favorite: true });
      expect(fakeFetch).toHaveBeenCalledWith(path + "?favorite=true", expect.anything());
    }
  });

  it("list sends the integer seed so pages of a random order stay stable", async () => {
    const fakeFetch = vi.fn().mockImplementation(() => Promise.resolve(ok({ items: [] })));
    const api = createApi("", fakeFetch);

    await api.list("series", { sort: "random", seed: 42, page: 2 });

    const url = fakeFetch.mock.calls[0][0] as string;
    expect(url).toContain("sort=random");
    expect(url).toContain("seed=42");
    expect(url).toContain("page=2");
  });

  it("save sends POST with JSON body and returns job_id", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ job_id: "j-1" }));
    const api = createApi("", fakeFetch);
    const body = { url: "https://example.com/img.jpg" };

    const result = await api.save(body as never);

    expect(fakeFetch).toHaveBeenCalledWith(
      "/api/save",
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    );
    expect(result).toEqual({ job_id: "j-1" });
  });

  it("save 409 rejects with ApiError status 409, code already_saved, libraryRef", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(
      ok({ code: "already_saved", message: "Dup", library_ref: { kind: "image", id: "7" } }, 409),
    );
    const api = createApi("", fakeFetch);

    const err = await api.save({ url: "x" } as never).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(409);
    expect(err.code).toBe("already_saved");
    expect(err.libraryRef).toEqual({ kind: "image", id: "7" });
  });

  it("422 maps code and message", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(
      ok({ code: "rejected_by_rule", message: "Nope" }, 422),
    );
    const api = createApi("", fakeFetch);

    const err = await api.search({ q: "x" }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(err.code).toBe("rejected_by_rule");
    expect(err.message).toBe("Nope");
  });

  it("non-JSON 500 maps to code \"error\"", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(new Response("oops", { status: 500 }));
    const api = createApi("", fakeFetch);

    const err = await api.search({ q: "x" }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(500);
    expect(err.code).toBe("error");
  });

  it("rejected fetch (TypeError) maps to ApiError status 0 code network", async () => {
    const fakeFetch = vi.fn().mockRejectedValue(new TypeError("failed"));
    const api = createApi("", fakeFetch);

    const err = await api.search({ q: "x" }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.code).toBe("network");
  });

  it("AbortError is rethrown as-is", async () => {
    const abortErr = new DOMException("Aborted", "AbortError");
    const fakeFetch = vi.fn().mockRejectedValue(abortErr);
    const api = createApi("", fakeFetch);

    await expect(api.search({ q: "x" })).rejects.toBe(abortErr);
  });

  it("saveProgress passes keepalive and posts the page", async () => {
    const fakeFetch = vi.fn().mockResolvedValue(ok({ page: 3, completed: false }));
    const api = createApi("", fakeFetch);

    await api.saveProgress("b1", 3, undefined, { keepalive: true });

    expect(fakeFetch).toHaveBeenCalledWith(
      "/api/library/stump/books/b1/progress",
      expect.objectContaining({
        keepalive: true,
        method: "POST",
        body: '{"page":3}',
      }),
    );
  });

  it("searchFilters passes the search capability through", async () => {
    const reply = { sources: { danbooru: { search: true, per_page_max: 200 } } };
    const api = createApi("", vi.fn().mockResolvedValue(ok(reply)));
    const filters = await api.searchFilters();
    const search: boolean | undefined = filters.danbooru.search;
    expect(search).toBe(true);
  });
});
