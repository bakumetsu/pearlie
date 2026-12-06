from __future__ import annotations

from typing import Any

from app.update.release_notes import (
    MAX_ITEMS,
    clean_commits,
    commit_date,
    hide_commit_ids,
    make_entry,
    parse_release,
    release_entry,
)

NEW_BODY = """## Highlights
- Something big.

## Fixed
- Trash: a purge can no longer race a Restore. (abc1234, def5678)

## Added
- Discover: a site dropdown with check boxes. (1234567)
- A line with no area.

## Security
- Update: the download is checked by git tree hash.

## Internal
- Tests for the update parser.
"""

LEGACY_BODY = """## New
- Search: saved searches
- A very long prefix that is over the limit: text

## Fixes
- Reader: page jump

## Performance
- Grid: faster scroll

## Breaking for reverse-proxy users
- Proxy: Breaking: set the header

## Known issues
- Something known

## In this build
- A build note
"""


def _flat(by_type: dict[str, list[dict[str, Any]]]) -> dict[str, list[str]]:
    return {k: [i["text"] for i in v] for k, v in by_type.items()}


def _c(msg: str, parents: int = 1, sha: str | None = None) -> dict[str, Any]:
    c: dict[str, Any] = {"commit": {"message": msg}, "parents": [{}] * parents}
    if sha:
        c["sha"] = sha
    return c


def test_new_format_groups_in_fixed_order_and_ignores_highlights_internal() -> None:
    entry = release_entry("v0.11.0", "2026-11-30", NEW_BODY, "https://x")
    assert entry is not None
    assert [g["type"] for g in entry["groups"]] == ["added", "fixed", "security"]
    assert entry["kind"] == "main" and entry["version"] == "0.11.0"
    assert entry["date"] == "2026-11-30" and entry["source"] == "release"
    assert "total" not in entry and "highlights" not in entry
    texts = [i["text"] for g in entry["groups"] for i in g["items"]]
    assert "Something big." not in texts and "Tests for the update parser." not in texts


def test_area_split_and_commit_ids_hidden() -> None:
    entry = release_entry("v0.11.0", None, NEW_BODY, None)
    assert entry is not None
    fixed = next(g for g in entry["groups"] if g["type"] == "fixed")["items"][0]
    assert fixed == {
        "area": "Trash",
        "text": "a purge can no longer race a Restore.",
        "commits": [],
    }
    added = next(g for g in entry["groups"] if g["type"] == "added")["items"]
    assert added[1] == {"area": None, "text": "A line with no area.", "commits": []}


def test_area_over_24_chars_is_not_split() -> None:
    got = parse_release("## Added\n- A very long prefix that is over the limit: text\n")
    assert got["added"][0]["area"] is None
    assert got["added"][0]["text"].startswith("A very long prefix")


def test_breaking_text_kept() -> None:
    got = parse_release("## Changed\n- Proxy: Breaking: set the header. (abcdef0)\n")
    assert got["changed"][0]["text"] == "Breaking: set the header."
    assert got["changed"][0]["area"] == "Proxy"


def test_dev_bullet_prefix_dropped() -> None:
    got = parse_release("## Added\n- [dev] Kit tool\n- Search: real line\n")
    assert _flat(got) == {"added": ["real line"]}


def test_legacy_headings_mapped_and_known_issues_dropped() -> None:
    got = parse_release(LEGACY_BODY)
    flat = _flat(got)
    assert flat["added"][0] == "saved searches"
    assert flat["fixed"] == ["page jump"]
    assert flat["changed"] == ["faster scroll", "Breaking: set the header"]
    assert "Something known" not in sum(flat.values(), [])
    assert "A build note" not in sum(flat.values(), [])


def test_empty_or_unparseable_body_is_none() -> None:
    assert release_entry("v0.1.0", None, "", None) is None
    assert release_entry("v0.1.0", None, None, None) is None
    assert release_entry("v0.1.0", None, "just words\n## Internal\n- x", None) is None


def test_cap_counts_cut_lines() -> None:
    body = "## Added\n" + "".join(f"- Area: line {i}\n" for i in range(MAX_ITEMS + 5))
    entry = release_entry("v0.2.0", None, body, "https://m")
    assert entry is not None
    assert sum(len(g["items"]) for g in entry["groups"]) == MAX_ITEMS
    assert entry["more"] == 5 and entry["more_url"] == "https://m"


def test_commit_types_map_and_dev_types_drop() -> None:
    got = clean_commits(
        [
            _c("feat(discover): add dropdown", sha="a" * 40),
            _c("fix(trash): stop race"),
            _c("refactor(grid): tidy"),
            _c("perf(grid): quick"),
            _c("docs: words"),
            _c("chore: x"),
            _c("test(a): t"),
            _c("plain subject"),
        ]
    )
    assert _flat(got) == {
        "added": ["Add dropdown"],
        "fixed": ["Stop race"],
        "changed": ["Tidy", "Quick"],
    }
    assert got["added"][0]["area"] == "Discover" and got["added"][0]["commits"] == []


def test_dev_scopes_and_patterns_drop() -> None:
    got = clean_commits(
        [
            _c("feat(stub): new fixture"),
            _c("fix(kit): tool"),
            _c("feat(a): ticket T-123 done"),
            _c("feat(a): edit backend/app/x.py"),
            _c("fix(a): pytest runs"),
            _c("fix(a): the llama model"),
            _c("feat(a): worker lint ticket words stay"),
        ]
    )
    assert _flat(got) == {"added": ["Worker lint ticket words stay"]}


def test_merges_wip_and_dedupe_dropped() -> None:
    got = clean_commits(
        [
            _c("feat(a): merged", parents=2),
            _c("Merge branch 'x'"),
            _c("WIP feat(a): half"),
            _c("fixup! feat(a): y"),
            _c("feat(a): same"),
            _c("feat(a): same"),
            _c("feat(b): same"),
        ]
    )
    assert _flat(got) == {"added": ["Same", "Same"]}


def test_no_scope_has_no_area_and_long_text_cut_at_period() -> None:
    long = "feat: first sentence. " + "x" * 150
    got = clean_commits([_c(long)])
    assert got["added"][0]["area"] is None
    assert got["added"][0]["text"] == "First sentence"


def test_make_entry_none_when_empty() -> None:
    assert make_entry("dev", "0.1.0-dev.1", None, {}, None, "commits") is None


def test_commit_date_reads_newest_commit() -> None:
    c = {"commit": {"message": "x", "committer": {"date": "2026-11-30T10:00:00Z"}}}
    assert commit_date([c]) == "2026-11-30"
    assert commit_date([]) is None
    assert commit_date([{"commit": {"committer": {"date": "bad"}}}]) is None


def test_trailing_commit_ids_are_stripped_but_other_parentheses_stay() -> None:
    got = parse_release(
        """## Fixed
- A: one id. (abc1234)
- B: two ids. (abc1234, def5678)
- C: no id.
- D: keeps (not hex) here. (see notes)
- E: short (abc123)
"""
    )
    items = got["fixed"]
    assert [i["text"] for i in items] == [
        "one id.",
        "two ids.",
        "no id.",
        "keeps (not hex) here. (see notes)",
        "short (abc123)",
    ]
    assert all(i["commits"] == [] for i in items)


def test_hide_commit_ids_clears_old_cached_items() -> None:
    old = {
        "version": "1",
        "groups": [
            {"type": "fixed", "items": [{"area": None, "text": "x", "commits": ["abc1234"]}]}
        ],
    }
    assert hide_commit_ids(old)["groups"][0]["items"][0]["commits"] == []
    assert old["groups"][0]["items"][0]["commits"] == ["abc1234"]
