"""Pure parsing for the readable changelog: Release text and commit subjects to entries."""

from __future__ import annotations

import re
from typing import Any

MAX_ITEMS = 50
GROUP_ORDER = ("added", "changed", "deprecated", "removed", "fixed", "security")

Entry = dict[str, Any]

_HEADINGS = {
    "added": "added",
    "changed": "changed",
    "deprecated": "deprecated",
    "removed": "removed",
    "fixed": "fixed",
    "security": "security",
    # legacy headings (releases before the keepachangelog format)
    "new": "added",
    "fixes": "fixed",
    "performance": "changed",
    "breaking": "changed",
    "breaking for reverse-proxy users": "changed",
}
_HEADING_RE = re.compile(r"^#{2,3}\s+(.*?)\s*#*\s*$")
_BULLET_RE = re.compile(r"^[-*+]\s+(\S.*)$")
_IDS_RE = re.compile(r"\s*\(\s*([0-9a-f]{7,40}(?:\s*,\s*[0-9a-f]{7,40})*)\s*\)\s*$")
_AREA_MAX = 24
_TEXT_CUT = 140

_SUBJECT_RE = re.compile(r"^(\w+)(?:\(([^)]*)\))?(!)?:\s*(\S.*)$")
_TYPE_GROUP = {"feat": "added", "fix": "fixed", "refactor": "changed", "perf": "changed"}
_DEV_SCOPES = {
    "stub", "kit", "ci", "deps", "test", "tests", "docs", "build", "tooling", "release",
}  # fmt: skip
_DEV_TEXT_RE = re.compile(r"\b[TDW]-\d+\b|\w/\w+\.\w+|\b(?i:pytest|vitest|llama)\b")
_SKIP_PREFIXES = ("Merge ", "WIP", "fixup!", "squash!")


def _item(area: str | None, text: str, commits: list[str]) -> dict[str, Any]:
    return {"area": area, "text": text, "commits": commits}


def hide_commit_ids(entry: Entry) -> Entry:
    """Copy of an entry whose items carry no commit ids (also for old cached entries)."""
    groups = [
        {**g, "items": [{**it, "commits": []} for it in g.get("items", [])]}
        for g in entry.get("groups", [])
    ]
    return {**entry, "groups": groups}


def _split_area(line: str) -> tuple[str | None, str]:
    head, sep, rest = line.partition(": ")
    head = head.strip().strip("*").strip()
    if sep and head and len(head) <= _AREA_MAX and rest.strip():
        return head, rest.strip()
    return None, line


def _parse_bullet(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.lower().startswith("[dev]"):
        return None
    m = _IDS_RE.search(text)
    if m is not None:
        text = text[: m.start()].rstrip()
    area, body = _split_area(text)
    if not body:
        return None
    return _item(area, body, [])


def _cap(by_type: dict[str, list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], int]:
    """Groups in fixed order, empty ones dropped, at most MAX_ITEMS lines; and the cut count."""
    groups: list[dict[str, Any]] = []
    left = MAX_ITEMS
    cut = 0
    for gtype in GROUP_ORDER:
        items = by_type.get(gtype, [])
        keep = items[: max(left, 0)]
        left -= len(keep)
        cut += len(items) - len(keep)
        if keep:
            groups.append({"type": gtype, "items": keep})
    return groups, cut


def make_entry(
    kind: str,
    version: str,
    date: str | None,
    by_type: dict[str, list[dict[str, Any]]],
    more_url: str | None,
    source: str,
) -> Entry | None:
    """An Entry from grouped items; None when there is no line to show."""
    groups, cut = _cap(by_type)
    if not groups:
        return None
    return {
        "kind": kind,
        "version": version,
        "date": date,
        "groups": groups,
        "more": cut,
        "more_url": more_url,
        "source": source,
    }


def parse_release(body: str) -> dict[str, list[dict[str, Any]]]:
    """Group the bullets of a Release text. Unknown headings, Highlights and Internal drop."""
    by_type: dict[str, list[dict[str, Any]]] = {}
    current: str | None = None
    for line in body.splitlines():
        stripped = line.strip()
        h = _HEADING_RE.match(stripped)
        if h is not None:
            current = _HEADINGS.get(h.group(1).strip().rstrip(":").lower())
            continue
        if current is None:
            continue
        b = _BULLET_RE.match(stripped)
        if b is None:
            continue
        item = _parse_bullet(b.group(1))
        if item is not None:
            by_type.setdefault(current, []).append(item)
    return by_type


def release_entry(
    tag: str, date: str | None, body: str | None, more_url: str | None
) -> Entry | None:
    """Entry for a Main release; None for an empty or unparseable body (commit fallback)."""
    if not isinstance(body, str) or not body.strip():
        return None
    return make_entry("main", tag[1:], date, parse_release(body), more_url, "release")


def _clean_text(text: str) -> str:
    text = text.strip()
    if len(text) > _TEXT_CUT and "." in text:
        text = text[: text.index(".")].strip() or text
    return text[0].upper() + text[1:] if text else text


def _commit_item(c: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    parents = c.get("parents")
    if isinstance(parents, list) and len(parents) > 1:
        return None
    commit = c.get("commit")
    message = commit.get("message") if isinstance(commit, dict) else None
    if not isinstance(message, str):
        return None
    subject = message.split("\n", 1)[0].strip()
    if not subject or subject.startswith(_SKIP_PREFIXES):
        return None
    m = _SUBJECT_RE.match(subject)
    if m is None:
        return None
    gtype = _TYPE_GROUP.get(m.group(1))
    scope = (m.group(2) or "").strip()
    if gtype is None or scope.lower() in _DEV_SCOPES:
        return None
    text = _clean_text(m.group(4))
    if not text or _DEV_TEXT_RE.search(text):
        return None
    area = scope.replace("-", " ").replace("_", " ").title() if scope else None
    return gtype, _item(area, text, [])


def clean_commits(commits: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group commit subjects (newest first) by the Dev rules; developer-only lines drop."""
    by_type: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str | None, str]] = set()
    for c in commits:
        got = _commit_item(c)
        if got is None:
            continue
        gtype, item = got
        key = (item["area"], item["text"])
        if key in seen:
            continue
        seen.add(key)
        by_type.setdefault(gtype, []).append(item)
    return by_type


def commit_date(commits: list[dict[str, Any]]) -> str | None:
    """ISO date (UTC) of the newest commit (first in the list), before any filter."""
    if not commits:
        return None
    commit = commits[0].get("commit")
    committer = commit.get("committer") if isinstance(commit, dict) else None
    raw = committer.get("date") if isinstance(committer, dict) else None
    if not isinstance(raw, str) or not re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        return None
    return raw[:10]
