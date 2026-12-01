"""Remove books from a local Stump series: move the file, let a rescan find it, keep the data.

Stump has no move API, so Pearlie moves the file on disk (same library, never overwrites) and
the debounced scan of `StumpTrash` makes Stump list it under a new id. Pearlie keeps title,
summary, tags and read progress in `book_moves` and writes them back after the scan (finish).
Undo moves the file back the same way. The trash and the move share ONE lock per library and
ONE scan timer (`StumpTrash.queue_many`).
"""

from __future__ import annotations

import json
import logging
import os
import posixpath
import shutil
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from app.bookserver.base import BookDTO, BookServerError, LibraryDTO, SeriesDTO
from app.db import connect
from app.library.stump_trash import (
    check_under_library,
    drop_walks,
    library_lock,
    metadata_patch,
    relink_saved,
    remove_empty_series_dir,
    to_local,
    to_server,
    wait_found,
)
from app.library.trash import TrashError
from app.targets.placement import oneshots_dir_of

if TYPE_CHECKING:
    from app.library.stump_trash import StumpTrash

logger = logging.getLogger("pearlie")

MAX_BOOKS = 50
MAX_SUFFIX = 99
KEEP_DAYS = 7
ACTIVE = ("moving", "moved", "undoing")


class MoveError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def oneshots_server_path(lib: LibraryDTO) -> str | None:
    """The Oneshots folder of a library as the server sees it, or None when not set."""
    name = oneshots_dir_of([lib], lib.root).name
    return posixpath.join(lib.root.replace("\\", "/").rstrip("/"), name) if name else None


def is_oneshots_series(series: SeriesDTO, libs: list[LibraryDTO]) -> bool:
    if series.oneshot:
        return True
    lib = next((x for x in libs if x.id == series.library_id), None)
    one = oneshots_server_path(lib) if lib else None
    return bool(one) and posixpath.normpath(series.path.replace("\\", "/")) == one


def _suffixed(path: Path, n: int) -> Path:
    return path.with_name(f"{path.stem} ({n}){path.suffix}")


def _free_name(path: Path) -> Path | None:
    if not path.exists():
        return path
    for n in range(2, MAX_SUFFIX + 2):
        cand = _suffixed(path, n)
        if not cand.exists():
            return cand
    return None


def _move_file(old: Path, new: Path) -> None:
    try:
        os.replace(old, new)
    except OSError:
        shutil.move(str(old), str(new))  # another filesystem


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _loads(raw: str | None) -> dict:
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


class StumpMover:
    def __init__(self, trash: StumpTrash) -> None:
        self._t = trash
        self._s = trash.settings
        self._c = trash.server

    # -- rows -----------------------------------------------------------------

    def _rows(self, where: str, args: tuple = ()) -> list[dict]:
        conn = connect(self._s.db_path)
        try:
            return [dict(r) for r in conn.execute(f"SELECT * FROM book_moves WHERE {where}", args)]
        finally:
            conn.close()

    def _write(self, sql: str, args: tuple) -> None:
        conn = connect(self._s.db_path)
        try:
            conn.execute(sql, args)
            conn.commit()
        finally:
            conn.close()
        self._t.store.forget_owned()

    def _set(self, row_id: str, state: str, **cols: str) -> None:
        sets = ", ".join(["state = ?", *[f"{k} = ?" for k in cols]])
        self._write(f"UPDATE book_moves SET {sets} WHERE id = ?", (state, *cols.values(), row_id))

    def _set_meta(self, row_id: str, meta: dict) -> None:
        self._write("UPDATE book_moves SET meta = ? WHERE id = ?", (json.dumps(meta), row_id))

    def _insert(self, row: dict) -> None:
        self._write(
            "INSERT INTO book_moves (id, group_id, target, library_id, old_id, old_path, "
            "new_path, old_series_id, meta, state, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                row["id"],
                row["group_id"],
                row["target"],
                row["library_id"],
                row["old_id"],
                row["old_path"],
                row["new_path"],
                row["old_series_id"],
                json.dumps(row["meta"]),
                "moving",
                _now(),
            ),
        )

    def _record_recent(self, series_id: str) -> None:
        self._write(
            "INSERT INTO move_recent (series_id, chosen_at) VALUES (?, ?) "
            "ON CONFLICT(series_id) DO UPDATE SET chosen_at = excluded.chosen_at",
            (series_id, _now()),
        )

    def prune(self) -> None:
        cut = (datetime.now(UTC) - timedelta(days=KEEP_DAYS)).isoformat()
        self._write(
            "DELETE FROM book_moves WHERE created_at < ? "
            "AND state NOT IN ('moving','moved','undoing')",
            (cut,),
        )

    # -- forward --------------------------------------------------------------

    def remove_books(self, series_id: str, book_ids: list[str], to: dict) -> dict:
        ids = list(dict.fromkeys(book_ids))
        kind = to.get("kind")
        if not 1 <= len(ids) <= MAX_BOOKS or kind not in ("oneshot", "series"):
            raise MoveError(422, "invalid", "Bad book list or destination")
        try:
            libs = self._c.list_libraries()  # Stump down: nothing moves
            source = self._c.get_series(series_id)
            dest_series = None
            if kind == "series":
                dest_series = self._c.get_series(str(to.get("series_id") or ""))
        except BookServerError:
            raise MoveError(502, "upstream_error", "Stump did not answer") from None
        if dest_series is not None and (
            dest_series.id == source.id
            or dest_series.library_id != source.library_id
            or is_oneshots_series(dest_series, libs)
        ):
            raise MoveError(422, "invalid", "Bad destination series")
        lib = next((x for x in libs if x.id == source.library_id), None)
        lock = library_lock(source.library_id)
        if not lock.acquire(blocking=False):
            raise MoveError(409, "move_busy", "Another move is running")
        try:
            return self._forward(source, ids, to, dest_series, lib)
        finally:
            lock.release()

    def _forward(
        self,
        source: SeriesDTO,
        ids: list[str],
        to: dict,
        dest_series: SeriesDTO | None,
        lib: LibraryDTO | None,
    ) -> dict:
        group = uuid.uuid4().hex
        s, c = self._s, self._c
        dest_server = (
            dest_series.path if dest_series else (oneshots_server_path(lib) if lib else None)
        )
        dest_local = to_local(s, dest_server) if dest_server else None
        dest_err = "oneshots_not_set" if dest_local is None else None
        if dest_local is not None:
            try:
                check_under_library(s, c, self._t.store.dir, dest_local)
                if not dest_series:
                    dest_local.mkdir(parents=True, exist_ok=True)
            except (TrashError, OSError):
                dest_err = "path_outside_library"
        target = dest_series.id if dest_series else "oneshot"
        moved: list[dict] = []
        failed: list[dict] = []
        rows: list[dict] = []
        for bid in ids:
            code = dest_err or self._one(source, bid, target, group, dest_local, rows)
            if code:
                failed.append({"book_id": bid, "code": code})
        new_series = dest_series.id if dest_series else ""
        for row in rows:
            moved.append(
                {
                    "book_id": row["old_id"],
                    "new_series_id": new_series,
                    "title": row["meta"]["title"],
                }
            )
        emptied = False
        if rows:
            if dest_series:
                self._record_recent(dest_series.id)
            drop_walks(c)
            src_local = to_local(s, source.path)
            remove_empty_series_dir(s, c, src_local, src_local)
            emptied = not src_local.exists()
            for row in rows:
                row["meta"]["series_emptied"] = emptied
                self._set_meta(row["id"], row["meta"])
                self._set(row["id"], "moved")
            items = {("book", r["old_id"]) for r in rows}
            if emptied:
                items.add(("series", source.id))
            self._t.queue_many(source.library_id, items, lambda g=group: self.finish(g))
        return {"group": group, "moved": moved, "failed": failed, "series_emptied": emptied}

    def _one(
        self,
        source: SeriesDTO,
        bid: str,
        target: str,
        group: str,
        dest_local: Path | None,
        rows: list[dict],
    ) -> str | None:
        s = self._s
        try:
            book = self._c.get_book(bid)
        except BookServerError as e:
            return "not_in_series" if e.status == 404 else "upstream_error"
        if (
            book.deleted
            or book.series_id != source.id
            or self._t.store.active_for_entity(self._c.kind, bid)
        ):
            return "not_in_series"
        old = to_local(s, book.path)
        try:
            check_under_library(s, self._c, self._t.store.dir, old)
        except TrashError:
            return "path_outside_library"
        if not old.is_file() or dest_local is None:
            return "file_missing"
        new = _free_name(dest_local / old.name)  # basename only: no path trick
        if new is None:
            return "exists"
        meta: dict = {
            "title": book.title,
            "summary": book.summary,
            "tags": sorted(book.tags),
            "series_emptied": False,
        }
        if book.read_page is not None:
            meta["progress"] = {"page": book.read_page, "completed": book.read_done}
        row = {
            "id": uuid.uuid4().hex,
            "group_id": group,
            "target": target,
            "library_id": source.library_id,
            "old_id": bid,
            "old_path": book.path,
            "new_path": to_server(s, new),
            "old_series_id": source.id,
            "meta": meta,
        }
        self._insert(row)
        try:
            _move_file(old, new)
        except OSError:
            self._set(row["id"], "failed")
            return "upstream_error"
        rows.append(row)
        return None

    # -- finish (after the scan) ----------------------------------------------

    def finish(self, group: str) -> None:
        t = self._t
        for row in self._rows("group_id = ? AND state = 'moved'", (group,)):
            meta = _loads(row["meta"])
            meta["scanned"] = True
            self._set_meta(row["id"], meta)
            try:
                dto = wait_found(
                    self._c,
                    "books",
                    row["old_id"],
                    row["library_id"],
                    row["new_path"],
                    posixpath.basename(row["new_path"]),
                    t.restore_timeout_s,
                    t.poll_s,
                )
                self._apply(meta, dto, row["old_id"])
            except (RuntimeError, BookServerError):
                logger.warning("series move finish waits for the next start: not indexed")
                continue
            self._set(row["id"], "done", new_id=dto.id)

    def _apply(self, meta: dict, dto: BookDTO | SeriesDTO, old_id: str) -> None:
        patch = metadata_patch(meta, dto)
        if patch is not None:
            self._c.set_metadata("books", dto.id, patch)
        p = meta.get("progress")
        if p and p.get("page"):
            self._c.set_progress(dto.id, int(p["page"]), bool(p.get("completed")))
        relink_saved(self._s, self._c.kind, old_id, dto.id)

    # -- undo -----------------------------------------------------------------

    def undo(self, group: str) -> dict:
        rows = self._rows("group_id = ? AND state IN ('moved','done','undoing')", (group,))
        if not rows:
            raise MoveError(404, "not_found", "Move not found or expired")
        lock = library_lock(rows[0]["library_id"])
        if not lock.acquire(blocking=False):
            raise MoveError(409, "move_busy", "Another move is running")
        try:
            return self._undo_rows(rows)
        finally:
            lock.release()

    def _undo_rows(self, rows: list[dict]) -> dict:
        s, c, t = self._s, self._c, self._t
        restored: list[dict] = []
        failed: list[dict] = []
        todo: list[tuple[dict, dict]] = []
        try:
            c.list_libraries()
        except BookServerError:
            return {
                "restored": [],
                "failed": [{"book_id": r["old_id"], "code": "upstream_error"} for r in rows],
            }
        for row in rows:
            meta = _loads(row["meta"])
            prev = row["state"]
            meta.setdefault("prev", prev if prev != "undoing" else "moved")
            self._set_meta(row["id"], meta)
            self._set(row["id"], "undoing")
            code = self._back(row, meta)
            if code:
                self._set(row["id"], meta["prev"])
                failed.append({"book_id": row["old_id"], "code": code})
            else:
                todo.append((row, meta))
        if todo:
            drop_walks(c)
            lib_id = todo[0][0]["library_id"]
            try:
                t.cancel_pending(lib_id, {r["old_id"] for r, _m in todo})
                c.scan_library(lib_id)
            except BookServerError:
                pass
        for row, meta in todo:
            try:
                dto = wait_found(
                    c,
                    "books",
                    row["old_id"],
                    row["library_id"],
                    row["old_path"],
                    posixpath.basename(row["old_path"]),
                    t.restore_timeout_s,
                    t.poll_s,
                )
                self._apply(meta, dto, row["new_id"] or row["old_id"])
                relink_saved(s, c.kind, row["old_id"], dto.id)
            except (RuntimeError, BookServerError):
                self._set(row["id"], meta["prev"])
                failed.append({"book_id": row["old_id"], "code": "upstream_error"})
                continue
            self._set(row["id"], "undone")
            restored.append({"book_id": row["old_id"], "series_id": row["old_series_id"]})
        return {"restored": restored, "failed": failed}

    def _back(self, row: dict, meta: dict) -> str | None:
        """Move the file back to its old folder; None on success (or already back)."""
        s = self._s
        new, old = to_local(s, row["new_path"]), to_local(s, row["old_path"])
        if not new.is_file():
            return None if old.is_file() else "file_missing"
        if row["state"] == "done" and row["new_id"]:
            try:  # keep tags and progress changed after the move
                cur = self._c.get_book(row["new_id"])
                meta.update(title=cur.title, summary=cur.summary, tags=sorted(cur.tags))
                meta.pop("progress", None)
                if cur.read_page is not None:
                    meta["progress"] = {"page": cur.read_page, "completed": cur.read_done}
                self._set_meta(row["id"], meta)
            except BookServerError:
                pass
        try:
            check_under_library(s, self._c, self._t.store.dir, old.parent)
            old.parent.mkdir(parents=True, exist_ok=True)
        except (TrashError, OSError):
            return "upstream_error"
        target = _free_name(old)
        if target is None:
            return "path_taken"
        try:
            _move_file(new, target)
        except OSError:
            return "upstream_error"
        if target != old:
            self._set(row["id"], "undoing", old_path=to_server(s, target))
            row["old_path"] = to_server(s, target)
        return None

    # -- start-up repair --------------------------------------------------------

    def repair(self) -> None:
        s = self._s
        self.prune()
        for row in self._rows("state = 'moving'"):
            new, old = to_local(s, row["new_path"]), to_local(s, row["old_path"])
            if new.is_file() and not old.is_file():
                self._set(row["id"], "moved")
            elif old.is_file():
                self._write("DELETE FROM book_moves WHERE id = ?", (row["id"],))
        groups: dict[str, str] = {
            r["group_id"]: r["library_id"] for r in self._rows("state = 'moved'")
        }
        for group, lib in groups.items():
            ids = {("book", r["old_id"]) for r in self._rows("group_id = ?", (group,))}
            self._t.queue_many(lib, ids, lambda g=group: self.finish(g))
        undoing = self._rows("state = 'undoing'")
        if undoing:
            threading.Thread(target=self._undo_rows, args=(undoing,), daemon=True).start()
