"""Plan where a Stump save goes: existing folders, name index, oneshots dir."""

from __future__ import annotations

import os
import posixpath
import re
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from app.bookserver.base import LibraryDTO
from app.library.series_suggest import Possible
from app.targets.destinations import to_stash_path
from app.targets.placement_name import ParsedName, parse_name
from app.targets.series_match import V_SURE, V_UNSURE, BookFacts, Candidate, book_facts, decide

MAX_ENTRIES = 50_000
CACHE_TTL_S = 30.0
# Stump libraries JSON field; confirmed from Stump LibraryDto.kt (T-198), keep it in one place.
ONESHOTS_FIELD = "oneshotsDirectory"
# Backslash must go too ("\|" in a raw class only escapes the pipe), plus control chars.
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_FOLDER_AUTHOR_RE = re.compile(r"^(\[[^\]]+\])\s*(.*)$")


def clean_folder_name(name: str) -> str:
    """The Sort-Doujin folder name rule: drop bad chars, trim '. ', default name."""
    cleaned = _BAD_CHARS.sub("", name.strip()).rstrip(". ")
    return cleaned or "Grouped_Series"


def series_folder_name(author: str, root: str) -> str:
    return clean_folder_name(f"{author} {root}".strip())


@dataclass(frozen=True)
class OneshotsDir:
    name: str | None
    notice: str | None = None  # "oneshots_not_set" when name is None


def oneshots_dir_name(
    libraries: Iterable[dict],
    series_root: str,
    prefix_pearlie: str = "",
    prefix_stump: str = "",
) -> OneshotsDir:
    """Read ``oneshotsDirectory`` (a folder NAME) of the library holding *series_root*.

    *series_root* is a Pearlie path; it is mapped to the Stump path first.
    """
    stump_path = posixpath.normpath(to_stash_path(series_root, prefix_pearlie, prefix_stump))
    best: dict | None = None
    best_len = -1
    for lib in libraries:
        root = posixpath.normpath(str(lib.get("root", "")))
        if stump_path == root or stump_path.startswith(root.rstrip("/") + "/"):
            if len(root) > best_len:
                best, best_len = lib, len(root)
    raw = best.get(ONESHOTS_FIELD) if best else None
    name = raw.strip() if isinstance(raw, str) else ""
    if name.startswith("/"):  # Stump: a leading "/" only anchors the match
        name = name[1:]
    if not name or name.startswith(".") or ".." in name or "/" in name or "\\" in name:
        return OneshotsDir(None, "oneshots_not_set")
    return OneshotsDir(name)


@dataclass(frozen=True)
class NameIndex:
    # author tag (lowercase, "" for none) -> sanitized root (lowercase) -> real folder name
    series: dict[str, dict[str, str]] = field(default_factory=dict)
    # author tag (lowercase) -> list of (sanitized root lowercase, file name)
    oneshots: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    too_large: bool = False
    # engine candidates: series folders (key = folder name) and oneshots (key = "o:" + file name)
    cands: tuple[Candidate, ...] = ()


ONESHOT_KEY = "o:"


def _scan(path: Path) -> list[os.DirEntry] | None:
    """List *path*; None when it is missing or over the cap."""
    out: list[os.DirEntry] = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                out.append(entry)
                if len(out) > MAX_ENTRIES:
                    return None
    except OSError:
        return []
    return out


def _split_folder(name: str) -> tuple[str, str]:
    m = _FOLDER_AUTHOR_RE.match(name)
    return (m.group(1), m.group(2)) if m else ("", name)


def build_index(
    series_root: Path,
    oneshots_name: str | None,
    authors_for: Callable[[list[str]], dict[str, list[str]]] | None = None,
) -> NameIndex:
    """Scan the series root (folders) and the oneshots folder (files) once each.

    A oneshot file name has no [author]; *authors_for* gets those file names and returns
    file name -> author names (Stump metadata). Called once, and only when needed.
    """
    series: dict[str, dict[str, str]] = {}
    oneshots: dict[str, list[tuple[str, str]]] = {}
    cands: dict[str, Candidate] = {}
    entries = _scan(series_root)
    if entries is None:
        return NameIndex(too_large=True)
    for e in sorted(entries, key=lambda d: d.name):
        if not e.is_dir() or e.name == oneshots_name:
            continue
        author, root = _split_folder(e.name)
        # Two folders can clean to one key; the first by name wins, deterministically.
        series.setdefault(author.lower(), {}).setdefault(clean_folder_name(root).lower(), e.name)
        cands[e.name] = Candidate(e.name, (book_facts(e.name, key=f"folder:{e.name}"),))
    if oneshots_name:
        files = _scan(series_root / oneshots_name)
        if files is None:
            return NameIndex(series, {}, too_large=True, cands=tuple(cands.values()))
        parsed = [(f.name, parse_name(Path(f.name).stem)) for f in files if f.is_file()]
        known: dict[str, list[str]] = {}
        bare = [name for name, p in parsed if not p.author]
        if bare and authors_for is not None:
            known = authors_for(bare)
        for name, p in parsed:
            entry = (clean_folder_name(p.root).lower(), name)
            keys = [p.author.lower()]
            if not p.author:
                keys += {f"[{a.strip()}]".lower() for a in known.get(name, []) if a.strip()}
            for key in keys:
                oneshots.setdefault(key, []).append(entry)
            tag = next((k for k in keys if k), "")
            ckey = ONESHOT_KEY + name
            if ckey not in cands:
                facts = book_facts(f"{tag} {Path(name).stem}".strip(), key=f"file:{name}")
                cands[ckey] = Candidate(ckey, (facts,))
    return NameIndex(series, oneshots, cands=tuple(cands.values()))


class IndexCache:
    """Per-folder NameIndex cache; dropped after Pearlie places or moves a file."""

    def __init__(self, ttl: float = CACHE_TTL_S, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl
        self._clock = clock
        self._items: dict[tuple[str, str | None], tuple[float, NameIndex]] = {}

    def get(
        self,
        series_root: Path,
        oneshots_name: str | None,
        authors_for: Callable[[list[str]], dict[str, list[str]]] | None = None,
    ) -> NameIndex:
        key = (str(series_root), oneshots_name)
        hit = self._items.get(key)
        if hit and self._clock() - hit[0] < self._ttl:
            return hit[1]
        index = build_index(series_root, oneshots_name, authors_for)
        self._items[key] = (self._clock(), index)
        return index

    def invalidate(self) -> None:
        self._items.clear()


@dataclass(frozen=True)
class Plan:
    kind: str  # "series" | "oneshot"
    series: str | None  # root to write as ComicInfo Series
    number: str
    folder: str | None  # series folder name (series only)
    via: str  # folder | new | absorb | oneshot_pair | oneshot
    move_from: tuple[str, ...] = ()  # oneshot file names to move into the folder
    possible: Possible | None = None  # UNSURE: the series folder this oneshot may belong to


def make_plan(
    index: NameIndex,
    parsed: ParsedName,
    mode: str = "auto",
    oneshots_available: bool = True,
    facts: BookFacts | None = None,
    extra: Mapping[str, Sequence[BookFacts]] | None = None,
    rejected: Collection[tuple[str, str]] = frozenset(),
) -> Plan:
    """Decide series or oneshot. Absorb by whole-word prefix runs in mode ``suggest`` only.

    With *facts* (no exact root matched) the series engine decides: SURE joins, UNSURE gives a
    oneshot plus ``possible``. *extra* holds stored books by folder, *rejected* the V5 pairs.
    """
    akey = parsed.author.lower()
    root = parsed.root
    rkey = clean_folder_name(root).lower()
    folders = index.series.get(akey, {})
    ones = index.oneshots.get(akey, [])
    via = ""

    if rkey in folders:
        via = "folder"
    elif any(r == rkey for r, _ in ones):
        via = "oneshot_pair"
    elif mode == "suggest":
        cands = sorted(set(folders) | {r for r, _ in ones}, key=len)
        for cand in cands:
            if cand != rkey and rkey.startswith(cand) and rkey[len(cand) : len(cand) + 1].isspace():
                root = _split_folder(folders[cand])[1] if cand in folders else root[: len(cand)]
                rkey, via = cand, "absorb"
                break

    if not via and facts is not None:
        fuzzy = _fuzzy(index, parsed, facts, extra or {}, rejected, oneshots_available)
        if fuzzy is not None:
            return fuzzy

    if via or parsed.is_series:
        folder = folders.get(rkey) or series_folder_name(parsed.author, root)
        moves = tuple(name for r, name in ones if r == rkey)
        return Plan("series", root, parsed.number, folder, via or "new", moves)
    return Plan("oneshot", None, "", None, "oneshot")


def _fuzzy(
    index: NameIndex,
    parsed: ParsedName,
    facts: BookFacts,
    extra: Mapping[str, Sequence[BookFacts]],
    rejected: Collection[tuple[str, str]],
    oneshots_available: bool,
) -> Plan | None:
    """The engine's answer as a Plan, or None when it has none (today's rules go on)."""
    pool = [
        Candidate(c.key, (*c.books, *extra[c.key])) if c.key in extra else c for c in index.cands
    ]
    match = decide(facts, pool, rejected)
    if match is None:
        return None
    if match.verdict == V_SURE:
        if match.candidate_key.startswith(ONESHOT_KEY):
            name = match.candidate_key[len(ONESHOT_KEY) :]
            folder = series_folder_name(parsed.author, parsed.root)
            return Plan("series", parsed.root, parsed.number, folder, "oneshot_pair", (name,))
        folder = match.candidate_key
        root = _split_folder(folder)[1]
        return Plan("series", root, parsed.number, folder, "fuzzy")
    if (
        match.verdict == V_UNSURE
        and oneshots_available
        and not match.candidate_key.startswith(ONESHOT_KEY)
    ):
        possible = Possible(match.candidate_key, match.score, match.signals, match.reasons)
        return Plan("oneshot", None, "", None, "possible", possible=possible)
    return None


def oneshots_dir_of(
    libraries: Iterable[LibraryDTO],
    series_root: str,
    prefix_pearlie: str = "",
    prefix_stump: str = "",
) -> OneshotsDir:
    """`oneshots_dir_name` over book-server library DTOs."""
    libs = [{"root": lib.root, ONESHOTS_FIELD: lib.oneshots_dir} for lib in libraries]
    return oneshots_dir_name(libs, series_root, prefix_pearlie, prefix_stump)
