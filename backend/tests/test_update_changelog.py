from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import httpx
from fastapi import FastAPI

from app.db import connect, init_db
from app.update.changelog import Changelog
from app.update.repo import API_BASE, RELEASES_API_URL
from app.update.version import dev_version

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
RELS = RELEASES_API_URL + "?per_page=100"


def _c(msg: str, parents: int = 1) -> dict[str, Any]:
    return {"commit": {"message": msg}, "parents": [{}] * parents}


def _dc(msg: str, date: str) -> dict[str, Any]:
    return {**_c(msg), "commit": {"message": msg, "committer": {"date": date}}}


def _rel(tag: str, body: str | None, **kw: Any) -> dict[str, Any]:
    return {
        "tag_name": tag,
        "published_at": "2026-11-30T12:00:00Z",
        "draft": False,
        "prerelease": False,
        "body": body,
        **kw,
    }


def _body(line: str) -> str:
    return f"## Added\n- Area: {line} (abc1234)\n"


def _mk(tmp_path: Path, routes: dict[str, Any], seen: list[str] | None = None) -> Changelog:
    db = tmp_path / "p.db"
    init_db(db)

    def h(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if seen is not None:
            seen.append(url)
        assert url.startswith("https://api.github.com/"), url
        if url not in routes:
            return httpx.Response(404)
        body = routes[url]
        if isinstance(body, httpx.Response):
            return body
        return httpx.Response(200, json=body)

    return Changelog(httpx.Client(transport=httpx.MockTransport(h)), db, "t")


def _cmp(base: str, head: str) -> str:
    return f"{API_BASE}/compare/{base}...{head}"


_REL = {
    RELS: [
        _rel("v0.3.0", _body("three")),
        _rel("v0.5.0", _body("five")),
        _rel("v0.4.0", _body("four")),
        _rel("v0.6.0-dev", _body("devtag")),
        _rel("v0.9.0", _body("pre"), prerelease=True),
        _rel("v0.8.0", _body("draft"), draft=True),
        _rel("junk", _body("junk")),
    ],
    _cmp("v0.5.0", "dev"): {
        "ahead_by": 7,
        "commits": [
            _dc("feat(a): older", "2026-11-28T00:00:00Z"),
            _dc("fix(b): newer", "2026-12-01T00:00:00Z"),
        ],
    },
}


def _get(cl: Changelog, channel: str = "main", **kw: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "installed_version": "0.4.0",
        "installed_commit": None,
        "installed_known": True,
        "latest_main": "0.5.0",
        "dev_head": SHA_A,
        "dev_label": "0.6.0-dev.7",
        "enabled": True,
        "force": False,
    }
    args.update(kw)
    return cl.get(channel, **args)


def _versions(out: dict[str, Any]) -> list[str]:
    return [e["version"] for e in out["entries"]]


def test_one_releases_call_builds_entries_sorted_and_filtered(tmp_path: Path) -> None:
    seen: list[str] = []
    out = _get(_mk(tmp_path, _REL, seen))
    assert seen[0] == RELS
    assert _versions(out) == [dev_version(7), "0.5.0", "0.4.0", "0.3.0"]
    assert out["entries"][1]["source"] == "release" and out["entries"][1]["date"] == "2026-11-30"
    assert out["has_more"] is False and out["stale"] is False


def test_entry_items_carry_commit_ids_and_no_total(tmp_path: Path) -> None:
    out = _get(_mk(tmp_path, _REL))
    e = out["entries"][1]
    assert e["groups"][0]["items"][0] == {"area": "Area", "text": "five", "commits": ["abc1234"]}
    assert "total" not in e and "highlights" not in e


def test_dev_entry_label_date_and_offset_zero_only(tmp_path: Path) -> None:
    cl = _mk(tmp_path, _REL)
    out = _get(cl, dev_label=None)
    dev = out["entries"][0]
    assert dev["kind"] == "dev" and dev["source"] == "commits"
    assert dev["date"] == "2026-12-01"
    assert dev["version"].endswith("-dev.7")
    assert [g["type"] for g in dev["groups"]] == ["added", "fixed"]
    page2 = _get(cl, offset=1, limit=1)
    assert all(e["kind"] == "main" for e in page2["entries"])


def test_tag_without_release_uses_commit_fallback(tmp_path: Path) -> None:
    routes = {
        RELS: [_rel("v0.4.0", _body("four")), _rel("v0.5.0", "")],
        _cmp("v0.4.0", "v0.5.0"): {"commits": [_c("fix(a): stop crash"), _c("feat(b): add thing")]},
        _cmp("v0.5.0", "dev"): {"ahead_by": 1, "commits": [_c("feat(a): x")]},
    }
    out = _get(_mk(tmp_path, routes))
    five = next(e for e in out["entries"] if e["version"] == "0.5.0")
    assert five["source"] == "commits"
    assert [g["type"] for g in five["groups"]] == ["added", "fixed"]


def test_latest_tag_missing_from_releases_is_built_from_commits(tmp_path: Path) -> None:
    routes = {
        RELS: [_rel("v0.4.0", _body("four"))],
        _cmp("v0.4.0", "v0.5.0"): {"commits": [_c("feat(a): add")]},
        _cmp("v0.5.0", "dev"): {"ahead_by": 1, "commits": [_c("feat(a): x")]},
    }
    out = _get(_mk(tmp_path, routes))
    assert _versions(out)[1:] == ["0.5.0", "0.4.0"]


def test_cache_v3_written_and_reused_without_request(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _REL, seen)
    _get(cl)
    with connect(tmp_path / "p.db") as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'update.changelog'").fetchone()
    store = json.loads(row["value"])
    assert store["version"] == 3 and store["releases"]["tags"][0] == "v0.5.0"
    assert set(store["releases"]["entries"]) == {"v0.3.0", "v0.4.0", "v0.5.0"}
    assert store["dev"]["key"] == SHA_A
    n = len(seen)
    again = _get(cl)
    assert len(seen) == n and _versions(again)[1] == "0.5.0"


def test_old_v2_store_is_dropped(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _REL, seen)
    old = {"release_blocks": {"version": 2, "tags": ["v0.5.0"], "blocks": {"v0.5.0": {}}}}
    with connect(tmp_path / "p.db") as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES ('update.changelog', ?)", (json.dumps(old),)
        )
    out = _get(cl)
    assert RELS in seen and _versions(out)[1] == "0.5.0"
    with connect(tmp_path / "p.db") as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'update.changelog'").fetchone()
    assert "release_blocks" not in json.loads(row["value"])


def test_refresh_refetches_with_one_release_call(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _REL, seen)
    _get(cl)
    seen.clear()
    _get(cl, force=True)
    assert seen.count(RELS) == 1 and len(seen) == 2  # releases + dev compare


def test_new_latest_refetches_when_checks_on(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _REL, seen)
    _get(cl, latest_main="0.4.0")
    seen.clear()
    _get(cl, latest_main="0.5.0")
    assert RELS not in seen  # v0.5.0 already cached
    seen.clear()
    routes = dict(_REL)
    routes[RELS] = [*_REL[RELS], _rel("v0.7.0", _body("seven"))]
    routes[_cmp("v0.7.0", "dev")] = {"ahead_by": 1, "commits": [_c("feat(a): x")]}
    cl2 = _mk(tmp_path, routes, seen)
    out = _get(cl2, latest_main="0.7.0")
    assert RELS in seen and _versions(out)[1] == "0.7.0"


def test_check_off_makes_no_fetch_and_nothing_cached_is_unavailable(tmp_path: Path) -> None:
    seen: list[str] = []
    out = _get(_mk(tmp_path, _REL, seen), enabled=False)
    assert seen == [] and out["unavailable"] is True and out["entries"] == []


def test_check_off_still_shows_cache_and_refresh_fetches(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _REL, seen)
    _get(cl)
    seen.clear()
    out = _get(cl, enabled=False)
    assert seen == [] and _versions(out)[1] == "0.5.0"
    _get(cl, enabled=False, force=True)
    assert RELS in seen


def test_github_error_serves_cache_stale(tmp_path: Path) -> None:
    routes = dict(_REL)
    cl = _mk(tmp_path, routes)
    _get(cl)
    routes[RELS] = httpx.Response(403)
    out = _get(cl, force=True)
    assert out["stale"] is True and _versions(out)[1] == "0.5.0"


def test_github_error_without_cache_is_unavailable_and_no_retry(tmp_path: Path) -> None:
    for status in (403, 429, 503):
        seen: list[str] = []
        sub = tmp_path / str(status)
        sub.mkdir()
        out = _get(_mk(sub, {RELS: httpx.Response(status)}, seen))
        assert out["unavailable"] is True and out["stale"] is True
        assert seen.count(RELS) == 1


def test_timeout_is_unavailable(tmp_path: Path) -> None:
    db = tmp_path / "p.db"
    init_db(db)

    def h(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    cl = Changelog(httpx.Client(transport=httpx.MockTransport(h)), db, "t")
    out = _get(cl)
    assert out["unavailable"] is True and out["stale"] is True


def test_paging_offset_limit_and_has_more(tmp_path: Path) -> None:
    rels = [_rel(f"v0.{i}.0", _body(f"n{i}")) for i in range(1, 13)]
    routes = {RELS: rels, _cmp("v0.12.0", "dev"): {"ahead_by": 1, "commits": [_c("feat(a): x")]}}
    cl = _mk(tmp_path, routes)
    first = _get(cl, latest_main="0.12.0")
    assert len(first["entries"]) == 11 and first["has_more"] is True  # dev + 10
    second = _get(cl, latest_main="0.12.0", offset=10)
    assert _versions(second) == ["0.2.0", "0.1.0"] and second["has_more"] is False
    assert len(_get(cl, latest_main="0.12.0", limit=99)["entries"]) == 11


def test_whats_new_main_only_versions_between_even_when_paged(tmp_path: Path) -> None:
    cl = _mk(tmp_path, _REL)
    out = _get(cl, installed_version="0.3.0")
    assert [e["version"] for e in out["whats_new"]] == ["0.5.0", "0.4.0"]
    deep = _get(cl, installed_version="0.3.0", limit=1)
    assert [e["version"] for e in deep["whats_new"]] == ["0.5.0", "0.4.0"]


def test_whats_new_main_null_cases(tmp_path: Path) -> None:
    cl = _mk(tmp_path, _REL)
    assert _get(cl, installed_version="0.5.0")["whats_new"] is None  # up to date
    assert _get(cl, installed_known=False)["whats_new"] is None  # local build
    assert _get(cl, installed_version="0.4.0-dev.3", latest_main="0.4.0")["whats_new"] is None
    assert _get(cl, offset=1)["whats_new"] is None  # offset 0 only


def _dev_routes() -> dict[str, Any]:
    routes = dict(_REL)
    routes[_cmp(SHA_B, SHA_A)] = {
        "ahead_by": 2,
        "commits": [_dc("feat(a): new one", "2026-12-01T00:00:00Z")],
    }
    return routes


def test_whats_new_dev_builds_from_installed_sha_to_head(tmp_path: Path) -> None:
    seen: list[str] = []
    cl = _mk(tmp_path, _dev_routes(), seen)
    out = _get(cl, "dev", installed_version="0.6.0-dev.5", installed_commit=SHA_B)
    wn = out["whats_new"]
    assert len(wn) == 1 and wn[0]["kind"] == "dev" and wn[0]["version"] == "0.6.0-dev.7"
    assert wn[0]["groups"][0]["items"][0]["text"] == "New one"
    assert out["default_filter"] == "dev"
    n = seen.count(_cmp(SHA_B, SHA_A))
    _get(cl, "dev", installed_version="0.6.0-dev.5", installed_commit=SHA_B)
    assert seen.count(_cmp(SHA_B, SHA_A)) == n  # own cache key
    with connect(tmp_path / "p.db") as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'update.changelog'").fetchone()
    assert json.loads(row["value"])["whats_new"]["key"] == f"{SHA_B}...{SHA_A}"


def test_whats_new_dev_null_for_unknown_equal_or_bad_sha(tmp_path: Path) -> None:
    cl = _mk(tmp_path, _dev_routes())
    for commit in (None, SHA_A, "nothex"):
        out = _get(cl, "dev", installed_version="0.6.0-dev.5", installed_commit=commit)
        assert out["whats_new"] is None


def test_default_filter_follows_channel(tmp_path: Path) -> None:
    cl = _mk(tmp_path, _REL)
    assert _get(cl, "main")["default_filter"] == "main"
    assert _get(cl, "dev")["default_filter"] == "dev"


def test_api_ignores_removed_channel_query(client: Any) -> None:
    app = cast(FastAPI, client.app)
    calls: list[tuple[str, dict[str, Any]]] = []

    class _Spy:
        def get(self, channel: str, **kw: Any) -> dict[str, Any]:
            calls.append((channel, kw))
            return {
                "default_filter": channel,
                "unavailable": False,
                "stale": False,
                "entries": [],
                "whats_new": None,
                "has_more": True,
            }

    app.state.update_changelog = _Spy()
    r = client.get("/api/update/changelog?channel=dev&offset=10&limit=5")
    assert r.status_code == 200 and r.json()["default_filter"] == "main"
    assert calls[-1][1]["offset"] == 10 and calls[-1][1]["limit"] == 5
    assert client.get("/api/update/changelog?limit=11").status_code == 422


def test_api_check_off_no_fetch(client: Any) -> None:
    app = cast(FastAPI, client.app)
    calls: list[dict[str, Any]] = []

    class _Spy:
        def get(self, channel: str, **kw: Any) -> dict[str, Any]:
            calls.append(kw)
            return {
                "default_filter": channel,
                "unavailable": True,
                "stale": False,
                "entries": [],
                "whats_new": None,
                "has_more": False,
            }

    app.state.update_changelog = _Spy()
    assert client.put("/api/update/settings", json={"check_enabled": False}).status_code == 200
    r = client.get("/api/update/changelog")
    assert r.status_code == 200 and r.json()["unavailable"] is True
    assert calls[-1]["enabled"] is False and calls[-1]["force"] is False
    client.get("/api/update/changelog?refresh=1")
    assert calls[-1]["force"] is True
