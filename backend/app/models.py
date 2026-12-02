"""Pydantic v2 models for the Pearlie backend API."""

from __future__ import annotations

from typing import Literal, TypeVar

from pydantic import BaseModel, Field

Kind = Literal["image", "video", "series", "book"]
WebSource = Literal["danbooru", "gelbooru", "rule34", "nhentai"]
Target = Literal["stash", "stump"]
SectionId = Literal[
    "stash_images",
    "stash_videos",
    "stump_books",
    "danbooru",
    "gelbooru",
    "rule34",
    "nhentai",
]
ViewSource = Literal[
    "stash_images",
    "stash_videos",
    "stump_series",
    "stump_books",
    "danbooru",
    "gelbooru",
    "rule34",
    "nhentai",
    "merged",
]
JobState = Literal[
    "queued", "running", "scan_wait", "verifying", "done", "failed", "needs_click", "skipped"
]
State = Literal["ok", "down", "not_configured"]
MappingTo = Literal[
    "stash_tag",
    "comicinfo:Tags",
    "comicinfo:Genre",
    "comicinfo:Writer",
    "comicinfo:Series",
]
Decision = Literal["allow", "warn", "reject", "require_missing"]
Layer = Literal["base", "reject", "require", "warn"]


class Tag(BaseModel):
    name: str
    scope: str | None = None


class Blur(BaseModel):
    tag: str


class Problem(BaseModel):
    code: str
    message: str


class SavedRef(BaseModel):
    kind: Kind
    id: str


class LibraryItem(BaseModel):
    kind: Kind
    id: str
    title: str
    thumb_url: str
    rating: int | None = Field(default=None, ge=1, le=5)
    favorite: bool = False
    tags: list[str] = Field(default_factory=list)
    width: int | None = None
    height: int | None = None
    duration_s: float | None = None
    preview_url: str | None = None
    studio: str | None = None
    date: str | None = None
    size_bytes: int | None = None
    file_name: str | None = None
    gif_url: str | None = Field(
        default=None,
        description="Image tiles only. Animated GIF to play in a grid tile; small GIFs only.",
    )
    page_count: int | None = None
    read_page: int | None = None
    book_count: int | None = None
    read_count: int | None = None
    blur: Blur | None = None
    added_at: str


class StreamOption(BaseModel):
    label: str
    mime: str
    url: str


class LibraryItemDetail(LibraryItem):
    tags: list[Tag] = Field(default_factory=list)
    author: str = Field(
        default="",
        description="Stump book or series. Author field, else title prefix; empty if unknown.",
    )
    inherited_tags: list[Tag] = Field(
        default_factory=list,
        description="Series detail only. Tags of its books that the series itself lacks.",
    )
    full_url: str | None = None
    stream_url: str | None = None
    mime: str | None = None
    video_codec: str | None = None
    fallback_streams: list[StreamOption] = Field(default_factory=list)
    stash_link: str | None = None
    books: list[LibraryItem] = Field(default_factory=list)
    notice: Problem | None = None
    source_url_text: str | None = None
    can_edit: bool = Field(
        default=False,
        description="Stump series detail only. True when books can be removed from the series.",
    )
    pending_moves: int = Field(
        default=0,
        description="Stump series detail only. Book moves the library scan has not finished.",
    )
    page_url: str | None = Field(
        default=None,
        description=(
            "Book detail only. URL template with a "
            "literal {n} placeholder for the 1-based "
            "page number, e.g. /api/media/stump/books/7/"
            "pages/{n}. Replace {n} to get a page image."
        ),
    )
    page_thumb_url: str | None = Field(
        default=None,
        description=(
            "Book detail only. URL template with a "
            "literal {n} placeholder for the 1-based "
            "page number, e.g. /api/media/stump/books/7/"
            "pages/{n}/thumb. Replace {n} to get a "
            "small page thumbnail."
        ),
    )


class MoveTo(BaseModel):
    kind: Literal["oneshot", "series"]
    series_id: str | None = None


class RemoveBooksBody(BaseModel):
    book_ids: list[str] = Field(min_length=1, max_length=50)
    to: MoveTo


class MovedBook(BaseModel):
    book_id: str
    new_series_id: str
    title: str


class MoveFailed(BaseModel):
    book_id: str
    code: str


class RemoveBooksResult(BaseModel):
    group: str
    moved: list[MovedBook]
    failed: list[MoveFailed]
    series_emptied: bool


class RestoredBook(BaseModel):
    book_id: str
    series_id: str


class UndoMoveResult(BaseModel):
    restored: list[RestoredBook]
    failed: list[MoveFailed]


class MoveTarget(BaseModel):
    id: str
    title: str
    thumb_url: str | None = None
    book_count: int = 0
    matched: bool = True


class OneshotsTarget(BaseModel):
    available: bool
    name: str | None = None


class MoveTargets(BaseModel):
    oneshots: OneshotsTarget
    series: list[MoveTarget]
    suggested: bool = False
    pending_moves: int = 0


class WebItem(BaseModel):
    source: WebSource
    post_id: str
    thumb_url: str
    preview_url: str
    media_kind: Literal["image", "video"] = "image"  # what preview_url serves; set by the backend
    title: str | None = None
    tags: list[Tag] = Field(default_factory=list)
    width: int
    height: int
    page_count: int | None = None
    target: Target
    saveable: bool = True  # false while the source's target has no save path (no Save button)
    saved: SavedRef | None = None
    owned: bool = False  # saved to Stash: the viewer shows the library icon
    blur: Blur | None = None
    gif_url: str | None = Field(
        default=None,
        description="Animated GIF to play in a grid tile; GIFs of known, small size only.",
    )


class WebBook(BaseModel):
    """nhentai gallery for the web book page (title parsed by the backend)."""

    title: str | None = None
    title_main: str
    title_sub: str | None = None
    name_lines: list[str] = Field(
        default_factory=list,
        description="Name lines, Latin first, its Latin twin second, kana or Han last (max 3).",
    )
    artist: str | None = None
    circle: str | None = None
    event: str | None = None
    language: str | None = None
    translator: str | None = None
    tags: dict[str, list[str]] = Field(default_factory=dict)
    page_count: int
    page_url: str = Field(description="URL template with a literal {n} (1-based page number).")
    page_thumb_url: str = Field(description="Like page_url, for the page thumbnail.")
    item: WebItem


class PageStats(BaseModel):
    megapixels: float | None = None
    size_bytes: int | None = None


ViewMode = Literal["grid", "wall", "masonry", "list"]


class ViewSettingBody(BaseModel):
    mode: str
    per_page: int
    zoom: int


class ViewSettingItem(BaseModel):
    mode: ViewMode
    per_page: int
    zoom: int
    per_page_options: list[int]
    per_page_max: int
    modes: list[ViewMode]


class ViewSettings(BaseModel):
    sources: dict[str, ViewSettingItem]


class Section(BaseModel):
    id: SectionId
    title: str
    total: int | None = None
    pages: int | None = None
    stats: PageStats | None = None
    page_size: int | None = None
    items: list[LibraryItem | WebItem] = Field(default_factory=list)
    hidden: int = 0
    next_page: int | None = None
    error: Problem | None = None
    notice: Problem | None = None  # a filter was applied locally or dropped; results still valid


MergedState = Literal["ok", "empty", "pending", "rate_limited", "error"]


class MergedSite(BaseModel):
    """What one rail site gave the merged Discover row."""

    id: WebSource
    title: str
    state: MergedState
    count: int = 0  # posts this site gave the row, after rules and dedupe; not shown
    message: str | None = None  # the site's own Problem message; no secrets


class MergedRow(BaseModel):
    """First page of every rail site, mixed in turns."""

    items: list[WebItem] = Field(default_factory=list)
    sites: list[MergedSite] = Field(default_factory=list)  # rail order
    hidden: int = 0  # posts removed by rules or safe mode, all sites
    pending: bool = False  # a site is still running; poll again


class MergedPage(BaseModel):
    """One page of the mixed See all list: page N of every rail site, interleaved."""

    items: list[WebItem] = Field(default_factory=list)
    page: int = 1
    next_page: int | None = None  # None when no site gave posts; the total is not known
    sites: list[MergedSite] = Field(default_factory=list)  # rail order


class SourceFilters(BaseModel):
    """What the order/rating/per-page toolbar may offer for one source."""

    search: bool = True  # the source can take a search
    order: list[str] = Field(default_factory=list)
    rating: list[str] = Field(default_factory=list)
    sort: list[str] = Field(default_factory=list)  # library sources only
    favorite: bool = False  # library sources only
    per_page_options: list[int] = Field(default_factory=list)
    per_page_max: int
    order_blocked_when: int | None = None  # Order is off when this many search words are set
    title_search: bool = False  # the source can search by title (title:"..." chip)
    title_exclude: bool = False  # ... and can exclude one (-title:"...")


class FiltersResponse(BaseModel):
    sources: dict[str, SourceFilters]


T = TypeVar("T")


class Page[T](BaseModel):
    items: list[T]
    page: int
    page_size: int
    total: int
    pages: int | None = None
    stats: PageStats | None = None
    next_page: int | None = None
    notice: Problem | None = None
    seed: int | None = None


class SearchResponse(BaseModel):
    query: str
    sections: list[Section] = Field(default_factory=list)


class Job(BaseModel):
    id: str
    source: WebSource
    post_id: str
    title: str
    thumb_url: str
    target: Target
    state: JobState
    progress: float = 0.0
    eta_s: float | None = None
    pages_done: int | None = None
    pages_total: int | None = None
    error: str | None = None
    error_code: str | None = None
    library_ref: SavedRef | None = None
    dest_path: str | None = None
    notices: list[Problem] = Field(default_factory=list)
    created_at: str
    finished_at: str | None = None


class JobList(BaseModel):
    items: list[Job] = Field(default_factory=list)


class PatchBody(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    favorite: bool | None = None
    tags: list[str] | None = None


class TrashItem(BaseModel):
    kind: Kind
    id: str
    title: str
    size_bytes: int | None = None
    group_id: str | None = None


class TrashResult(BaseModel):
    token: str
    expires_at: str
    retention_days: int
    item: TrashItem


class TrashList(BaseModel):
    items: list[TrashResult]
    retention_days: int


class RestoreResult(BaseModel):
    item: LibraryItem


class TrashBatchItem(BaseModel):
    kind: Kind
    id: str = Field(min_length=1, max_length=64)


class TrashBatchBody(BaseModel):
    items: list[TrashBatchItem] = Field(min_length=1, max_length=50)


class TrashBatchFailure(BaseModel):
    kind: Kind
    id: str
    code: str


class TrashBatchResult(BaseModel):
    group: str
    results: list[TrashResult]
    failed: list[TrashBatchFailure]


class TrashRestoreFailure(BaseModel):
    token: str
    code: str


class GroupRestoreResult(BaseModel):
    restored: list[RestoreResult]
    failed: list[TrashRestoreFailure]


class TrashEmptied(BaseModel):
    removed: int


class TrashPurgePreview(BaseModel):
    count: int


class TrashRoot(BaseModel):
    index: int
    stash_path: str
    state: Literal["ok", "not_reachable", "other_volume"]


class TrashStatus(BaseModel):
    roots: list[TrashRoot]


class TrashFolder(BaseModel):
    path: str
    source: Literal["env", "stored"]
    env_path: str
    state: Literal["ok", "missing", "not_writable"]
    items: int


class TrashFolderBody(BaseModel):
    path: str = ""


class ProgressBody(BaseModel):
    page: int


class ProgressResult(BaseModel):
    page: int
    completed: bool


PlacementKind = Literal["series", "oneshot"]


class PlacementBody(BaseModel):
    kind: PlacementKind


class SaveBody(BaseModel):
    source: WebSource
    post_id: str
    placement: PlacementBody | None = None


class SuggestionBook(BaseModel):
    id: str
    title: str
    thumb_url: str | None = None


class SuggestionTarget(BaseModel):
    id: str
    title: str
    book_count: int = 0


class Suggestion(BaseModel):
    id: int
    verdict: Literal["SURE", "UNSURE"]
    score: float
    kind: Literal["move_book", "merge_series"]
    state: Literal["pending", "rejected", "stale"]
    books: list[SuggestionBook]
    target: SuggestionTarget
    reasons: list[str]
    left: int = 0
    scanned_at: str | None = None


class SeriesScanInfo(BaseModel):
    state: Literal["idle", "running", "done", "error"]
    done: int = 0
    total: int = 0
    started_at: str | None = None
    partial: bool = False
    message: str | None = None


class SuggestionList(BaseModel):
    items: list[Suggestion]
    scan: SeriesScanInfo
    rejected_count: int = 0


class SeriesScanStarted(BaseModel):
    scan: SeriesScanInfo


class SuggestionAccepted(RemoveBooksResult):
    left: int = 0


class PossibleSeries(BaseModel):
    title: str
    folder: str
    score: float


class PlacementSuggestion(BaseModel):
    kind: PlacementKind
    series: str | None
    number: str | None
    joins_existing: bool
    moves_first: bool
    reason: str
    possible: PossibleSeries | None = None


class SaveAccepted(BaseModel):
    job_id: str


class ScenarioBody(BaseModel):
    name: str


class RuleMapping(BaseModel):
    pattern: str
    to: MappingTo


class BaseList(BaseModel):
    read_only: Literal[True] = True
    tags: list[str] = Field(default_factory=list)


class RulesBody(BaseModel):
    version: int
    base_list: BaseList
    reject: list[str] = Field(default_factory=list)
    warn: list[str] = Field(default_factory=list)
    require: list[str] = Field(default_factory=list)
    mapping: list[RuleMapping] = Field(default_factory=list)


class RulesPut(BaseModel):
    version: int
    reject: list[str] = Field(default_factory=list)
    warn: list[str] = Field(default_factory=list)
    require: list[str] = Field(default_factory=list)
    mapping: list[RuleMapping] = Field(default_factory=list)


class RejectTagBody(BaseModel):
    tag: str


class RejectAdded(BaseModel):
    added: bool
    version: int


class RejectRemoved(BaseModel):
    removed: bool
    version: int


class RulesTestBody(BaseModel):
    tags: list[str] = Field(default_factory=list)


class RulesTestResult(BaseModel):
    decision: Decision
    layer: Layer | None = None
    rule: str | None = None
    tag: str | None = None
    alias: str | None = None


class StashHealth(BaseModel):
    state: State
    version: str | None = None


class StumpHealth(BaseModel):
    state: State
    version: str | None = None


class Mount(BaseModel):
    name: str
    state: State


class Site(BaseModel):
    id: str
    state: State


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str = ""
    stash: StashHealth
    stump: StumpHealth
    db: Literal["ok", "error"] = "ok"
    mounts: list[Mount] = Field(default_factory=list)
    sites: list[Site] = Field(default_factory=list)


class DestinationItem(BaseModel):
    site: str
    folder: str


class Destinations(BaseModel):
    default_folder: str
    items: list[DestinationItem]
    sites: list[str] = Field(default_factory=list)
    library_paths: list[str] = Field(default_factory=list)
    library_error: str | None = None
    prefix_pearlie: str = ""
    prefix_stash: str = ""
    prefix_from_env: bool = True
    stump_sites: list[str] = Field(default_factory=list)
    stump_library_paths: list[str] = Field(default_factory=list)
    stump_library_error: str | None = None
    stump_oneshots_dir: str | None = None


class MappingBody(BaseModel):
    prefix_pearlie: str = ""
    prefix_stash: str = ""


class FolderBody(BaseModel):
    folder: str
