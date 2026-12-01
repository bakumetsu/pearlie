"""Move suggestions: scoring, cache and Stump call budget (fake book server, no real Stump)."""

from datetime import date
from typing import Any, cast

from app.bookserver.base import BookDTO, BookServer, PageResult, SeriesDTO
from app.bookserver.stump import series_dto
from app.db import connect
from app.library.move_suggest import (
    LIST_PAGE,
    SeriesMetaCache,
    recent_ids,
    suggest,
    title_score,
    title_tokens,
)
from tests import stump_mock
from tests.test_stump_move import app_state, client, remove


def sdto(i: int, title: str, **kw: Any) -> SeriesDTO:
    return SeriesDTO(
        id=f"s{i}",
        library_id="L1",
        name=title,
        title=title,
        path=kw.pop("path", f"/lib/other/{title}"),
        created_at="",
        book_count=3,
        **kw,
    )


def bdto(i: int, title: str, **kw: Any) -> BookDTO:
    return BookDTO(
        id=f"b{i}",
        library_id="L1",
        series_id="src",
        name=title,
        title=title,
        path="",
        created_at="",
        **kw,
    )


class FakeServer:
    def __init__(self, series: list[SeriesDTO], books: list[BookDTO]) -> None:
        self.series, self.books = series, books
        self.calls = 0

    def list_series(
        self, page: int, size: int, q: str, sort: str, library_id: str | None = None
    ) -> PageResult[SeriesDTO]:
        self.calls += 1
        chunk = self.series[(page - 1) * size : page * size]
        total = max(1, -(-len(self.series) // size))
        return PageResult(
            items=chunk, page=page, size=size, total_pages=total, total_items=len(self.series)
        )

    def series_books(self, series_id: str) -> tuple[list[BookDTO], bool]:
        self.calls += 1
        return list(self.books), False


SRC = sdto(0, "Source", path="/lib/Source")


def run(server: FakeServer, cache: SeriesMetaCache, ids: list[str], limit: int = 30, **kw: Any):
    return suggest(
        cast(BookServer, server),
        cache,
        SRC,
        ids,
        limit,
        kw.get("exclude", set()),
        kw.get("recent", set()),
        kw.get("today"),
    )


def test_tokens_drop_volume_words_numbers_and_brackets():
    assert title_tokens("[Group] Dragon Tales Vol. 12 (Digital)") == ["dragon", "tales"]
    assert title_score("Dragon Tales 03", "Dragon Tales") == 1.0
    assert title_score("Dragon Tales", "Cooking Show") < 0.3


def test_same_author_and_title_stem_rank_first():
    series = [
        sdto(1, "Cooking Show"),
        sdto(2, "Dragon Tales"),
        sdto(3, "Unrelated", creators=["Jane Doe"]),
        sdto(4, "Another", creators=["Nobody"]),
    ]
    books = [bdto(1, "Dragon Tales 03", authors=["Jane Doe"], tags=[])]
    out = run(FakeServer(series, books), SeriesMetaCache(), ["b1"], limit=10)
    assert [(s.id, m) for s, m in out[:2]] == [("s2", True), ("s3", True)]
    assert {s.id for s, m in out if not m} == {"s1", "s4"}
    assert all(m is False for _, m in out[2:])


def test_no_signal_is_random_but_stable_for_the_day():
    series = [sdto(i, f"Zzz{'q' * i}") for i in range(1, 30)]
    books = [bdto(1, "Dragon Tales")]
    day = date(2026, 12, 1)
    a = run(FakeServer(series, books), SeriesMetaCache(), ["b1"], limit=8, today=day)
    b = run(FakeServer(series, books), SeriesMetaCache(), ["b1"], limit=8, today=day)
    c = run(FakeServer(series, books), SeriesMetaCache(), ["b1"], limit=8, today=date(2026, 12, 2))
    assert len(a) == 8 and all(m is False for _, m in a)
    assert [s.id for s, _ in a] == [s.id for s, _ in b]
    assert [s.id for s, _ in a] != [s.id for s, _ in c]


def test_source_excluded_oneshot_and_hidden_never_offered_and_empty_is_empty():
    series = [SRC, sdto(1, "Gone", deleted=True), sdto(2, "One", oneshot=True), sdto(3, "Hidden")]
    out = run(FakeServer(series, []), SeriesMetaCache(), [], exclude={"s3"})
    assert out == []


def test_recent_choice_lifts_a_series():
    series = [sdto(1, "Aaa"), sdto(2, "Bbb")]
    books = [bdto(1, "Qqq")]
    # recent alone scores 0.05 (< threshold), so it only orders ties; folder + recent passes
    series = [sdto(1, "Aaa", path="/lib/Aaa"), sdto(2, "Bbb", path="/lib/Bbb")]
    out = run(FakeServer(series, books), SeriesMetaCache(), ["b1"], limit=1, recent={"s2"})
    assert [(s.id, m) for s, m in out] == [("s2", True)]


def test_call_budget_with_500_series_and_zero_list_calls_on_cache_hit():
    series = [sdto(i, f"Series {i}") for i in range(1, 600)]
    server = FakeServer(series, [bdto(1, "Series 7 vol 1")])
    cache = SeriesMetaCache()
    out = run(server, cache, ["b1"])
    assert server.calls <= 6 and len(out) == 30
    first = server.calls
    run(server, cache, ["b1"])
    assert (
        server.calls - first == 1
    )  # only the picked books' list; no list page, no per-series call
    run(server, cache, [])
    assert server.calls - first == 1  # nothing picked: 0 calls
    assert LIST_PAGE * 5 == 500


def test_cache_refreshes_after_ttl():
    now = [0.0]
    server = FakeServer([sdto(1, "A")], [])
    cache = SeriesMetaCache(ttl_s=10, clock=lambda: now[0])
    cache.get(cast(BookServer, server), "L1")
    cache.get(cast(BookServer, server), "L1")
    assert server.calls == 1
    now[0] = 11
    cache.get(cast(BookServer, server), "L1")
    assert server.calls == 2


def test_series_dto_creators_present_and_absent():
    row = stump_mock.series()
    row["metadata"] = {"title": "T", "writers": ["Jane Doe"], "publisher": " Acme "}
    assert series_dto(row).creators == ["Jane Doe", "Acme"]
    row["metadata"] = {"title": "T"}
    assert series_dto(row).creators == []


def test_route_suggests_for_empty_q_and_q_skips_ranking(tmp_path):
    c, lib, *_, m = client(tmp_path)
    m.add_series("s5", lib / "Other", "Dragon Tales")
    url = "/api/library/stump/series/s1/move-targets"
    r = c.get(url, params={"book_ids": "B1"}).json()
    assert r["suggested"] is True and all(not x["matched"] or x["id"] for x in r["series"])
    assert {x["id"] for x in r["series"]} == {"s5", "s2"}
    r = c.get(url, params={"q": "dragon", "book_ids": "B1"}).json()
    assert r["suggested"] is False and [x["id"] for x in r["series"]] == ["s5"]


def test_commit_writes_move_recent_for_series_destination_only(tmp_path):
    c, *_ = client(tmp_path)
    state: Any = app_state(c)
    assert remove(c, ["B1"], {"kind": "oneshot"}).status_code == 200
    assert recent_ids(state.settings.db_path) == set()
    assert remove(c, ["B2"], {"kind": "series", "series_id": "s2"}).status_code == 200
    assert recent_ids(state.settings.db_path) == {"s2"}
    conn = connect(state.settings.db_path)
    try:
        conn.execute("UPDATE move_recent SET chosen_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
    finally:
        conn.close()
    assert recent_ids(state.settings.db_path) == set()
