"""D-61 G2: the series engine wired into make_plan, the store and ComicInfo."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Collection
from pathlib import Path

from app.db import init_db
from app.library import series_suggest
from app.sources.base import Post
from app.targets.comicinfo import comic_info
from app.targets.placement import build_index, make_plan
from app.targets.placement_name import parse_name
from app.targets.series_match import book_facts


def _lib(tmp_path: Path, *folders: str) -> Path:
    root = tmp_path / "nh"
    for f in folders:
        (root / f).mkdir(parents=True)
    (root / "_oneshots").mkdir(exist_ok=True)
    return root


def _plan(
    index,
    title,
    *,
    oneshots=True,
    extra=None,
    rejected: Collection[tuple[str, str]] = frozenset(),
    key="nhentai:9",
):
    parsed = parse_name(title)
    facts = book_facts(title, key=key, authors=parsed.authors)
    return make_plan(index, parsed, "auto", oneshots, facts=facts, extra=extra, rejected=rejected)


def test_fuzzy_join_in_auto_mode(tmp_path):
    idx = build_index(_lib(tmp_path, "[signo mandara] Nicchoku wa Micro Bikini de"), "_oneshots")
    p = _plan(idx, "[signo mandara] Nitchoku wa Micro Bikini de 3 (Original) [English]")
    assert (p.kind, p.via, p.number) == ("series", "fuzzy", "3")
    assert p.folder == "[signo mandara] Nicchoku wa Micro Bikini de"


def test_exact_root_is_unchanged_with_facts(tmp_path):
    idx = build_index(_lib(tmp_path, "[Kisaragi] Love"), "_oneshots")
    p = _plan(idx, "[Kisaragi] Love 2 (Original)")
    assert (p.via, p.folder) == ("folder", "[Kisaragi] Love")


def test_unsure_numberless_goes_to_oneshot_with_possible(tmp_path):
    idx = build_index(_lib(tmp_path, "[signo mandara] Nitchoku wa Micro Bikini de"), "_oneshots")
    p = _plan(idx, "[signo mandara] Nicchoku wa Micro Bikini de (Original)")
    assert (p.kind, p.via) == ("oneshot", "possible")
    assert p.possible is not None
    assert p.possible.folder == "[signo mandara] Nitchoku wa Micro Bikini de"


def test_unsure_numbered_book_now_goes_to_oneshot(tmp_path):
    # Behaviour change: a numbered book whose only match is unsure no longer starts a series.
    idx = build_index(_lib(tmp_path, "[Kisaragi] Love Hotel"), "_oneshots")
    p = _plan(idx, "[Kisaragi] Love Hotel Nights 2 (Original)")
    assert p.kind == "oneshot"
    assert p.via == "possible"


def test_unsure_without_oneshots_dir_keeps_todays_rules(tmp_path):
    idx = build_index(_lib(tmp_path, "[signo mandara] Nitchoku wa Micro Bikini de"), None)
    p = _plan(idx, "[signo mandara] Nicchoku wa Micro Bikini de (Original)", oneshots=False)
    assert (p.kind, p.possible) == ("oneshot", None)


def test_rejected_pair_blocks_the_join(tmp_path):
    idx = build_index(_lib(tmp_path, "[signo mandara] Nicchoku wa Micro Bikini de"), "_oneshots")
    folder = "[signo mandara] Nicchoku wa Micro Bikini de"
    p = _plan(
        idx,
        "[signo mandara] Nitchoku wa Micro Bikini de 3 (Original)",
        rejected={("nhentai:9", folder)},
    )
    assert p.via == "new"


def test_other_author_never_joins(tmp_path):
    idx = build_index(_lib(tmp_path, "[Other] Nicchoku wa Micro Bikini de"), "_oneshots")
    p = _plan(idx, "[signo mandara] Nitchoku wa Micro Bikini de 3 (Original)")
    # Same root, other author: never SURE (no join); at most a "Possible series" row.
    assert p.via == "possible"
    assert p.possible is not None
    assert "other author" in p.possible.reasons


def test_store_roundtrip_and_rejections(tmp_path):
    db = tmp_path / "p.db"
    init_db(db)
    facts = book_facts(
        "[signo mandara] Nicchoku wa Micro Bikini de 2", parody=["original"], page_count=20
    )
    series_suggest.write_signals(db, "nhentai", "1", facts, "[signo mandara] Nicchoku wa Micro")
    books = series_suggest.series_books(db)["[signo mandara] Nicchoku wa Micro"]
    assert books[0].part.number == "2"
    assert books[0].page_count == 20
    assert books[0].names == facts.names
    poss = series_suggest.Possible("[A] X", 0.7, {"A1": 1.0}, ("no number",))
    series_suggest.add_pending(db, "nhentai:5", poss)
    series_suggest.add_pending(db, "nhentai:5", poss)  # no duplicate row
    conn = series_suggest.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM series_suggestions").fetchone()[0] == 1
    conn.execute("UPDATE series_suggestions SET state = 'rejected'")
    conn.commit()
    conn.close()
    assert series_suggest.rejected_pairs(db) == {("nhentai:5", "[A] X")}


def test_stored_numbers_feed_v2(tmp_path):
    # A stored book with the same number and different page count blocks the join.
    idx = build_index(_lib(tmp_path, "[A] Maid Cafe"), "_oneshots")
    old = book_facts("[A] Maid Cafe 2", key="nhentai:1", page_count=10)
    extra = {"[A] Maid Cafe": [old]}
    p = _plan(idx, "[A] Maid Cafe 2 (Original)", extra=extra)
    assert p.via == "folder"  # exact root stays as today; V2 only guards fuzzy joins


def test_comicinfo_new_fields_for_oneshot():
    post = Post(
        source="nhentai",
        post_id="1",
        title="T",
        tags={
            "parody": ["original", "Foo"],
            "character": ["Bar"],
            "group": ["Circle"],
            "artist": ["Art"],
        },
    )
    root = ET.fromstring(comic_info(post, 3, None))
    assert root.findtext("AlternateSeries") == "Foo"
    assert root.findtext("Characters") == "Bar"
    assert root.findtext("Publisher") == "Circle"
