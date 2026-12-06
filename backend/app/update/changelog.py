"""Readable changelog for Options > Update, built from GitHub Release text and commits."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from app.db import connect
from app.update.release_notes import (
    Entry,
    clean_commits,
    commit_date,
    hide_commit_ids,
    make_entry,
    release_entry,
)
from app.update.repo import (
    RELEASES_API_URL,
    SHA_RE,
    TAG_RE,
    compare_page_url,
    compare_url,
    release_page_url,
    tag_commits_url,
)
from app.update.version import dev_version, parse_semver

_TIMEOUT = 5.0
_SETTINGS_KEY = "update.changelog"
PAGE_SIZE = 10
_CACHE_VERSION = 3


class _Unavailable(Exception):
    pass


class Changelog:
    def __init__(self, client: httpx.Client, db_path: Path, user_agent: str) -> None:
        self._client = client
        self._db_path = db_path
        self._user_agent = user_agent
        self._lock = threading.Lock()

    def get(
        self,
        channel: str,
        *,
        installed_version: str,
        installed_commit: str | None,
        installed_known: bool,
        latest_main: str | None,
        dev_head: str | None,
        dev_label: str | None,
        enabled: bool,
        force: bool,
        offset: int = 0,
        limit: int = PAGE_SIZE,
    ) -> dict[str, Any]:
        """One page of the changelog; fetches only when allowed (see _part, _releases).

        channel is the user's update channel (the default filter and the What's new
        mode). latest_main is the newest Main version without "v"; dev_head and
        dev_label are the Dev head sha and its <next>-dev.N label.
        """
        limit = max(1, min(limit, PAGE_SIZE))
        offset = max(0, offset)
        with self._lock:
            store = self._load()
            ok = True
            rel = store["releases"]
            want_tag = f"v{latest_main}" if latest_main else None
            stale_tags = not rel["tags"] or (want_tag is not None and want_tag not in rel["tags"])
            if force or (enabled and stale_tags):
                try:
                    self._refresh_releases(rel, want_tag)
                except _Unavailable:
                    ok = False
            tags: list[str] = rel["tags"]
            entries: dict[str, Entry] = rel["entries"]
            page = [entries[t] for t in tags[offset : offset + limit] if t in entries]
            has_more = len(tags) > offset + limit

            dev: Entry | None = None
            whats_new: list[Entry] | None = None
            if offset == 0:
                try:
                    dev = self._part(
                        store,
                        "dev",
                        dev_head if dev_head and SHA_RE.match(dev_head) else None,
                        force,
                        enabled,
                        lambda: self._dev_entry(tags),
                    )
                except _Unavailable:
                    dev, ok = store.get("dev", {}).get("data"), False
                whats_new, wn_ok = self._whats_new(
                    store,
                    channel,
                    entries,
                    installed_version,
                    installed_commit,
                    installed_known,
                    latest_main,
                    dev_head,
                    dev_label,
                    enabled,
                    force,
                )
                ok = ok and wn_ok
            self._save(store)
        shown: list[Entry] = [hide_commit_ids(e) for e in ([dev] if dev else []) + page]
        if whats_new is not None:
            whats_new = [hide_commit_ids(e) for e in whats_new]
        return {
            "default_filter": channel if channel in ("main", "dev") else "main",
            "unavailable": not shown and not whats_new,
            "stale": not ok,
            "entries": shown,
            "whats_new": whats_new,
            "has_more": has_more,
        }

    # -- cache ---------------------------------------------------------------

    @staticmethod
    def _part(
        store: dict[str, Any],
        name: str,
        key: str | None,
        force: bool,
        enabled: bool,
        build: Callable[[], Any],
    ) -> Any:
        """Cached part; refetched on force, or when missing/moved and checks are on."""
        entry: Any = store.get(name)
        have = isinstance(entry, dict) and "data" in entry
        fresh = have and (key is None or entry["key"] == key)
        if have and fresh and not force:
            return entry["data"]
        if not (force or enabled):
            return entry["data"] if have else None
        data = build()
        store[name] = {"key": key, "data": data}
        return data

    def _load(self) -> dict[str, Any]:
        """The v3 store; any other shape (old caches) is dropped."""
        data: Any = {}
        try:
            with connect(self._db_path) as conn:
                row = conn.execute(
                    "SELECT value FROM settings WHERE key = ?", (_SETTINGS_KEY,)
                ).fetchone()
            data = json.loads(row["value"]) if row else {}
        except (sqlite3.Error, json.JSONDecodeError, ValueError, TypeError):
            data = {}
        rel = data.get("releases") if isinstance(data, dict) else None
        valid = (
            isinstance(data, dict)
            and data.get("version") == _CACHE_VERSION
            and isinstance(rel, dict)
            and isinstance(rel.get("tags"), list)
            and isinstance(rel.get("entries"), dict)
        )
        if not valid:
            return {
                "version": _CACHE_VERSION,
                "releases": {"fetched": 0, "tags": [], "entries": {}},
            }
        return data  # type: ignore[no-any-return]

    def _save(self, store: dict[str, Any]) -> None:
        try:
            with connect(self._db_path) as conn:
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (_SETTINGS_KEY, json.dumps(store)),
                )
        except sqlite3.Error:
            pass  # never let a DB failure break the card

    # -- GitHub --------------------------------------------------------------

    def _get(self, url: str) -> Any:
        headers = {"User-Agent": self._user_agent, "Accept": "application/vnd.github+json"}
        try:
            resp = self._client.get(url, headers=headers, timeout=_TIMEOUT)
            if resp.status_code != 200:
                raise _Unavailable
            return resp.json()
        except (httpx.HTTPError, ValueError) as e:
            raise _Unavailable from e

    def _compare(self, base: str, head: str) -> tuple[list[dict[str, Any]], int]:
        """Commits newest first, and the compare's ahead_by."""
        data = self._get(compare_url(base, head))
        commits = data.get("commits") if isinstance(data, dict) else None
        if not isinstance(commits, list):
            raise _Unavailable
        found = [c for c in reversed(commits) if isinstance(c, dict)]
        ahead = data.get("ahead_by")
        return found, ahead if isinstance(ahead, int) and ahead >= 0 else len(found)

    def _refresh_releases(self, rel: dict[str, Any], want_tag: str | None) -> None:
        """One releases call rebuilds every Main entry; tags without text use commits."""
        data = self._get(RELEASES_API_URL + "?per_page=100")
        if not isinstance(data, list):
            raise _Unavailable
        found: dict[str, tuple[str | None, Any]] = {}
        for item in data:
            if not isinstance(item, dict) or item.get("draft") or item.get("prerelease"):
                continue
            tag = item.get("tag_name")
            if not isinstance(tag, str) or TAG_RE.match(tag) is None:
                continue
            published = item.get("published_at")
            date = published[:10] if isinstance(published, str) else None
            found[tag] = (date, item.get("body"))
        if want_tag and want_tag not in found and TAG_RE.match(want_tag):
            found[want_tag] = (None, None)
        tags = sorted(found, key=lambda t: parse_semver(t[1:]) or (0, 0, 0), reverse=True)
        old: dict[str, Entry] = rel["entries"]
        entries: dict[str, Entry] = {}
        for i, tag in enumerate(tags):
            date, body = found[tag]
            prev = tags[i + 1] if i + 1 < len(tags) else None
            more_url = compare_page_url(prev, tag) if prev else release_page_url(tag)
            entry = release_entry(tag, date, body, more_url)
            if entry is None and old.get(tag, {}).get("source") == "commits":
                entry = old[tag]
            if entry is None:
                try:
                    entry = self._commit_entry(tag, prev, date, more_url)
                except _Unavailable:
                    continue
            if entry is not None:
                entries[tag] = entry
        rel["fetched"] = int(time.time())
        rel["tags"] = tags
        rel["entries"] = entries

    def _commit_entry(
        self, tag: str, prev: str | None, date: str | None, more_url: str
    ) -> Entry | None:
        if prev is not None:
            commits, _ = self._compare(prev, tag)
        else:
            data = self._get(tag_commits_url(tag))
            if not isinstance(data, list):
                raise _Unavailable
            commits = [c for c in data if isinstance(c, dict)]
        return make_entry(
            "main",
            tag[1:],
            date or commit_date(commits),
            clean_commits(commits),
            more_url,
            "commits",
        )

    def _dev_entry(self, tags: list[str]) -> Entry | None:
        if not tags:
            raise _Unavailable
        last = tags[0]
        commits, ahead = self._compare(last, "dev")
        return make_entry(
            "dev",
            dev_version(ahead),
            commit_date(commits),
            clean_commits(commits),
            compare_page_url(last, "dev"),
            "commits",
        )

    def _whats_new(
        self,
        store: dict[str, Any],
        channel: str,
        entries: dict[str, Entry],
        installed_version: str,
        installed_commit: str | None,
        installed_known: bool,
        latest_main: str | None,
        dev_head: str | None,
        dev_label: str | None,
        enabled: bool,
        force: bool,
    ) -> tuple[list[Entry] | None, bool]:
        """(entries newer than the install, ok); None for a local/unknown build or nothing new."""
        if not installed_known:
            return None, True
        if channel == "main":
            if not latest_main:
                return None, True
            have = parse_semver(installed_version.split("-", 1)[0])
            want = parse_semver(latest_main)
            if have is None or want is None or want <= have:
                return None, True
            picked = sorted(
                (
                    (v, e)
                    for e in entries.values()
                    if (v := parse_semver(e["version"])) is not None and have < v <= want
                ),
                key=lambda p: p[0],
                reverse=True,
            )
            return ([e for _, e in picked] or None), True
        if installed_commit is None or not dev_head or not SHA_RE.match(dev_head):
            return None, True
        if installed_commit == dev_head or not SHA_RE.match(installed_commit):
            return None, True

        def build() -> Entry | None:
            commits, ahead = self._compare(installed_commit, dev_head)
            return make_entry(
                "dev",
                dev_label or dev_version(ahead),
                commit_date(commits),
                clean_commits(commits),
                compare_page_url(installed_commit, dev_head),
                "commits",
            )

        try:
            entry: Entry | None = self._part(
                store, "whats_new", f"{installed_commit}...{dev_head}", force, enabled, build
            )
        except _Unavailable:
            return None, False
        return ([entry] if entry else None), True


class FakeChangelog:
    """Fixture-mode stand-in: canned data, no network."""

    def get(self, channel: str, **_: Any) -> dict[str, Any]:
        entry = make_entry(
            "main",
            "0.0.1",
            None,
            {"added": [{"area": "Demo", "text": "Sample change.", "commits": []}]},
            None,
            "release",
        )
        return {
            "default_filter": channel if channel in ("main", "dev") else "main",
            "unavailable": False,
            "stale": False,
            "entries": [entry] if entry else [],
            "whats_new": None,
            "has_more": False,
        }
