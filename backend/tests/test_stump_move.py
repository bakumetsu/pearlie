"""Remove books from a Stump series: real files in tmp_path, mocked Stump GraphQL."""

import json
from pathlib import Path
from typing import Any, cast

from app.db import connect
from app.library.stump_trash import library_lock
from tests import stump_mock
from tests.test_trash_stump import FsStump, make, wait_for


class MovStump(FsStump):
    """FsStump whose scan files each book under the series of its folder and counts books."""

    def _scan(self) -> None:
        super()._scan()
        for b in self.books:
            parent = Path(b["path"]).parent.as_posix()
            sid = next((s["id"] for s in self.series if s["path"] == parent), None)
            if sid:
                b["seriesId"] = sid
        self.recount()

    def recount(self) -> None:
        for s in self.series:
            s["mediaCount"] = sum(
                1 for b in self.books if b["seriesId"] == s["id"] and b["status"] != "MISSING"
            )

    def add_series(self, sid: str, folder: Path, name: str) -> None:
        row = stump_mock.series()
        row.update(id=sid, name=name, path=folder.as_posix(), mediaCount=0)
        row["metadata"] = {"title": name, "summary": "", "links": []}
        self.series.append(row)


def setup(tmp_path):
    lib = tmp_path / "lib"
    a, b = lib / "Series A", lib / "Series B"
    a.mkdir(parents=True)
    b.mkdir()
    f1, f2, f3 = a / "one.cbz", a / "two.cbz", b / "three.cbz"
    for i, f in enumerate((f1, f2, f3), 1):
        f.write_bytes(str(i).encode())
    m = MovStump(lib, a)
    m.add_series("s2", b, "Series B")
    m.add_file(1, f1, progress={"page": 4})
    m.add_file(2, f2)
    m.add_file(3, f3)
    m.books[2]["seriesId"] = "s2"
    m.recount()
    return lib, a, b, m


def app_state(c) -> Any:
    return cast(Any, c.app).state


def client(tmp_path, wait: float = 0.0):
    lib, a, b, m = setup(tmp_path)
    return make(tmp_path, m, wait=wait), lib, a, b, m


def rows(c) -> list[dict]:
    state: Any = app_state(c)
    conn = connect(state.settings.db_path)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM book_moves ORDER BY created_at")]
    finally:
        conn.close()


def state_of(c, i: int = 0) -> str:
    return rows(c)[i]["state"]


def remove(c, ids, to, series="s1"):
    return c.post(
        f"/api/library/stump/series/{series}/remove-books", json={"book_ids": ids, "to": to}
    )


def test_move_to_oneshot_moves_file_and_finishes(tmp_path):
    c, lib, a, _, m = client(tmp_path)
    state: Any = app_state(c)
    conn = connect(state.settings.db_path)
    conn.execute(
        "INSERT INTO saved_items (target, library_id, source, post_id, md5) "
        "VALUES ('stump', 'B1', 'x', '1', 'm')"
    )
    conn.commit()
    conn.close()
    r = remove(c, ["B1"], {"kind": "oneshot"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [x["book_id"] for x in body["moved"]] == ["B1"] and body["failed"] == []
    assert body["series_emptied"] is False
    assert not (a / "one.cbz").exists() and (lib / "oneshots" / "one.cbz").is_file()
    assert wait_for(lambda: state_of(c) == "done")
    new = next(b for b in m.books if b["path"].endswith("oneshots/one.cbz"))
    assert c.get(f"/api/library/books/{new['id']}").json()["title"] == "Book 1"
    conn = connect(state.settings.db_path)
    ids = [r["library_id"] for r in conn.execute("SELECT library_id FROM saved_items")]
    conn.close()
    assert ids == [new["id"]]


def test_move_to_series_suffixes_a_name_collision(tmp_path):
    c, _, a, b, _ = client(tmp_path)
    (b / "one.cbz").write_bytes(b"other")
    r = remove(c, ["B1"], {"kind": "series", "series_id": "s2"})
    assert r.status_code == 200 and r.json()["moved"][0]["new_series_id"] == "s2"
    assert (b / "one.cbz").read_bytes() == b"other"
    assert (b / "one (2).cbz").read_bytes() == b"1"
    assert not (a / "one.cbz").exists()


def test_all_books_remove_the_series_folder(tmp_path):
    c, lib, a, _, _ = client(tmp_path)
    r = remove(c, ["B1", "B2"], {"kind": "oneshot"})
    assert r.status_code == 200 and r.json()["series_emptied"] is True
    assert not a.exists() and len(list((lib / "oneshots").iterdir())) == 2


def test_undo_restores_path_meta_progress_and_saved_items(tmp_path):
    c, _, a, _, m = client(tmp_path)
    state: Any = app_state(c)
    group = remove(c, ["B1"], {"kind": "oneshot"}).json()["group"]
    assert wait_for(lambda: state_of(c) == "done")
    conn = connect(state.settings.db_path)
    conn.execute(
        "INSERT INTO saved_items (target, library_id, source, post_id, md5) "
        "VALUES ('stump', ?, 'x', '1', 'm')",
        (rows(c)[0]["new_id"],),
    )
    conn.commit()
    conn.close()
    r = c.post(f"/api/library/stump/moves/{group}/undo")
    assert r.status_code == 200, r.text
    assert r.json()["restored"] == [{"book_id": "B1", "series_id": "s1"}]
    assert (a / "one.cbz").is_file()
    assert state_of(c) == "undone"
    back = next(b for b in m.books if b["path"] == (a / "one.cbz").as_posix())
    assert back["status"] == "READY"
    conn = connect(state.settings.db_path)
    ids = [r["library_id"] for r in conn.execute("SELECT library_id FROM saved_items")]
    conn.close()
    assert ids == [back["id"]]


def test_undo_unknown_group_is_404(tmp_path):
    c, *_ = client(tmp_path)
    assert c.post("/api/library/stump/moves/nope/undo").status_code == 404


def test_undo_keeps_tags_changed_after_the_move(tmp_path):
    c, _, _, _, m = client(tmp_path)
    group = remove(c, ["B1"], {"kind": "oneshot"}).json()["group"]
    assert wait_for(lambda: state_of(c) == "done")
    new_id = rows(c)[0]["new_id"]
    next(b for b in m.books if b["id"] == new_id)["tags"] = [{"name": "fresh"}]
    assert c.post(f"/api/library/stump/moves/{group}/undo").status_code == 200
    assert json.loads(rows(c)[0]["meta"])["tags"] == ["fresh"]


def test_destination_outside_library_is_rejected(tmp_path):
    c, _, a, _, m = client(tmp_path)
    out = tmp_path / "outside"
    out.mkdir()
    m.add_series("s3", out, "Out")
    r = remove(c, ["B1"], {"kind": "series", "series_id": "s3"})
    assert r.status_code == 200 and r.json()["moved"] == []
    assert r.json()["failed"] == [{"book_id": "B1", "code": "path_outside_library"}]
    assert (a / "one.cbz").is_file() and rows(c) == []


def test_all_failed_batch_is_200_with_empty_moved(tmp_path):
    c, *_ = client(tmp_path)
    r = remove(c, ["B3"], {"kind": "oneshot"})  # B3 lives in s2
    assert r.status_code == 200
    assert r.json()["moved"] == [] and r.json()["failed"][0]["code"] == "not_in_series"


def test_busy_library_answers_409(tmp_path):
    c, *_ = client(tmp_path)
    lock = library_lock("L1")
    assert lock.acquire(blocking=False)
    try:
        r = remove(c, ["B1"], {"kind": "oneshot"})
    finally:
        lock.release()
    assert r.status_code == 409 and r.json()["code"] == "move_busy"


def test_bad_destination_is_422(tmp_path):
    c, *_ = client(tmp_path)
    assert remove(c, ["B1"], {"kind": "series"}).status_code == 422
    assert remove(c, ["B1"], {"kind": "series", "series_id": "s1"}).status_code == 422


def test_counts_change_at_once_and_return_after_undo(tmp_path):
    c, _, _, _, _ = client(tmp_path, wait=1000.0)  # the scan never runs in this test
    assert c.get("/api/library/series/s1").json()["book_count"] == 2
    group = remove(c, ["B1"], {"kind": "series", "series_id": "s2"}).json()["group"]
    s1, s2 = (c.get(f"/api/library/series/{i}").json() for i in ("s1", "s2"))
    assert (s1["book_count"], s2["book_count"]) == (1, 2)
    assert s1["pending_moves"] == 1 and [b["id"] for b in s1["books"]] == ["B2"]
    listed = {i["id"]: i["book_count"] for i in c.get("/api/library/stump/series").json()["items"]}
    assert listed["s1"] == 1 and listed["s2"] == 2
    assert c.post(f"/api/library/stump/moves/{group}/undo").status_code == 200
    s1 = c.get("/api/library/series/s1").json()
    assert s1["book_count"] == 2 and s1["pending_moves"] == 0


def test_trash_adjusts_source_count_until_the_scan(tmp_path):
    c, *_ = client(tmp_path, wait=1000.0)
    assert c.delete("/api/library/books/B1").status_code == 200
    assert c.get("/api/library/series/s1").json()["book_count"] == 1
    state: Any = app_state(c)
    state.trash.scanned_ids.add("B1")  # the scan ran: Stump itself counts one less
    assert c.get("/api/library/series/s1").json()["book_count"] == 2  # mock still counts 2


def test_can_edit_is_false_for_oneshots_and_empty_series(tmp_path):
    c, lib, a, _, m = client(tmp_path)
    (lib / "oneshots").mkdir()
    m.add_series("s9", lib / "oneshots", "Oneshots")
    m.add_series("s8", lib / "Empty", "Empty")
    assert c.get("/api/library/series/s1").json()["can_edit"] is True
    assert c.get("/api/library/series/s9").json()["can_edit"] is False
    assert c.get("/api/library/series/s8").json()["can_edit"] is False


def test_move_targets_leave_out_the_source_and_filter_by_q(tmp_path):
    c, lib, _, _, m = client(tmp_path)
    m.add_series("s5", lib / "Other", "Dragon Tales")
    r = c.get("/api/library/stump/series/s1/move-targets").json()
    assert [s["id"] for s in r["series"]] == ["s5", "s2"] and r["suggested"] is False
    assert r["oneshots"]["available"] is True
    r = c.get("/api/library/stump/series/s1/move-targets", params={"q": "dragon"}).json()
    assert [s["id"] for s in r["series"]] == ["s5"]


def test_hidden_ids_cover_moved_undoing_and_emptied_series(tmp_path):
    c, *_ = client(tmp_path, wait=1000.0)
    state: Any = app_state(c)
    remove(c, ["B1", "B2"], {"kind": "oneshot"})
    owned = state.trash.stump_owned_ids()
    assert {"B1", "B2", "s1"} <= owned  # moved books and the emptied series
    conn = connect(state.settings.db_path)
    conn.execute("UPDATE book_moves SET state = 'undoing', new_id = 'N7' WHERE old_id = 'B1'")
    conn.commit()
    conn.close()
    state.trash.forget_owned()
    owned = state.trash.stump_owned_ids()
    assert "N7" in owned and "B1" not in owned  # the book lives at the new id mid-undo
    assert "s1" in owned  # the folder is being rebuilt


def test_repair_finishes_a_moving_row_whose_file_moved(tmp_path):
    c, lib, a, _, m = client(tmp_path)
    state: Any = app_state(c)
    dest = lib / "oneshots"
    dest.mkdir()
    (a / "one.cbz").rename(dest / "one.cbz")  # a crash right after the file move
    conn = connect(state.settings.db_path)
    conn.execute(
        "INSERT INTO book_moves (id, group_id, target, library_id, old_id, old_path, new_path, "
        "old_series_id, meta, state, created_at) VALUES ('r1','g1','oneshot','L1','B1',?,?,'s1',"
        "?,'moving','2026-12-01T00:00:00+00:00')",
        (
            (a / "one.cbz").as_posix(),
            (dest / "one.cbz").as_posix(),
            json.dumps({"title": "Book 1", "tags": ["x"], "series_emptied": False}),
        ),
    )
    conn.commit()
    conn.close()
    state.stump_trash.mover.repair()
    assert wait_for(lambda: state_of(c) == "done")


def test_repair_drops_a_moving_row_when_nothing_moved(tmp_path):
    c, _, a, _, _ = client(tmp_path)
    state: Any = app_state(c)
    conn = connect(state.settings.db_path)
    conn.execute(
        "INSERT INTO book_moves (id, group_id, target, library_id, old_id, old_path, new_path, "
        "old_series_id, meta, state, created_at) VALUES ('r1','g1','oneshot','L1','B1',?,?,'s1',"
        "'{}','moving','2026-12-01T00:00:00+00:00')",
        ((a / "one.cbz").as_posix(), (a.parent / "oneshots" / "one.cbz").as_posix()),
    )
    conn.commit()
    conn.close()
    state.stump_trash.mover.repair()
    assert rows(c) == []
