"""Real Stump library router – delegates to the Stump REST API."""

import re
import secrets
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Query, Request

from app.api.errors import ApiError
from app.api.patch_rules import check_patch
from app.api.trash_real import result_of, stump_trash_of
from app.bookserver.base import (
    SORT_CREATED_DESC,
    BookDTO,
    BookServerError,
    Kind,
    PageResult,
    SeriesDTO,
)
from app.bookserver.factory import book_server_of
from app.bookserver.map import book_detail, book_item, series_detail, series_item
from app.db import connect
from app.filters.rules import load_rules
from app.filters.safe_mode import resolve_safe, visible_tags
from app.library import series_scan, series_suggest
from app.library.move_suggest import SeriesMetaCache, recent_ids, suggest
from app.library.stump_move import MoveError, is_oneshots_series, oneshots_server_path
from app.library.trash import TrashError
from app.models import (
    LibraryItem,
    LibraryItemDetail,
    MoveTarget,
    MoveTargets,
    OneshotsTarget,
    Page,
    PatchBody,
    Problem,
    ProgressBody,
    ProgressResult,
    RemoveBooksBody,
    RemoveBooksResult,
    SeriesScanInfo,
    SeriesScanStarted,
    Suggestion,
    SuggestionAccepted,
    SuggestionBook,
    SuggestionList,
    SuggestionTarget,
    Tag,
    TrashResult,
    UndoMoveResult,
)
from app.paging import clamp_page, clamp_page_size, pages_for
from app.stump_shuffle import ShuffleCache, fetch_all, page_slice, shuffled

router = APIRouter(prefix="/api")

_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _check_id(request: Request, id: str) -> None:
    if not book_server_of(request.app).valid_id(id):
        raise ApiError(404, "not_found", "Item not found")


def _up(err: BookServerError) -> ApiError:
    return ApiError(err.status, err.code, err.message)


def _visible[T: (BookDTO, SeriesDTO)](request: Request, dtos: list[T]) -> list[T]:
    """Drop items Pearlie trashed that Stump still lists until its scan runs (or forever, if
    the scan or empty-trash did not happen): deleted, UNAVAILABLE or not yet scanned. Items
    Stump marks deleted are hidden for every owner (a purged row can leave a ghost)."""
    owned = request.app.state.trash.stump_owned_ids()
    return [d for d in dtos if not d.deleted and d.id not in owned]


def _hide_trashed(request: Request, id: str) -> None:
    if id in request.app.state.trash.stump_owned_ids():
        raise ApiError(404, "not_found", "Item not found")


def _count_fixer(request: Request) -> Callable[[SeriesDTO], int]:
    """Instant counts: gives the book count correction of a series (see `move_deltas`)."""
    by_series, by_lib = request.app.state.trash.move_deltas()
    libs: list | None = None

    def delta(dto: SeriesDTO) -> int:
        nonlocal libs
        n = by_series.get(dto.id, 0)
        if by_lib.get(dto.library_id):
            if libs is None:
                try:
                    libs = book_server_of(request.app).list_libraries()
                except BookServerError:
                    libs = []
            if is_oneshots_series(dto, libs):
                n += by_lib[dto.library_id]
        return n

    return delta


def _series_items(request: Request, dtos: list[SeriesDTO]) -> list[LibraryItem]:
    delta = _count_fixer(request)
    items = []
    for dto in dtos:
        item = series_item(dto)
        item.book_count = max(0, dto.book_count + delta(dto))
        items.append(item)
    return items


def _cache(request: Request) -> ShuffleCache:
    cache: ShuffleCache | None = getattr(request.app.state, "stump_shuffle", None)
    if cache is None:
        cache = ShuffleCache()
        request.app.state.stump_shuffle = cache
    return cache


def _rating_of(request: Request, kind: str, id: str) -> int | None:
    return _ratings(request, kind, [id]).get(id)


def _ratings(request: Request, kind: str, ids: list[str]) -> dict[str, int]:
    """Ratings Pearlie keeps for Stump items (Stump has no rating field)."""
    if not ids:
        return {}
    conn = connect(request.app.state.settings.db_path)
    try:
        marks = ",".join("?" * len(ids))
        rows = conn.execute(
            f"SELECT item_id, rating FROM stump_ratings WHERE kind = ? AND item_id IN ({marks})",
            [kind, *ids],
        ).fetchall()
    finally:
        conn.close()
    return {r["item_id"]: r["rating"] for r in rows}


def _store_rating(request: Request, kind: str, id: str, rating: int | None) -> None:
    conn = connect(request.app.state.settings.db_path)
    try:
        if rating is None:
            conn.execute("DELETE FROM stump_ratings WHERE kind = ? AND item_id = ?", (kind, id))
        else:
            conn.execute(
                "INSERT INTO stump_ratings (kind, item_id, rating) VALUES (?, ?, ?) "
                "ON CONFLICT (kind, item_id) DO UPDATE SET rating = excluded.rating",
                (kind, id, rating),
            )
        conn.commit()
    finally:
        conn.close()


def _rated(request: Request, kind: str, items: list[LibraryItem]) -> list[LibraryItem]:
    ratings = _ratings(request, kind, [i.id for i in items])
    for item in items:
        item.rating = ratings.get(item.id)
    return items


def _random_page(
    request: Request,
    kind: str,
    list_fn: Callable[[int, int, str, str], PageResult],
    mapper: Callable[[Any], LibraryItem],
    page: int,
    page_size: int,
    q: str,
    seed: int | None,
    favorite: bool | None,
) -> Page[LibraryItem]:
    seed_val = seed if seed is not None else secrets.randbelow(10**8)
    cache = _cache(request)
    key = (kind, q, seed_val)
    cached = cache.get(key)
    if cached is None:
        try:
            all_dtos, truncated = fetch_all(
                lambda p0, size: _as_reply(list_fn(p0 + 1, size, q, SORT_CREATED_DESC))
            )
        except BookServerError as e:
            raise _up(e) from None
        ordered = shuffled(all_dtos, seed_val)
        cache.put(key, ordered, truncated)
    else:
        ordered, truncated = cached
    pages = pages_for(len(ordered), page_size)
    page = clamp_page(page, pages)
    chunk, next_page = page_slice(ordered, page, page_size)
    notice: Problem | None
    if truncated:
        notice = Problem(
            code="list_truncated",
            message="Random covers only the first 20000 items of this library",
        )
    else:
        notice = _ignored_notice("newest", favorite)
    return Page[LibraryItem](
        items=_rated(
            request,
            kind,
            _series_items(request, _visible(request, chunk))
            if kind == "series"
            else [mapper(r) for r in _visible(request, chunk)],
        ),
        page=page,
        page_size=page_size,
        pages=pages,
        total=len(ordered),
        next_page=next_page,
        notice=notice,
        seed=seed_val,
    )


def _as_reply(res: PageResult) -> dict:
    """Shape a `PageResult` for `fetch_all` (0-based page index, content/last)."""
    return {"content": res.items, "last": res.last}


def _ignored_notice(sort: str, favorite: bool | None) -> Problem | None:
    parts: list[str] = []
    if sort == "rating":
        parts.append(f"sort={sort}")
    if favorite is not None:
        parts.append(f"favorite={str(favorite).lower()}")
    if not parts:
        return None
    return Problem(
        code="option_ignored",
        message=f"Ignored: {', '.join(parts)} (not supported for Stump)",
    )


def fetch_book_page(
    fetch: Callable[[int, int], PageResult], page: int, page_size: int
) -> tuple[PageResult, int, int]:
    """Fetch a 1-based page; past the end, serve the last page."""
    reply = fetch(page, page_size)
    pages = pages_for(reply.total_items, page_size)
    if page > max(pages, 1):
        served = clamp_page(page, pages)
        reply = fetch(served, page_size)
    else:
        served = page
    return (reply, pages, served)


@router.get("/library/stump/series", response_model=Page[LibraryItem])
def list_stump_series(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=1, le=200),
    q: str = Query(""),
    sort: str = Query("newest", pattern="newest|rating|random"),
    favorite: bool | None = Query(None),
    seed: int | None = Query(None, ge=0, lt=10**8),
) -> Page[LibraryItem]:
    server = book_server_of(request.app)
    page_size = clamp_page_size("stump_series", page_size)
    if sort == "random":
        return _random_page(
            request, "series", server.list_series, series_item, page, page_size, q, seed, favorite
        )
    try:
        reply, pages, served = fetch_book_page(
            lambda p, size: server.list_series(p, size, q, SORT_CREATED_DESC), page, page_size
        )
    except BookServerError as e:
        raise _up(e) from None
    return Page[LibraryItem](
        items=_rated(request, "series", _series_items(request, _visible(request, reply.items))),
        page=served,
        page_size=page_size,
        pages=pages,
        total=reply.total_items,
        next_page=served + 1 if not reply.last else None,
        notice=_ignored_notice(sort, favorite),
    )


@router.get("/library/stump/books", response_model=Page[LibraryItem])
def list_stump_books(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=1, le=200),
    q: str = Query(""),
    sort: str = Query("newest", pattern="newest|rating|random"),
    favorite: bool | None = Query(None),
    seed: int | None = Query(None, ge=0, lt=10**8),
) -> Page[LibraryItem]:
    server = book_server_of(request.app)
    page_size = clamp_page_size("stump_books", page_size)
    if sort == "random":
        return _random_page(
            request, "books", server.list_books, book_item, page, page_size, q, seed, favorite
        )
    try:
        reply, pages, served = fetch_book_page(
            lambda p, size: server.list_books(p, size, q, SORT_CREATED_DESC), page, page_size
        )
    except BookServerError as e:
        raise _up(e) from None
    return Page[LibraryItem](
        items=_rated(request, "books", [book_item(r) for r in _visible(request, reply.items)]),
        page=served,
        page_size=page_size,
        pages=pages,
        total=reply.total_items,
        next_page=served + 1 if not reply.last else None,
        notice=_ignored_notice(sort, favorite),
    )


def _apply_safe_tags(request: Request, detail: LibraryItemDetail) -> None:
    safe, allow_blurred = resolve_safe(request, None)
    if not safe or allow_blurred:
        return
    rules = load_rules(request.app.state.settings.db_path)
    detail.tags = visible_tags(detail.tags, rules, safe, allow_blurred)
    detail.inherited_tags = visible_tags(detail.inherited_tags, rules, safe, allow_blurred)


@router.get("/library/series/{id}")
def get_series(request: Request, id: str):
    _check_id(request, id)
    _hide_trashed(request, id)
    server = book_server_of(request.app)
    try:
        series = server.get_series(id)
        books, truncated = server.series_books(id)
    except BookServerError as e:
        raise _up(e) from None
    if series.deleted:
        raise ApiError(404, "not_found", "Item not found")
    books = _visible(request, books)
    detail = series_detail(series, books, truncated)
    detail.book_count = max(0, series.book_count + _count_fixer(request)(series))
    detail.pending_moves = request.app.state.trash.pending_moves()
    try:
        libs = server.list_libraries()
        detail.can_edit = bool(books) and not is_oneshots_series(series, libs)
    except BookServerError:
        detail.can_edit = False
    detail.rating = _rating_of(request, "series", id)
    _apply_safe_tags(request, detail)
    return detail


@router.get("/library/books/{id}")
def get_book(request: Request, id: str):
    _check_id(request, id)
    _hide_trashed(request, id)
    server = book_server_of(request.app)
    try:
        book = server.get_book(id)
    except BookServerError as e:
        raise _up(e) from None
    if book.deleted:
        raise ApiError(404, "not_found", "Item not found")
    detail = book_detail(book)
    detail.rating = _rating_of(request, "books", id)
    _apply_safe_tags(request, detail)
    return detail


@router.patch("/library/series/{id}")
def patch_series(request: Request, id: str, body: PatchBody):
    return _patch(request, "series", id, body)


@router.patch("/library/books/{id}")
def patch_book(request: Request, id: str, body: PatchBody):
    return _patch(request, "books", id, body)


def _with_hidden_tags(request: Request, current: list[str], sent: list[str]) -> list[str]:
    """Add back the tags that safe mode hid from the client, so a tag edit keeps them."""
    safe, allow_blurred = resolve_safe(request, None)
    if not safe or allow_blurred:
        return sent
    rules = load_rules(request.app.state.settings.db_path)
    shown = {t.name for t in visible_tags([Tag(name=t) for t in current], rules, safe, False)}
    return sent + [t for t in current if t not in shown and t not in sent]


def _patch(request: Request, kind: Kind, id: str, body: PatchBody):
    _check_id(request, id)
    # Pearlie stores the rating itself, so only the favorite check applies here.
    check_patch("Stump", body.model_copy(update={"rating": None}))
    if body.tags is not None:
        for t in body.tags:
            if not t or len(t) > 64:
                raise ApiError(422, "invalid_tag", "Bad tag", field="tags")
    server = book_server_of(request.app)
    try:
        current = server.get_series(id) if kind == "series" else server.get_book(id)
        if body.tags is not None:
            server.set_tags(kind, id, _with_hidden_tags(request, current.tags, body.tags))
    except BookServerError as e:
        raise _up(e) from None
    if "rating" in body.model_fields_set:
        _store_rating(request, kind, id, body.rating)
    if kind == "series":
        return get_series(request, id)
    return get_book(request, id)


def _delete(request: Request, plural: str, id: str) -> TrashResult:
    _check_id(request, id)
    store = request.app.state.trash
    try:
        row = stump_trash_of(request).delete(plural, id)
    except TrashError as e:
        raise ApiError(e.status, e.code, e.message) from None
    return result_of(row, store.retention_days())


@router.delete("/library/series/{id}")
def delete_series(request: Request, id: str) -> TrashResult:
    return _delete(request, "series", id)


@router.delete("/library/books/{id}")
def delete_book(request: Request, id: str) -> TrashResult:
    return _delete(request, "books", id)


@router.post("/library/stump/books/{id}/progress", response_model=ProgressResult)
def set_progress(request: Request, id: str, body: ProgressBody) -> ProgressResult:
    _check_id(request, id)
    server = book_server_of(request.app)
    try:
        book = server.get_book(id)
    except BookServerError as e:
        raise _up(e) from None
    pages_count = book.page_count
    page = body.page
    if not (0 <= page <= pages_count):  # page 0 marks the book unread
        raise ApiError(422, "invalid", "Page out of range", field="page")
    completed = page >= pages_count > 0
    try:
        server.set_progress(id, page, completed)
    except BookServerError as e:
        raise _up(e) from None
    return ProgressResult(page=page, completed=completed)


def _mover(request: Request):  # noqa: ANN202
    return stump_trash_of(request).mover


def _move_error(e: MoveError) -> ApiError:
    return ApiError(e.status, e.code, e.message)


@router.post("/library/stump/series/{id}/remove-books", response_model=RemoveBooksResult)
def remove_books(request: Request, id: str, body: RemoveBooksBody) -> dict:
    """Move books out of a series to the Oneshots folder or another series (undoable)."""
    _check_id(request, id)
    to = body.to
    if to.kind == "series" and not (to.series_id and _ID_RE.fullmatch(to.series_id)):
        raise ApiError(422, "invalid", "Bad destination series")
    try:
        return _mover(request).remove_books(id, body.book_ids, to.model_dump())
    except MoveError as e:
        raise _move_error(e) from None


@router.post("/library/stump/moves/{group}/undo", response_model=UndoMoveResult)
def undo_move(request: Request, group: str) -> dict:
    if not _ID_RE.fullmatch(group):
        raise ApiError(404, "not_found", "Move not found or expired")
    try:
        result = _mover(request).undo(group)
    except MoveError as e:
        raise _move_error(e) from None
    series_suggest.reopen_group(request.app.state.settings.db_path, group)
    return result


@router.get("/library/stump/series/{id}/move-targets", response_model=MoveTargets)
def move_targets(
    request: Request,
    id: str,
    q: str = Query("", max_length=200),
    limit: int = Query(30, ge=1, le=50),
    book_ids: str = Query("", max_length=1000),
) -> MoveTargets:
    _check_id(request, id)
    server = book_server_of(request.app)
    picked = [b for b in book_ids.split(",") if _ID_RE.fullmatch(b)][:50]
    ranked: list[tuple[SeriesDTO, bool]] | None = None
    try:
        source = server.get_series(id)
        libs = server.list_libraries()
        lib = next((x for x in libs if x.id == source.library_id), None)
        found: list[SeriesDTO] = []
        if not q.strip():
            cache = getattr(request.app.state, "series_meta", None)
            if cache is None:
                cache = request.app.state.series_meta = SeriesMetaCache()
            oneshot_ids = {
                d.id for d in cache.get(server, source.library_id) if is_oneshots_series(d, libs)
            }
            ranked = suggest(
                server,
                cache,
                source,
                picked,
                limit,
                request.app.state.trash.stump_owned_ids() | oneshot_ids,
                recent_ids(request.app.state.settings.db_path),
            )
        for page in range(1, 6) if ranked is None else ():
            reply = server.list_series(page, 100, q.strip(), SORT_CREATED_DESC, source.library_id)
            found += [
                d
                for d in _visible(request, reply.items)
                if d.id != id and not is_oneshots_series(d, libs)
            ]
            if reply.last or (q.strip() and len(found) >= limit):
                break
    except BookServerError as e:
        raise _up(e) from None
    found.sort(key=lambda d: d.title.casefold())
    name = oneshots_server_path(lib) if lib else None
    if ranked is not None:
        items = _series_items(request, [s for s, _ in ranked])
        matched = [m for _, m in ranked]
    else:
        items = _series_items(request, found[:limit])
        matched = [True] * len(items)
    return MoveTargets(
        oneshots=OneshotsTarget(
            available=bool(name), name=name.rsplit("/", 1)[-1] if name else None
        ),
        series=[
            MoveTarget(
                id=i.id,
                title=i.title,
                thumb_url=i.thumb_url,
                book_count=i.book_count or 0,
                matched=m,
            )
            for i, m in zip(items, matched, strict=True)
        ],
        suggested=ranked is not None,
        pending_moves=request.app.state.trash.pending_moves(),
    )


# -- series check (D-61 G3) -------------------------------------------------------------


def _scan_of(request: Request) -> series_scan.SeriesScan:
    scan = getattr(request.app.state, "series_scan", None)
    if scan is None:
        scan = request.app.state.series_scan = series_scan.SeriesScan(
            request.app.state.settings.db_path
        )
    return scan


def _suggestion(row: dict) -> Suggestion:
    meta = row["meta"]
    target = meta.get("target") or {}
    return Suggestion(
        id=row["id"],
        verdict="SURE" if row["verdict"] == "SURE" else "UNSURE",
        score=round(row["score"], 2),
        kind="merge_series" if row["target_kind"] == "merge_series" else "move_book",
        state=row["state"],
        books=[
            SuggestionBook(
                id=b["id"], title=b["title"], thumb_url=f"/api/media/stump/books/{b['id']}/thumb"
            )
            for b in meta.get("books", [])
        ],
        target=SuggestionTarget(
            id=row["target_id"],
            title=target.get("title") or row["target_folder"],
            book_count=target.get("book_count", 0),
        ),
        reasons=list(meta.get("reasons", [])),
        left=meta.get("left", 0),
        scanned_at=meta.get("scanned_at"),
    )


def _suggest_error(e: series_scan.SuggestError) -> ApiError:
    return ApiError(e.status, e.code, e.message)


@router.get("/library/stump/suggestions", response_model=SuggestionList)
def list_suggestions(
    request: Request,
    state: str = Query("pending", pattern="^(pending|rejected|stale)$"),
    limit: int = Query(50, ge=1, le=200),
) -> SuggestionList:
    db = request.app.state.settings.db_path
    rows = series_suggest.suggestion_rows(db, state, limit)
    if state == "pending":
        rows = [r for r in rows if r["book_id"] and r["target_id"]]  # a scan fills the ids
    return SuggestionList(
        items=[_suggestion(r) for r in rows],
        scan=SeriesScanInfo(**_scan_of(request).info()),
        rejected_count=len(series_suggest.suggestion_rows(db, "rejected", 1000)),
    )


@router.post("/library/stump/suggestions/scan", status_code=202, response_model=SeriesScanStarted)
def start_scan(request: Request) -> SeriesScanStarted:
    scan = _scan_of(request)
    server = book_server_of(request.app)
    if not scan.start(server, request.app.state.trash.stump_owned_ids):
        raise ApiError(409, "scan_busy", "A check is already running")
    return SeriesScanStarted(scan=SeriesScanInfo(**scan.info()))


@router.post("/library/stump/suggestions/{sid}/accept", response_model=SuggestionAccepted)
def accept_suggestion(request: Request, sid: int) -> dict:
    try:
        return series_scan.accept(
            book_server_of(request.app),
            _mover(request),
            request.app.state.settings.db_path,
            sid,
        )
    except series_scan.SuggestError as e:
        raise _suggest_error(e) from None


@router.post("/library/stump/suggestions/{sid}/reject", status_code=204)
def reject_suggestion(request: Request, sid: int) -> None:
    try:
        series_scan.reject(request.app.state.settings.db_path, sid)
    except series_scan.SuggestError as e:
        raise _suggest_error(e) from None


@router.post("/library/stump/suggestions/{sid}/restore", status_code=204)
def restore_suggestion(request: Request, sid: int) -> None:
    try:
        series_scan.restore(request.app.state.settings.db_path, sid)
    except series_scan.SuggestError as e:
        raise _suggest_error(e) from None
