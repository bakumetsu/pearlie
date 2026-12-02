from uuid import uuid4

from fastapi import APIRouter, Depends, Query

from app.api.errors import ApiError
from app.fixtures.scenarios import active, slow_dependency
from app.fixtures.store import store
from app.models import (
    LibraryItem,
    LibraryItemDetail,
    MovedBook,
    MoveTargets,
    Page,
    PatchBody,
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
    TrashResult,
    UndoMoveResult,
)

router = APIRouter(prefix="/api", dependencies=[Depends(slow_dependency)])

KINDS: dict[str, str] = {
    "stump/series": "series",
    "stump/books": "books",
}


for _p, _k in KINDS.items():

    def _factory(path: str = _p, kinds: str = _k):
        @router.get(f"/library/{path}")
        def handler(
            page: int = Query(1, ge=1),
            page_size: int = Query(60, ge=1, le=200),
            q: str = "",
            sort: str = Query("newest", pattern="^(newest|rating|random)$"),
            favorite: bool | None = None,
        ) -> Page[LibraryItem]:
            """List library items."""
            if active("empty"):
                return Page(items=[], page=page, page_size=page_size, total=0, next_page=None)
            result = store.list_library(kinds, page, page_size, q, sort, favorite)
            if result is None:
                raise ApiError(404, "not_found", "Not found")
            return result

        return handler

    _factory()


def _detail_routes(kind: str) -> None:

    @router.get(f"/library/{kind}/{{id}}")
    def get_item(id: str) -> LibraryItemDetail:
        """Get a single library item by id."""
        result = store.library_detail(kind, id)
        if result is None:
            raise ApiError(404, "not_found", "Item not found")
        return result

    @router.patch(f"/library/{kind}/{{id}}")
    def patch_item(id: str, body: PatchBody) -> LibraryItemDetail:
        """Update rating, favorite, or tags on an item."""
        if active("errors"):
            raise ApiError(502, "upstream_error", "Stash returned 502")
        rating_set = "rating" in body.model_fields_set
        try:
            result = store.patch(kind, id, rating_set, body.rating, body.favorite, body.tags)
        except ValueError:
            raise ApiError(422, "invalid_tag", "Bad tag", field="tags") from None
        if result is None:
            raise ApiError(404, "not_found", "Item not found")
        return result

    @router.delete(f"/library/{kind}/{{id}}")
    def delete_item(id: str) -> TrashResult:
        """Move an item to trash."""
        result = store.delete(kind, id)
        if result is None:
            raise ApiError(404, "not_found", "Item not found")
        return result


for _kind in ("series", "books"):
    _detail_routes(_kind)


@router.post("/library/stump/books/{id}/progress")
def set_progress(id: str, body: ProgressBody) -> ProgressResult:
    """Update reading progress for a book."""
    result = store.set_progress(id, body.page)
    if result is None:
        raise ApiError(404, "not_found", "Item not found")
    return result


@router.post("/library/stump/series/{id}/remove-books", response_model=RemoveBooksResult)
def remove_books(id: str, body: RemoveBooksBody) -> dict:
    """Move books out of a series (demo data)."""
    result = store.remove_books(id, body.book_ids, body.to.model_dump())
    if result is None:
        raise ApiError(404, "not_found", "Item not found")
    return result


@router.post("/library/stump/moves/{group}/undo")
def undo_move(group: str) -> UndoMoveResult:
    result = store.undo_move(group)
    if result is None:
        raise ApiError(404, "not_found", "Move not found or expired")
    return result


@router.get("/library/stump/series/{id}/move-targets")
def move_targets(
    id: str,
    q: str = "",
    limit: int = Query(30, ge=1, le=50),
    book_ids: str = Query("", max_length=1000),
) -> MoveTargets:
    result = store.move_targets(id, q, limit, [b for b in book_ids.split(",") if b])
    if result is None:
        raise ApiError(404, "not_found", "Item not found")
    return result


def _suggestion(row: dict) -> Suggestion:
    return Suggestion(
        id=row["id"],
        verdict=row["verdict"],
        score=row["score"],
        kind=row["kind"],
        state=row["state"],
        books=[
            SuggestionBook(id=i, title=t, thumb_url=f"/api/media/stump/books/{i}/thumb")
            for i, t in zip(row["book_ids"], row["titles"], strict=True)
        ],
        target=SuggestionTarget(**row["target"]),
        reasons=row["reasons"],
        left=row["left"],
    )


@router.get("/library/stump/suggestions", response_model=SuggestionList)
def list_suggestions(
    state: str = Query("pending", pattern="^(pending|rejected|stale)$"),
    limit: int = Query(50, ge=1, le=200),
) -> SuggestionList:
    rows = store.suggestion_list(state)[:limit]
    return SuggestionList(
        items=[_suggestion(r) for r in rows],
        scan=SeriesScanInfo(state=store.scan_state, done=1, total=1),  # type: ignore[arg-type]
        rejected_count=len(store.suggestion_list("rejected")),
    )


@router.post("/library/stump/suggestions/scan", status_code=202, response_model=SeriesScanStarted)
def start_scan() -> SeriesScanStarted:
    store.scan_state = "done"
    return SeriesScanStarted(scan=SeriesScanInfo(state="done", done=1, total=1))


@router.post("/library/stump/suggestions/{sid}/accept", response_model=SuggestionAccepted)
def accept_suggestion(sid: int) -> SuggestionAccepted:
    row = store.suggestion_set(sid, ("pending",), "accepted")
    if row is None:
        raise ApiError(404, "not_found", "Suggestion not found")
    moved = [
        MovedBook(book_id=b, new_series_id=row["target"]["id"], title=t)
        for b, t in zip(row["book_ids"], row["titles"], strict=True)
    ]
    return SuggestionAccepted(group=uuid4().hex, moved=moved, failed=[], series_emptied=False)


@router.post("/library/stump/suggestions/{sid}/reject", status_code=204)
def reject_suggestion(sid: int) -> None:
    if store.suggestion_set(sid, ("pending", "stale"), "rejected") is None:
        raise ApiError(404, "not_found", "Suggestion not found")


@router.post("/library/stump/suggestions/{sid}/restore", status_code=204)
def restore_suggestion(sid: int) -> None:
    if store.suggestion_set(sid, ("rejected",), "pending") is None:
        raise ApiError(404, "not_found", "Suggestion not found")
