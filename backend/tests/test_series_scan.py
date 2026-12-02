"""D-61 G3: the library scan, the suggestion store and its routes (fake BookServer)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.bookserver.base import BookDTO, LibraryDTO, SeriesDTO
from app.db import init_db
from app.library import series_scan, series_suggest
from tests.fake_book_server import FakeBookServer

ROOT = "/lib/nh"
NIT = "[signo mandara] Nitchoku wa Micro Bikini de"
NIC = "[signo mandara] Nicchoku wa Micro Bikini de"


class Counting(FakeBookServer):
    """A FakeBookServer that counts the calls the scan makes."""

    def __init__(self, *a, **kw) -> None:
        super().__init__(*a, **kw)
        self.calls = 0

    def list_libraries(self):
        self.calls += 1
        return super().list_libraries()

    def list_series(self, *a, **kw):
        self.calls += 1
        return super().list_series(*a, **kw)

    def series_books(self, series_id):
        self.calls += 1
        return super().series_books(series_id)


def _series(sid: str, folder: str, count: int, *, oneshot: bool = False) -> SeriesDTO:
    return SeriesDTO(
        sid, "L1", folder, folder, f"{ROOT}/{folder}", "2026-01-01", book_count=count,
        oneshot=oneshot,
    )  # fmt: skip


def _book(bid: str, sid: str, title: str, folder: str) -> BookDTO:
    return BookDTO(bid, "L1", sid, title, title, f"{ROOT}/{folder}/{bid}.cbz", "2026-01-01",
                   page_count=30)  # fmt: skip


def library(extra_series=(), extra_books=()) -> Counting:
    libs = [LibraryDTO("L1", "nh", ROOT, f"{ROOT}/_oneshots")]
    series = [
        _series("s1", "_oneshots", 1, oneshot=True),
        _series("s2", NIC, 1),
        _series("s3", NIT, 2),
        _series("s9", "[Other] Big", 8),
        *extra_series,
    ]
    books = [
        _book("o1", "s1", f"{NIT} (Original) [English]", "_oneshots"),
        _book("b3", "s2", f"{NIC} 3 (Original) [English]", NIC),
        _book("b1", "s3", f"{NIT} 1 (Original) [English]", NIT),
        _book("b2", "s3", f"{NIT} 2 (Original) [English]", NIT),
        *extra_books,
    ]
    return Counting(libs, series, books)


@pytest.fixture
def db(tmp_path) -> Path:
    path = tmp_path / "p.db"
    init_db(path)
    return path


def scan(server, db: Path, owned=frozenset()):
    found, partial = series_scan.Scanner(server, db, set(owned)).run()
    series_scan.store(db, found, partial)
    return found, partial


def test_scan_finds_merge_and_oneshot_move_within_budget(db):
    srv = library()
    found, partial = scan(srv, db)
    assert not partial
    assert srv.calls <= 60
    kinds = {(f.kind, f.book_id, f.target.dto.id) for f in found}
    assert ("merge_series", "s2", "s3") in kinds
    assert ("move_book", "o1", "s3") in kinds
    rows = series_suggest.suggestion_rows(db, "pending")
    assert len(rows) == 2


def test_second_scan_keeps_rows_without_duplicates(db):
    scan(library(), db)
    first = {r["id"] for r in series_suggest.suggestion_rows(db, "pending")}
    scan(library(), db)
    second = {r["id"] for r in series_suggest.suggestion_rows(db, "pending")}
    assert first == second


def test_reject_persists_across_second_scan_and_restore(db):
    scan(library(), db)
    row = next(r for r in series_suggest.suggestion_rows(db, "pending") if r["book_id"] == "o1")
    series_scan.reject(db, row["id"])
    scan(library(), db)
    assert [r["book_id"] for r in series_suggest.suggestion_rows(db, "pending")] == ["s2"]
    assert [r["id"] for r in series_suggest.suggestion_rows(db, "rejected")] == [row["id"]]
    series_scan.restore(db, row["id"])
    assert len(series_suggest.suggestion_rows(db, "pending")) == 2


def test_gone_book_makes_row_stale_on_next_scan(db):
    scan(library(), db)
    srv = library()
    del srv.books["o1"]
    scan(srv, db)
    assert [r["book_id"] for r in series_suggest.suggestion_rows(db, "pending")] == ["s2"]


def test_tie_rule_exact_root_stays_target(db):
    # two one-book series, the second one is the exact root of its book
    srv = library(
        extra_series=[_series("s5", NIT + " X", 1)],
        extra_books=[_book("b5", "s5", f"{NIT} X 1 (Original)", NIT + " X")],
    )
    found, _ = scan(srv, db)
    merges = [f for f in found if f.kind == "merge_series"]
    assert len({f.book_id for f in merges}) == len(merges)
    for f in merges:
        assert f.target.dto.id not in {m.book_id for m in merges}


def test_busy_book_is_skipped(db):
    conn = series_scan.connect(db)
    conn.execute(
        "INSERT INTO book_moves (id, group_id, target, old_id, old_path, new_path, state, "
        "created_at) VALUES ('m1', 'g1', 'series', 'o1', 'a', 'b', 'moving', 'now')"
    )
    conn.commit()
    conn.close()
    found, _ = scan(library(), db)
    assert all(f.book_id != "o1" for f in found)


def test_cap_gives_partial(db):
    found, partial = series_scan.Scanner(library(), db, set(), cap=4).run()
    assert partial


# -- routes and accept (real mover, mocked Stump) ------------------------------------------


def _insert(c, book_id="B1", kind="series", target="s2", src="s1", state="pending") -> int:
    from tests.test_stump_move import app_state

    conn = series_scan.connect(app_state(c).settings.db_path)
    meta = {"source_series_id": src, "books": [{"id": book_id, "title": "T"}]}
    cur = conn.execute(
        "INSERT INTO series_suggestions (target_kind, book_id, target_id, score, verdict, "
        "signals_json, book_key, target_folder, state) VALUES (?,?,?,?,?,?,?,?,?)",
        (kind, book_id, target, 0.9, "SURE", json.dumps(meta), f"k{book_id}", "Series B", state),
    )
    conn.commit()
    sid = cur.lastrowid
    conn.close()
    assert sid is not None
    return sid


def test_accept_moves_with_mover_then_undo_reopens(tmp_path):
    from tests.test_stump_move import client, state_of
    from tests.test_trash_stump import wait_for

    c, _, a, b, _ = client(tmp_path)
    sid = _insert(c)
    r = c.post(f"/api/library/stump/suggestions/{sid}/accept")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["left"] == 0 and (b / "one.cbz").is_file() and not (a / "one.cbz").exists()
    assert wait_for(lambda: state_of(c) == "done")
    assert (
        c.get("/api/library/stump/suggestions", params={"state": "pending"}).json()["items"] == []
    )
    assert c.post(f"/api/library/stump/moves/{body['group']}/undo").status_code == 200
    items = c.get("/api/library/stump/suggestions").json()["items"]
    assert [i["id"] for i in items] == [sid]


def test_accept_stale_when_book_is_gone(tmp_path):
    from tests.test_stump_move import client

    c, *_ = client(tmp_path)
    sid = _insert(c, book_id="B99")
    r = c.post(f"/api/library/stump/suggestions/{sid}/accept")
    assert r.status_code == 409 and r.json()["code"] == "stale"
    stale = c.get("/api/library/stump/suggestions", params={"state": "stale"}).json()["items"]
    assert [i["id"] for i in stale] == [sid]


def test_accept_unknown_is_404_and_accept_twice_is_409(tmp_path):
    from tests.test_stump_move import client

    c, *_ = client(tmp_path)
    assert c.post("/api/library/stump/suggestions/999/accept").status_code == 404
    sid = _insert(c)
    assert c.post(f"/api/library/stump/suggestions/{sid}/accept").status_code == 200
    assert c.post(f"/api/library/stump/suggestions/{sid}/accept").status_code == 409


def test_reject_and_restore_routes(tmp_path):
    from tests.test_stump_move import client

    c, *_ = client(tmp_path)
    sid = _insert(c)
    assert c.post(f"/api/library/stump/suggestions/{sid}/reject").status_code == 204
    out = c.get("/api/library/stump/suggestions").json()
    assert out["items"] == [] and out["rejected_count"] == 1
    assert c.post(f"/api/library/stump/suggestions/{sid}/reject").status_code == 404
    assert c.post(f"/api/library/stump/suggestions/{sid}/restore").status_code == 204
    assert len(c.get("/api/library/stump/suggestions").json()["items"]) == 1


def test_accept_over_limit_leaves_row_pending(tmp_path, monkeypatch):
    from tests.test_stump_move import client

    monkeypatch.setattr(series_scan, "MAX_BOOKS", 1)
    c, *_ = client(tmp_path)
    sid = _insert(c, book_id="s1", kind="merge_series")
    r = c.post(f"/api/library/stump/suggestions/{sid}/accept")
    assert r.status_code == 200, r.text
    assert r.json()["left"] == 1
    items = c.get("/api/library/stump/suggestions").json()["items"]
    assert [(i["id"], i["left"]) for i in items] == [(sid, 1)]


def test_scan_route_busy_and_list(tmp_path):
    from tests.test_stump_move import app_state, client

    c, *_ = client(tmp_path)
    scan_obj = series_scan.SeriesScan(app_state(c).settings.db_path)
    scan_obj._info["state"] = "running"
    app_state(c).series_scan = scan_obj
    r = c.post("/api/library/stump/suggestions/scan")
    assert r.status_code == 409 and r.json()["code"] == "scan_busy"
    assert c.get("/api/library/stump/suggestions").json()["scan"]["state"] == "running"


def test_scan_state_running_at_start_becomes_error(db):
    first = series_scan.SeriesScan(db)
    first._set(state="running")
    assert series_scan.SeriesScan(db).info()["state"] == "error"


def test_scan_runs_in_foreground_and_stores(db):
    s = series_scan.SeriesScan(db)
    assert s.start(library(), lambda: set(), background=False)
    assert s.info()["state"] == "done"
    assert len(series_suggest.suggestion_rows(db, "pending")) == 2


def test_fixture_mode_routes(client):
    out = client.get("/api/library/stump/suggestions")
    assert out.status_code == 200
    items = out.json()["items"]
    assert items
    sid = items[0]["id"]
    assert client.post("/api/library/stump/suggestions/scan").status_code == 202
    assert client.post(f"/api/library/stump/suggestions/{sid}/reject").status_code == 204
    assert client.post(f"/api/library/stump/suggestions/{sid}/restore").status_code == 204
    assert client.post(f"/api/library/stump/suggestions/{sid}/accept").status_code == 200
