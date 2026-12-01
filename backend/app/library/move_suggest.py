"""Ranked destination suggestions for "Remove from series" (design D-58, card A2).

Candidates come from ONE paged series list of the library (max 5 pages), kept in a per-library
memory cache. The picked books' data comes from the series book list (one more call). Nothing is
fetched per series, so one request makes at most 6 Stump calls and a cache hit makes 1 or 0.
"""

import random
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Collection
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePosixPath

from app.bookserver.base import SORT_CREATED_DESC, BookDTO, BookServer, SeriesDTO
from app.db import connect

WEIGHTS = {"title": 0.40, "creator": 0.25, "tags": 0.20, "folder": 0.10, "recent": 0.05}
THRESHOLD = 0.15
RECENT_DAYS = 30
CACHE_TTL_S = 600.0
LIST_PAGE = 100
LIST_PAGES = 5

_NOISE = {"vol", "volume", "ch", "chapter", "v", "c", "no", "nr", "part", "pt"}
_BRACKETS = re.compile(r"[\[\(\{][^\]\)\}]*[\]\)\}]")
_WORD = re.compile(r"[^\W_]+")


def title_tokens(title: str) -> list[str]:
    """Lower-case words of a title, without brackets, volume words and numbers."""
    words = _WORD.findall(_BRACKETS.sub(" ", title).casefold())
    return [w for w in words if w not in _NOISE and not any(ch.isdigit() for ch in w)]


def _jaccard(a: Collection[str], b: Collection[str]) -> float:
    sa, sb = set(a), set(b)
    union = sa | sb
    return len(sa & sb) / len(union) if union else 0.0


def _trigrams(text: str) -> set[str]:
    padded = f"  {text} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)} if text else set()


def title_score(book_title: str, series_title: str) -> float:
    """Best of word overlap, prefix match and trigram similarity, 0..1."""
    bt, st = title_tokens(book_title), title_tokens(series_title)
    if not bt or not st:
        return 0.0
    bs, ss = " ".join(bt), " ".join(st)
    if bs.startswith(ss) or ss.startswith(bs):
        return 1.0
    ga, gb = _trigrams(bs), _trigrams(ss)
    dice = 2 * len(ga & gb) / (len(ga) + len(gb)) if ga and gb else 0.0
    return max(_jaccard(bt, st), dice)


def _parent(path: str) -> str:
    return PurePosixPath(path.replace("\\", "/")).parent.as_posix() if path else ""


def score_series(books: list[BookDTO], series: SeriesDTO, source: SeriesDTO, recent: bool) -> float:
    title = max((title_score(b.title or b.name, series.title) for b in books), default=0.0)
    book_creators = {n.casefold() for b in books for n in b.authors}
    creator = float(bool(book_creators & {n.casefold() for n in series.creators}))
    tags = _jaccard(
        {t.casefold() for b in books for t in b.tags}, {t.casefold() for t in series.tags}
    )
    src_parent = _parent(source.path)
    folder = float(bool(src_parent) and _parent(series.path) == src_parent)
    signals = {
        "title": title,
        "creator": creator,
        "tags": tags,
        "folder": folder,
        "recent": float(recent),
    }
    return sum(WEIGHTS[k] * v for k, v in signals.items())


class SeriesMetaCache:
    """Series rows of a library, kept `ttl_s` seconds. One refresh runs at a time; the other
    requests use the old copy (they wait only when there is none)."""

    def __init__(self, ttl_s: float = CACHE_TTL_S, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl_s
        self._clock = clock
        self._data: dict[str, tuple[float, list[SeriesDTO]]] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _lock_of(self, library_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(library_id, threading.Lock())

    def get(self, server: BookServer, library_id: str) -> list[SeriesDTO]:
        """The library's series; raises BookServerError when the list fails and there is no copy."""
        entry = self._data.get(library_id)
        if entry and self._clock() - entry[0] < self._ttl:
            return entry[1]
        lock = self._lock_of(library_id)
        if not lock.acquire(blocking=entry is None):
            return entry[1] if entry else []
        try:
            fresh = self._data.get(library_id)
            if fresh and self._clock() - fresh[0] < self._ttl:
                return fresh[1]
            rows: list[SeriesDTO] = []
            for page in range(1, LIST_PAGES + 1):
                reply = server.list_series(page, LIST_PAGE, "", SORT_CREATED_DESC, library_id)
                rows += reply.items
                if reply.last:
                    break
            self._data[library_id] = (self._clock(), rows)
            return rows
        finally:
            lock.release()


def recent_ids(db_path: Path, now: datetime | None = None) -> set[str]:
    """Series the user chose as a destination in the last 30 days."""
    cut = ((now or datetime.now(UTC)) - timedelta(days=RECENT_DAYS)).isoformat()
    conn = connect(db_path)
    try:
        return {
            r["series_id"]
            for r in conn.execute("SELECT series_id FROM move_recent WHERE chosen_at >= ?", (cut,))
        }
    except sqlite3.Error:
        return set()
    finally:
        conn.close()


def suggest(
    server: BookServer,
    cache: SeriesMetaCache,
    source: SeriesDTO,
    book_ids: list[str],
    limit: int,
    exclude: Collection[str],
    recent: Collection[str],
    today: date | None = None,
) -> list[tuple[SeriesDTO, bool]]:
    """Best `limit` destination series as (series, matched), highest score first; the rest of
    the list is random but stable for the day and the source (matched False)."""
    rows = cache.get(server, source.library_id)
    candidates = [
        s
        for s in rows
        if s.id != source.id and not s.deleted and not s.oneshot and s.id not in exclude
    ]
    if not candidates:
        return []
    wanted = set(book_ids)
    books: list[BookDTO] = []
    if wanted:
        listed, _ = server.series_books(source.id)  # the one call for the picked books
        books = [b for b in listed if b.id in wanted]
    scored = [(score_series(books, s, source, s.id in recent), s) for s in candidates]
    kept = [(sc, s) for sc, s in scored if sc >= THRESHOLD]
    kept.sort(key=lambda x: (-x[0], x[1].id not in recent, x[1].title.casefold()))
    out = [(s, True) for _, s in kept[:limit]]
    if len(out) < limit:
        taken = {s.id for s, _ in out}
        rest = sorted((s for s in candidates if s.id not in taken), key=lambda s: s.id)
        rng = random.Random(f"{(today or date.today()).isoformat()}:{source.id}")
        out += [(s, False) for s in rng.sample(rest, min(limit - len(out), len(rest)))]
    return out
