"""Library scan for split series (D-61 G3): read-only, user-started, suggestions only.

The scan reads Stump (series lists, the books of OneShots and of series with <= 3 books) and
decides with the series engine. It writes only Pearlie's own `series_suggestions` rows, and only
at the end. Accept moves files with the T-501 mover, so it has an Undo (rule 4).
"""

from __future__ import annotations

import json
import logging
import posixpath
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from app.bookserver.base import (
    SORT_CREATED_DESC,
    BookDTO,
    BookServer,
    BookServerError,
    LibraryDTO,
    SeriesDTO,
)
from app.db import connect
from app.library import series_suggest
from app.library.stump_move import ACTIVE, MAX_BOOKS, MoveError, is_oneshots_series
from app.targets.placement_name import parse_name
from app.targets.series_match import (
    V_SURE,
    BookFacts,
    Candidate,
    Match,
    book_facts,
    decide,
)

logger = logging.getLogger("pearlie.stump")

CALL_CAP = 60
LIST_PAGE = 100
LIST_PAGES = 5
FRAGMENT_MAX = 3  # series up to this size can be fragments (sources); bigger ones are targets
BLOCK = 4
STATE_KEY = "series_scan.state"


class SuggestError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class _Cap(Exception):
    """The call budget of one scan is used up."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class _Series:
    dto: SeriesDTO
    folder: str
    books: list[BookDTO] | None = None  # None: not fetched (a target only)


@dataclass
class Found:
    kind: str  # move_book | merge_series
    book_key: str
    book_id: str  # the book (move_book) or the source series (merge_series)
    source_series_id: str
    target: _Series
    verdict: str
    score: float
    reasons: list[str]
    signals: dict
    books: list[dict] = field(default_factory=list)


class _Budget:
    """Counts the BookServer calls of one scan; raises `_Cap` past the cap."""

    def __init__(self, server: BookServer, cap: int = CALL_CAP) -> None:
        self.server, self.cap, self.used = server, cap, 0

    def call[T](self, fn: Callable[..., T], *args: object) -> T:
        if self.used >= self.cap:
            raise _Cap
        self.used += 1
        return fn(*args)


def _tag_values(tags: list[str], prefix: str) -> list[str]:
    return [t.split(":", 1)[1].strip() for t in tags if t.lower().startswith(prefix)]


def _folder_of(dto: SeriesDTO) -> str:
    return posixpath.basename(dto.path.replace("\\", "/").rstrip("/")) or dto.name


def _book_facts(book: BookDTO, key: str) -> BookFacts:
    authors = list(book.authors) or list(parse_name(book.title).authors)
    return book_facts(
        book.title,
        authors=authors,
        parody=_tag_values(book.tags, "parody:"),
        characters=_tag_values(book.tags, "character:"),
        series_tag=any("multi-work series" in t.lower() for t in book.tags),
        page_count=book.page_count or None,
        key=key,
    )


def _reasons(m: Match) -> list[str]:
    out = ["same name" if m.a1 >= 1.0 else "similar name"]
    if m.signals.get("B") == 1.0:
        out.append("same circle")
    if m.signals.get("C"):
        out.append("same parody")
    out += [r for r in m.reasons if r not in out]
    return out


def _db_lookups(db_path: Path) -> tuple[dict[str, str], set[str]]:
    """Stump book id -> `source:post_id` of Pearlie's own saves; ids under a T-501 move."""
    conn = connect(db_path)
    try:
        saved = {
            r["library_id"]: f"{r['source']}:{r['post_id']}"
            for r in conn.execute(
                "SELECT library_id, source, post_id FROM saved_items "
                "WHERE target = 'stump' AND library_id IS NOT NULL"
            )
        }
        marks = ",".join("?" * len(ACTIVE))
        busy = {
            r["old_id"]
            for r in conn.execute(f"SELECT old_id FROM book_moves WHERE state IN ({marks})", ACTIVE)
        }
    finally:
        conn.close()
    return saved, busy


class Scanner:
    """One scan run. Pure of HTTP: *server* is a BookServer, results go to the db at the end."""

    def __init__(
        self,
        server: BookServer,
        db_path: Path,
        owned: set[str],
        progress: Callable[[int, int], None] = lambda _d, _t: None,
        cap: int = CALL_CAP,
    ) -> None:
        self.b = _Budget(server, cap)
        self.db_path = db_path
        self.owned = owned
        self.progress = progress
        self.partial = False

    # -- reading ----------------------------------------------------------------------

    def _read(self) -> tuple[list[LibraryDTO], list[_Series], list[_Series]]:
        """(libraries, series that are targets or sources, the Oneshots series)."""
        b = self.b
        libs = b.call(b.server.list_libraries)
        rows: list[SeriesDTO] = []
        for lib in libs:
            for page in range(1, LIST_PAGES + 1):
                reply = b.call(b.server.list_series, page, LIST_PAGE, "", SORT_CREATED_DESC, lib.id)
                rows += reply.items
                if reply.last:
                    break
        oneshots: list[_Series] = []
        series: list[_Series] = []
        for dto in rows:
            if dto.deleted or dto.id in self.owned:
                continue
            item = _Series(dto, _folder_of(dto))
            (oneshots if is_oneshots_series(dto, libs) else series).append(item)
        return libs, series, oneshots

    def _fetch(self, items: list[_Series], total: int, done: int) -> None:
        for item in items:
            try:
                books, _more = self.b.call(self.b.server.series_books, item.dto.id)
            except _Cap:
                self.partial = True
                return
            item.books = [x for x in books if not x.deleted and x.id not in self.owned]
            done += 1
            self.progress(done, total)

    # -- deciding ---------------------------------------------------------------------

    def run(self) -> tuple[list[Found], bool]:
        _libs, series, oneshots = self._read()
        small = [s for s in series if 0 < s.dto.book_count <= FRAGMENT_MAX]
        todo = [*oneshots, *small]
        self._fetch(todo, len(todo), 0)
        saved, busy = _db_lookups(self.db_path)
        stored = series_suggest.series_books(self.db_path)
        rejected = set(series_suggest.rejected_pairs(self.db_path))
        facts: dict[str, list[BookFacts]] = {}
        for s in series:
            if s.books is not None:
                facts[s.dto.id] = [_book_facts(x, saved.get(x.id, x.id)) for x in s.books]
            else:
                pseudo = book_facts(s.folder, key=s.dto.id)
                facts[s.dto.id] = [*stored.get(s.folder, []), pseudo]
        index: dict[tuple[str, str], list[_Series]] = {}
        for s in series:
            for k in {f.fold_key[:BLOCK] for f in facts[s.dto.id] if f.fold_key}:
                index.setdefault((s.dto.library_id, k), []).append(s)
        found: list[Found] = []
        merged: set[str] = set()  # series that move out whole (never a target)
        locked: set[str] = set()  # targets of a merge (never a source)

        def candidates(book: BookFacts, lib: str, skip: str) -> list[_Series]:
            seen: dict[str, _Series] = {}
            for s in index.get((lib, book.fold_key[:BLOCK]), []):
                if s.dto.id != skip and s.dto.id not in merged:
                    seen[s.dto.id] = s
            return list(seen.values())

        def judge_book(fact: BookFacts, lib: str, skip: str) -> tuple[Match, _Series] | None:
            if not fact.fold_key:
                return None
            pool = candidates(fact, lib, skip)
            if not pool:
                return None
            cands = [Candidate(s.folder, tuple(facts[s.dto.id])) for s in pool]
            m = decide(fact, cands, rejected)
            if m is None:
                return None
            return m, next(s for s in pool if s.folder == m.candidate_key)

        def exact(s: _Series) -> bool:
            """The folder name is the exact root of its books (it is the better target)."""
            root = book_facts(s.folder).fold_key
            return bool(s.books) and all(f.fold_key == root for f in facts[s.dto.id])

        fragments = sorted((s for s in small if s.books), key=lambda s: s.dto.id, reverse=True)
        # smallest first; on a tie the exact-root series stays a target, else the lower id does
        fragments.sort(key=lambda s: (len(s.books or []), exact(s)))
        for s in fragments:
            if s.dto.id in locked or not s.books:
                continue
            for pair in [p for p in rejected if p[0] == f"series:{s.dto.id}"]:
                rejected |= {(f.key, pair[1]) for f in facts[s.dto.id]}
            hits = []
            for x, f in zip(s.books, facts[s.dto.id], strict=True):
                h = None if x.id in busy else judge_book(f, s.dto.library_id, s.dto.id)
                if h is not None:
                    hits.append((x, f, h))
            targets = {h[1].dto.id for _x, _f, h in hits}
            if len(hits) == len(s.books) and len(targets) == 1:
                target = hits[0][2][1]
                worst = min(
                    (h[0] for _x, _f, h in hits), key=lambda m: (m.verdict == V_SURE, m.score)
                )
                found.append(
                    Found(
                        "merge_series",
                        f"series:{s.dto.id}",
                        s.dto.id,
                        s.dto.id,
                        target,
                        worst.verdict,
                        worst.score,
                        _reasons(worst),
                        dict(worst.signals),
                        [{"id": x.id, "title": x.title} for x in s.books],
                    )
                )
                merged.add(s.dto.id)
                locked.add(target.dto.id)
                continue
            for x, f, (m, target) in hits:
                found.append(self._move(x, f.key, m, target, s.dto.id))
        for o in oneshots:
            for x in o.books or []:
                f = _book_facts(x, saved.get(x.id, x.id))
                h = None if x.id in busy else judge_book(f, o.dto.library_id, o.dto.id)
                if h is not None:
                    found.append(self._move(x, f.key, h[0], h[1], o.dto.id))
        return found, self.partial

    @staticmethod
    def _move(x: BookDTO, key: str, m: Match, target: _Series, source_id: str) -> Found:
        return Found(
            "move_book",
            key,
            x.id,
            source_id,
            target,
            m.verdict,
            m.score,
            _reasons(m),
            dict(m.signals),
            [{"id": x.id, "title": x.title}],
        )


# -- storing -----------------------------------------------------------------------------


def store(db_path: Path, found: list[Found], partial: bool) -> int:
    """Write the result: rows found again are updated, other pending rows go `stale`
    (not on a partial scan). Rejected rows are never touched. Returns the pending count."""
    scanned = _now()
    conn = connect(db_path)
    try:
        rejected = {
            (r["book_key"], r["target_folder"])
            for r in conn.execute(
                "SELECT book_key, target_folder FROM series_suggestions WHERE state = 'rejected'"
            )
        }
        known = {
            (r["book_key"], r["target_folder"]): r["id"]
            for r in conn.execute(
                "SELECT id, book_key, target_folder FROM series_suggestions "
                "WHERE state IN ('pending', 'stale')"
            )
        }
        keep: set[int] = set()
        count = 0
        for f in found:
            pair = (f.book_key, f.target.folder)
            if pair in rejected:
                continue
            meta = {
                "signals": f.signals,
                "reasons": f.reasons,
                "source_series_id": f.source_series_id,
                "books": f.books,
                "target": {"title": f.target.dto.title, "book_count": f.target.dto.book_count},
                "scanned_at": scanned,
            }
            vals = (
                f.kind if f.kind == "merge_series" else "series",
                f.book_id,
                f.target.dto.id,
                f.score,
                f.verdict,
                json.dumps(meta, ensure_ascii=False),
            )
            count += 1
            if pair in known:
                rid = known[pair]
                keep.add(rid)
                conn.execute(
                    "UPDATE series_suggestions SET target_kind = ?, book_id = ?, target_id = ?, "
                    "score = ?, verdict = ?, signals_json = ?, state = 'pending' WHERE id = ?",
                    (*vals, rid),
                )
            else:
                conn.execute(
                    "INSERT INTO series_suggestions (target_kind, book_id, target_id, score, "
                    "verdict, signals_json, book_key, target_folder, state) "
                    "VALUES (?,?,?,?,?,?,?,?,'pending')",
                    (*vals, f.book_key, f.target.folder),
                )
        if not partial:
            for rid in set(known.values()) - keep:
                conn.execute(
                    "UPDATE series_suggestions SET state = 'stale' WHERE id = ? "
                    "AND state = 'pending'",
                    (rid,),
                )
        conn.commit()
    finally:
        conn.close()
    series_suggest.drop_stale(db_path)
    return count


# -- scan state --------------------------------------------------------------------------


class SeriesScan:
    """The state of the one scan (memory, mirrored in `settings`)."""

    def __init__(self, db_path: Path) -> None:
        self._db = db_path
        self._lock = threading.Lock()
        self._info = {
            "state": "idle",
            "done": 0,
            "total": 0,
            "started_at": None,
            "partial": False,
            "message": None,
        }
        saved = self._load()
        if saved.get("state") == "running":
            saved.update(state="error", message="stopped, run again")
            self._info = saved
            self._save()
        elif saved:
            self._info = saved

    def _load(self) -> dict:
        conn = connect(self._db)
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (STATE_KEY,)).fetchone()
        finally:
            conn.close()
        try:
            data = json.loads(row["value"]) if row else {}
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        conn = connect(self._db)
        try:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (STATE_KEY, json.dumps(self._info)),
            )
            conn.commit()
        finally:
            conn.close()

    def info(self) -> dict:
        return dict(self._info)

    def _set(self, **kw: object) -> None:
        self._info.update(kw)
        self._save()

    def start(
        self, server: BookServer, owned: Callable[[], set[str]], background: bool = True
    ) -> bool:
        """Start a scan; False when one runs."""
        with self._lock:
            if self._info["state"] == "running":
                return False
            self._info = {
                "state": "running",
                "done": 0,
                "total": 0,
                "started_at": _now(),
                "partial": False,
                "message": None,
            }
            self._save()
        if background:
            threading.Thread(target=self._run, args=(server, owned), daemon=True).start()
        else:
            self._run(server, owned)
        return True

    def _run(self, server: BookServer, owned: Callable[[], set[str]]) -> None:
        def progress(done: int, total: int) -> None:
            self._info.update(done=done, total=total)

        try:
            scanner = Scanner(server, self._db, owned(), progress)
            found, partial = scanner.run()
            store(self._db, found, partial)
            self._set(state="done", partial=partial)
            logger.info(
                "STUMP series scan done calls=%d suggestions=%d", scanner.b.used, len(found)
            )
        except (BookServerError, _Cap):
            self._set(state="error", message="Stump is not reachable")
            logger.warning("STUMP series scan failed")
        except Exception:
            self._set(state="error", message="Could not check the library")
            logger.exception("STUMP series scan crashed")


# -- accept ------------------------------------------------------------------------------


def accept(server: BookServer, mover, db_path: Path, sid: int) -> dict:  # noqa: ANN001
    """Move the books of a pending suggestion with the T-501 mover (one group, one Undo)."""
    row = series_suggest.suggestion_row(db_path, sid)
    if row is None:
        raise SuggestError(404, "not_found", "Suggestion not found")
    meta = row["meta"]
    src = str(meta.get("source_series_id") or "")
    if row["state"] != "pending" or not (row["book_id"] and row["target_id"] and src):
        raise SuggestError(409, "stale", "Changed since the check")

    def stale() -> SuggestError:
        series_suggest.set_state(db_path, sid, "stale")
        return SuggestError(409, "stale", "Changed since the check")

    try:
        server.get_series(row["target_id"])
        if row["target_kind"] == "merge_series":
            server.get_series(src)
            books, _more = server.series_books(src)
            ids = [b.id for b in books if not b.deleted]
        else:
            book = server.get_book(row["book_id"])
            ids = [] if book.deleted or book.series_id != src else [book.id]
    except BookServerError as e:
        if e.status == 404:
            raise stale() from None
        raise SuggestError(502, "upstream_error", "Stump did not answer") from None
    if not ids:
        raise stale()
    left = max(0, len(ids) - MAX_BOOKS)
    try:
        result = mover.remove_books(
            src, ids[:MAX_BOOKS], {"kind": "series", "series_id": row["target_id"]}
        )
    except MoveError as e:
        raise SuggestError(e.status, e.code, e.message) from None
    if result["moved"]:
        meta["group"] = result["group"]
        meta["left"] = left
        series_suggest.set_state(db_path, sid, "pending" if left else "accepted", meta)
    return {**result, "left": left}


def reject(db_path: Path, sid: int) -> None:
    row = series_suggest.suggestion_row(db_path, sid)
    if row is None or row["state"] not in ("pending", "stale"):
        raise SuggestError(404, "not_found", "Suggestion not found")
    series_suggest.set_state(db_path, sid, "rejected")


def restore(db_path: Path, sid: int) -> None:
    row = series_suggest.suggestion_row(db_path, sid)
    if row is None or row["state"] != "rejected":
        raise SuggestError(404, "not_found", "Suggestion not found")
    series_suggest.set_state(db_path, sid, "pending")
