"""Fixture store: in-memory library, web, and trash."""

from __future__ import annotations

import re
import threading
import time
import uuid
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

from app.fixtures import data
from app.fixtures.jobs import JobBoard
from app.fixtures.rules import rules
from app.models import (
    GroupRestoreResult,
    LibraryItem,
    LibraryItemDetail,
    MoveTarget,
    MoveTargets,
    OneshotsTarget,
    Page,
    ProgressResult,
    RestoreResult,
    SavedRef,
    Tag,
    TrashBatchFailure,
    TrashBatchResult,
    TrashEmptied,
    TrashItem,
    TrashList,
    TrashRestoreFailure,
    TrashResult,
    UndoMoveResult,
    WebItem,
)
from app.paging import clamp_page, pages_for
from app.sources.query_terms import parse_title, split_terms

_LIBRARY_KEYS = frozenset(
    {
        "id",
        "kind",
        "title",
        "thumb_url",
        "width",
        "height",
        "rating",
        "favorite",
        "tags",
        "added_at",
        "series_id",
        "page_count",
        "read_page",
        "duration_s",
        "preview_url",
        "studio",
        "date",
        "size_bytes",
        "file_name",
        "book_count",
        "read_count",
    }
)

_WEB_KEYS = frozenset(
    {
        "post_id",
        "source",
        "thumb_url",
        "preview_url",
        "title",
        "tags",
        "width",
        "height",
        "page_count",
        "target",
        "saved",
    }
)


def _fold(s: str) -> str:
    return re.sub(r"[\s_-]", "_", s.lower())


class Store:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        raw = data.build_all()
        with self._lock:
            self.images: dict[str, dict] = {r["id"]: r for r in raw["images"]}
            self.videos: dict[str, dict] = {r["id"]: r for r in raw["videos"]}
            self.series: dict[str, dict] = {r["id"]: r for r in raw["series"]}
            self.books: dict[str, dict] = {r["id"]: r for r in raw["books"]}
            self.web: dict[str, list[dict]] = raw["web"]
            self.trash: dict[str, dict] = {}
            self.moves: dict[str, list[tuple[str, str]]] = {}
            self.suggestions: list[dict] = self._canned_suggestions()
            self.scan_state = "idle"
            self.retention_days = 7
            self.jobs = JobBoard(self.web)
            self.scenario = "default"
            rules.reset()
            self.jobs.reset()

    # ── series check (demo data) ───────────────────────────────────

    def _canned_suggestions(self) -> list[dict]:
        """A few rows for the UI: two pending (one Sure, one Possible), one rejected, one stale."""
        series = list(self.series.values())
        books = list(self.books.values())
        if len(series) < 2 or len(books) < 4:
            return []
        target = series[0]
        rows = []
        for i, (verdict, state, kind, score, reasons) in enumerate(
            (
                ("SURE", "pending", "merge_series", 0.94, ["same name", "same circle"]),
                ("UNSURE", "pending", "move_book", 0.68, ["similar name", "no number"]),
                ("UNSURE", "rejected", "move_book", 0.61, ["similar name"]),
                ("SURE", "stale", "move_book", 0.88, ["same name", "same circle"]),
            )
        ):
            picked = books[i : i + (2 if kind == "merge_series" else 1)]
            rows.append(
                {
                    "id": i + 1,
                    "verdict": verdict,
                    "state": state,
                    "kind": kind,
                    "score": score,
                    "reasons": reasons,
                    "left": 0,
                    "book_ids": [str(b["id"]) for b in picked],
                    "titles": [b["title"] for b in picked],
                    "target": {
                        "id": str(target["id"]),
                        "title": target["title"],
                        "book_count": len([b for b in books if b.get("series_id") == target["id"]]),
                    },
                }
            )
        return rows

    def suggestion_list(self, state: str) -> list[dict]:
        with self._lock:
            return [r for r in self.suggestions if r["state"] == state]

    def suggestion_set(self, sid: int, allowed: tuple[str, ...], state: str) -> dict | None:
        """Move one row to *state* when it is in an *allowed* state. None: no such row."""
        with self._lock:
            row = next((r for r in self.suggestions if r["id"] == sid), None)
            if row is None or row["state"] not in allowed:
                return None
            row["state"] = state
            return dict(row)

    # ── bucket helpers ─────────────────────────────────────────────

    def _bucket(self, kinds: str) -> dict | None:
        return {
            "images": self.images,
            "videos": self.videos,
            "series": self.series,
            "books": self.books,
        }.get(kinds)

    # ── visibility ─────────────────────────────────────────────────

    def visible(self, kinds: str) -> list[dict]:
        bucket = self._bucket(kinds)
        if bucket is None:
            return []
        return [r for r in bucket.values() if not r.get("_rejected")]

    def hidden_count(self, kinds: str) -> int:
        bucket = self._bucket(kinds)
        if bucket is None:
            return 0
        return sum(1 for r in bucket.values() if r.get("_rejected"))

    # ── model builders ─────────────────────────────────────────────

    def library_item(self, raw: dict) -> LibraryItem:
        kwargs = {k: v for k, v in raw.items() if not k.startswith("_") and k in _LIBRARY_KEYS}
        return LibraryItem(**kwargs)

    def _build_web_item(self, raw: dict) -> WebItem:
        kwargs: dict[str, Any] = {
            k: v for k, v in raw.items() if not k.startswith("_") and k in _WEB_KEYS
        }
        saved = raw.get("saved")
        kwargs["saved"] = SavedRef(kind=saved["kind"], id=saved["id"]) if saved else None
        kwargs["blur"] = None
        return WebItem(**kwargs)

    def library_detail(self, kinds: str, id: str) -> LibraryItemDetail | None:
        bucket = self._bucket(kinds)
        if bucket is None:
            return None
        raw = bucket.get(id)
        if raw is None or raw.get("_rejected"):
            return None
        kwargs = {k: v for k, v in raw.items() if not k.startswith("_") and k in _LIBRARY_KEYS}
        kwargs["tags"] = raw.get("_tags", [])
        if kinds == "images":
            kwargs["full_url"] = f"/api/media/stash/images/{id}/full{data.FIXTURE_SRC}"
        elif kinds == "videos":
            kwargs["stream_url"] = f"/api/media/stash/videos/{id}/stream{data.FIXTURE_SRC}"
            kwargs["mime"] = "video/mp4"
        elif kinds == "series":
            kwargs["books"] = [
                self.library_item(b)
                for b in self.books.values()
                if b.get("series_id") == int(id) and not b.get("_rejected")
            ]
        elif kinds == "books":
            kwargs["page_url"] = f"/api/media/stump/books/{id}/pages/{{n}}{data.FIXTURE_SRC}"
            kwargs["page_thumb_url"] = (
                f"/api/media/stump/books/{id}/pages/{{n}}/thumb{data.FIXTURE_SRC}"
            )
        if kinds == "series":
            kwargs["can_edit"] = bool(kwargs["books"])
            kwargs["book_count"] = len(kwargs["books"])
        return LibraryItemDetail(**kwargs)

    # ── series moves ───────────────────────────────────────────────

    def remove_books(self, series_id: str, book_ids: list[str], to: dict) -> dict | None:
        """Move books to another series (the oneshot target is the series id 0 here)."""
        if series_id not in self.series:
            return None
        dest = "0" if to.get("kind") == "oneshot" else str(to.get("series_id") or "")
        if dest not in self.series:
            return None
        group = uuid.uuid4().hex
        moved: list[dict] = []
        failed: list[dict] = []
        with self._lock:
            for bid in dict.fromkeys(book_ids):
                raw = self.books.get(bid)
                if raw is None or str(raw.get("series_id")) != series_id:
                    failed.append({"book_id": bid, "code": "not_in_series"})
                    continue
                raw["series_id"] = int(dest)
                self.moves.setdefault(group, []).append((bid, series_id))
                moved.append({"book_id": bid, "new_series_id": dest, "title": raw["title"]})
            left = any(str(b.get("series_id")) == series_id for b in self.books.values())
        return {"group": group, "moved": moved, "failed": failed, "series_emptied": not left}

    def undo_move(self, group: str) -> UndoMoveResult | None:
        with self._lock:
            rows = self.moves.pop(group, None)
            if rows is None:
                return None
            restored = []
            for bid, old in rows:
                self.books[bid]["series_id"] = int(old)
                restored.append({"book_id": bid, "series_id": old})
        return UndoMoveResult(restored=restored, failed=[])

    def move_targets(
        self, series_id: str, q: str, limit: int, book_ids: list[str] | None = None
    ) -> MoveTargets | None:
        if series_id not in self.series:
            return None
        needle = q.strip().casefold()
        rows = [
            r
            for r in self.visible("series")
            if r["id"] != series_id and needle in r["title"].casefold()
        ]
        rows.sort(key=lambda r: r["title"].casefold())
        if not needle:  # demo suggestions: series sharing a title word with the picked books
            words = {
                w
                for bid in book_ids or []
                for w in re.findall(
                    r"[^\W\d_]+", str(self.books.get(bid, {}).get("title", "")).casefold()
                )
            }
            hit = [r for r in rows if words & set(re.findall(r"[^\W\d_]+", r["title"].casefold()))]
            rest = [r for r in rows if r not in hit]
            return MoveTargets(
                oneshots=OneshotsTarget(available=False),
                series=[
                    MoveTarget(
                        id=r["id"],
                        title=r["title"],
                        thumb_url=r.get("thumb_url"),
                        book_count=r.get("book_count") or 0,
                        matched=r in hit,
                    )
                    for r in (hit + rest)[:limit]
                ],
                suggested=True,
            )
        return MoveTargets(
            oneshots=OneshotsTarget(available=False),
            series=[
                MoveTarget(
                    id=r["id"],
                    title=r["title"],
                    thumb_url=r.get("thumb_url"),
                    book_count=r.get("book_count") or 0,
                )
                for r in rows[:limit]
            ],
        )

    # ── search / filter ────────────────────────────────────────────

    @staticmethod
    def matches(tags: list[str], scoped: list[Tag], title: str, q: str) -> bool:
        tokens = split_terms(q)
        folded_title = _fold(title)
        folded_tags = [_fold(t) for t in tags]
        for tok in tokens:
            wanted = parse_title(tok)
            if wanted is not None:
                # A title chip matches the item title only, never a tag.
                if (_fold(wanted.value) in folded_title) == wanted.exclude:
                    return False
            elif tok.startswith("-"):
                if _fold(tok[1:]) in folded_tags:
                    return False
            elif ":" in tok:
                scope, _, value = tok.partition(":")
                fv = _fold(value)
                if not any(t.scope == scope and _fold(t.name) == fv for t in scoped):
                    return False
            else:
                ft = _fold(tok)
                if ft not in folded_tags and ft not in folded_title:
                    return False
        return True

    # ── listing ────────────────────────────────────────────────────

    def list_library(
        self,
        kinds: str,
        page: int,
        page_size: int,
        q: str,
        sort: str,
        favorite: bool | None,
    ) -> Page[LibraryItem] | None:
        if self._bucket(kinds) is None:
            return None
        items = self.visible(kinds)
        if q:
            items = [
                r
                for r in items
                if self.matches(r.get("tags", []), r.get("_tags", []), r.get("title", ""), q)
            ]
        if favorite is not None:
            items = [r for r in items if r.get("favorite") is favorite]
        if sort == "rating":
            items.sort(key=lambda r: (r.get("rating") is None, -(r.get("rating") or 0)))
        elif sort == "random":
            items.sort(key=lambda r: zlib.crc32(f"{kinds}{r['id']}".encode()))
        else:
            items.sort(key=lambda r: r.get("added_at", ""), reverse=True)
        total = len(items)
        pages = pages_for(total, page_size)
        page = clamp_page(page, pages)
        start = (page - 1) * page_size
        end = start + page_size
        page_items = [self.library_item(r) for r in items[start:end]]
        next_page = page + 1 if end < total else None
        return Page(
            items=page_items,
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
            next_page=next_page,
        )

    # ── mutations ──────────────────────────────────────────────────

    def patch(
        self,
        kinds: str,
        id: str,
        rating_set: bool,
        rating: float | None,
        favorite: bool | None,
        tags: list[str] | None,
    ) -> LibraryItemDetail | None:
        bucket = self._bucket(kinds)
        if bucket is None:
            return None
        raw = bucket.get(id)
        if raw is None or raw.get("_rejected"):
            return None
        if tags is not None:
            for t in tags:
                if not t or len(t) > 64:
                    raise ValueError("tag")
        with self._lock:
            if rating_set:
                raw["rating"] = rating
            if favorite is not None:
                raw["favorite"] = favorite
            if tags is not None:
                raw["tags"] = list(tags)
                raw["_tags"] = [Tag(name=t) for t in tags]
        return self.library_detail(kinds, id)

    def delete(self, kinds: str, id: str, group_id: str | None = None) -> TrashResult | None:
        bucket = self._bucket(kinds)
        if bucket is None:
            return None
        with self._lock:
            raw = bucket.pop(id, None)
            if raw is None:
                return None
            token = uuid.uuid4().hex
            now = datetime.now(UTC)
            expires_dt = now + timedelta(days=self.retention_days)
            self.trash[token] = {
                "item": raw,
                "bucket": kinds,
                "group_id": group_id,
                "trashed_at": now.timestamp(),
                "expires": expires_dt.timestamp(),
            }
        return TrashResult(
            token=token,
            expires_at=expires_dt.isoformat(),
            retention_days=self.retention_days,
            item=TrashItem(
                kind=raw["kind"],
                id=id,
                title=raw["title"],
                size_bytes=raw.get("size_bytes"),
                group_id=group_id,
            ),
        )

    def delete_batch(self, items: list[tuple[str, str]]) -> TrashBatchResult:
        """Trash several items under one group id; unknown ones are listed as failed."""
        group = uuid.uuid4().hex
        plural = {"image": "images", "video": "videos", "series": "series", "book": "books"}
        results: list[TrashResult] = []
        failed: list[TrashBatchFailure] = []
        for kind, id in dict.fromkeys(items):
            res = self.delete(plural[kind], id, group_id=group)
            if res is None:
                failed.append(TrashBatchFailure(kind=kind, id=id, code="not_found"))  # type: ignore[arg-type]
            else:
                results.append(res)
        return TrashBatchResult(group=group, results=results, failed=failed)

    def restore_group(self, group: str) -> GroupRestoreResult | None:
        with self._lock:
            tokens = [t for t, e in self.trash.items() if e.get("group_id") == group]
        if not tokens:
            return None
        restored: list[RestoreResult] = []
        failed: list[TrashRestoreFailure] = []
        for token in tokens:
            res = self.restore(token)
            if res is None:
                failed.append(TrashRestoreFailure(token=token, code="not_found"))
            else:
                restored.append(res)
        return GroupRestoreResult(restored=restored, failed=failed)

    def restore(self, token: str) -> RestoreResult | None:
        with self._lock:
            entry = self.trash.pop(token, None)
            if entry is None or entry["expires"] < time.time():
                return None
            bucket = self._bucket(entry["bucket"])
            if bucket is None:
                return None
            raw = entry["item"]
            bucket[raw["id"]] = raw
        return RestoreResult(item=self.library_item(raw))

    def list_trash(self) -> TrashList:
        """List non-expired trash; expired entries are only dropped on restore (pop) and empty."""
        with self._lock:
            now = time.time()
            items = [
                TrashResult(
                    token=token,
                    expires_at=datetime.fromtimestamp(entry["expires"], UTC).isoformat(),
                    retention_days=self.retention_days,
                    item=TrashItem(
                        kind=entry["item"]["kind"],
                        id=entry["item"]["id"],
                        title=entry["item"]["title"],
                        size_bytes=entry["item"].get("size_bytes"),
                        group_id=entry.get("group_id"),
                    ),
                )
                for token, entry in reversed(list(self.trash.items()))
                if entry["expires"] >= now
            ]
            items.sort(key=lambda r: r.expires_at, reverse=True)
        return TrashList(items=items, retention_days=self.retention_days)

    def empty_trash(self) -> TrashEmptied:
        """Remove all trash, counting only non-expired entries."""
        with self._lock:
            now = time.time()
            count = sum(1 for e in self.trash.values() if e["expires"] >= now)
            self.trash.clear()
        return TrashEmptied(removed=count)

    def set_retention(self, days: int, purge: bool = False) -> int:
        """Set retention for new deletes. Existing entries only ever get a later expiry
        (never an earlier one) unless purge is True, which recomputes every expiry as
        trashed_at + days*86400 and drops entries already past it. Return the count dropped."""
        with self._lock:
            now = time.time()
            self.retention_days = days
            dropped = 0
            for token in list(self.trash):
                entry = self.trash[token]
                trashed_at = entry.get("trashed_at", entry["expires"] - 7 * 86400)
                new_expires = trashed_at + days * 86400
                if not purge:
                    entry["expires"] = max(entry["expires"], new_expires)
                elif new_expires < now:
                    del self.trash[token]
                    dropped += 1
                else:
                    entry["expires"] = new_expires
            return dropped

    def purge_preview(self, days: int) -> int:
        """Count entries that would be purged: trashed_at + days*86400 < time.time().
        No mutation."""
        with self._lock:
            now = time.time()
            count = 0
            for entry in self.trash.values():
                trashed_at = entry.get("trashed_at", entry["expires"] - 7 * 86400)
                if trashed_at + days * 86400 < now:
                    count += 1
            return count

    def set_progress(self, book_id: str, page: int) -> ProgressResult | None:
        raw = self.books.get(book_id)
        if raw is None:
            return None
        with self._lock:
            raw["read_page"] = page
        completed = page >= raw.get("page_count", 0)
        return ProgressResult(
            page=page,
            completed=completed,
        )

    # ── web ────────────────────────────────────────────────────────

    def web_items(
        self, source: str, order: str | None = None, rating: list[str] | None = None
    ) -> list[WebItem]:
        rows = [r for r in self.web.get(source, []) if not r.get("_rejected")]
        if rating:
            rows = [r for r in rows if r.get("_rating") in rating]
        if order == "score":
            rows = sorted(rows, key=lambda r: -r.get("_score", 0))
        return [self._build_web_item(r) for r in rows]

    def web_hidden(self, source: str) -> int:
        return sum(1 for r in self.web.get(source, []) if r.get("_rejected"))

    def web_get(self, source: str, post_id: str) -> WebItem | None:
        raw = self.web_raw(source, post_id)
        if raw is None or raw.get("_rejected"):
            return None
        return self._build_web_item(raw)

    def web_raw(self, source: str, post_id: str) -> dict | None:
        for r in self.web.get(source, []):
            if r.get("post_id") == post_id:
                return r
        return None


store = Store()
