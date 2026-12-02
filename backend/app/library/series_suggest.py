"""Store for the series engine (D-61): signals of Pearlie's own saves and the suggestions.

Pearlie's own data only (rule 1): two small tables, no media, no ComicInfo copy.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.db import connect
from app.targets.series_match import BookFacts, PartInfo, book_facts

logger = logging.getLogger("pearlie.stump")

STALE_DAYS = 90


@dataclass(frozen=True)
class Possible:
    """An UNSURE verdict: the series folder a book may belong to."""

    folder: str
    score: float
    signals: dict[str, float | bool | None]
    reasons: tuple[str, ...] = ()


def _dump(values: Iterable[str]) -> str:
    return json.dumps(sorted(values), ensure_ascii=False)


def _load(raw: str) -> frozenset[str]:
    try:
        data = json.loads(raw)
    except ValueError:
        return frozenset()
    return frozenset(str(v) for v in data) if isinstance(data, list) else frozenset()


def write_signals(
    db_path: Path, source: str, post_id: str, facts: BookFacts, folder: str | None
) -> None:
    """Store the facts of a saved book (1:1 with saved_items). *folder* is "" for a oneshot."""
    part = facts.part
    conn = connect(db_path)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO series_signals (source, post_id, root, root_fold, number, "
            "sub_number, part_word, is_range, page_count, series_tag, circle_json, parody_json, "
            "characters_json, series_folder) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                source,
                post_id,
                part.root,
                facts.fold_key,
                part.number,
                part.sub_number,
                part.part_word,
                1 if part.range else 0,
                facts.page_count,
                1 if facts.series_tag else 0,
                _dump(facts.names),
                _dump(facts.parody),
                _dump(facts.characters),
                folder or "",
            ),
        )
        conn.commit()
    except sqlite3.Error:
        logger.warning("STUMP series signals not stored post=%s", post_id)
    finally:
        conn.close()


def _row_facts(row: sqlite3.Row) -> BookFacts:
    base = book_facts(
        row["root"],
        authors=_load(row["circle_json"]),
        parody=_load(row["parody_json"]),
        characters=_load(row["characters_json"]),
        series_tag=bool(row["series_tag"]),
        page_count=row["page_count"],
        key=f"{row['source']}:{row['post_id']}",
    )
    part = PartInfo(
        row["root"],
        row["number"],
        (0, 1) if row["is_range"] else None,
        row["part_word"],
        "",
        row["sub_number"],
    )
    return BookFacts(
        key=base.key,
        title=base.title,
        part=part,
        names=base.names,
        parody=base.parody,
        characters=base.characters,
        series_tag=base.series_tag,
        page_count=base.page_count,
        raw_key=base.raw_key,
        fold_key=base.fold_key,
        raw_tokens=base.raw_tokens,
        fold_toks=base.fold_toks,
    )


def series_books(db_path: Path) -> dict[str, list[BookFacts]]:
    """Stored books by series folder name (oneshots have no folder and are left out)."""
    conn = connect(db_path)
    try:
        rows = conn.execute("SELECT * FROM series_signals WHERE series_folder != ''").fetchall()
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    out: dict[str, list[BookFacts]] = {}
    for row in rows:
        out.setdefault(row["series_folder"], []).append(_row_facts(row))
    return out


def rejected_pairs(db_path: Path) -> frozenset[tuple[str, str]]:
    """(book_key, target_folder) pairs the user rejected (V5)."""
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT book_key, target_folder FROM series_suggestions WHERE state = 'rejected'"
        ).fetchall()
    except sqlite3.Error:
        return frozenset()
    finally:
        conn.close()
    return frozenset((r["book_key"], r["target_folder"]) for r in rows)


def add_pending(db_path: Path, book_key: str, possible: Possible) -> None:
    """Store a "Possible series" suggestion unless one is already stored for the pair."""
    conn = connect(db_path)
    try:
        dup = conn.execute(
            "SELECT 1 FROM series_suggestions WHERE book_key = ? AND target_folder = ? "
            "AND state IN ('pending', 'rejected')",
            (book_key, possible.folder),
        ).fetchone()
        if dup is None:
            conn.execute(
                "INSERT INTO series_suggestions (book_key, target_kind, target_folder, score, "
                "verdict, signals_json, state) VALUES (?, 'series', ?, ?, 'UNSURE', ?, 'pending')",
                (
                    book_key,
                    possible.folder,
                    possible.score,
                    json.dumps(
                        {"signals": possible.signals, "reasons": list(possible.reasons)},
                        ensure_ascii=False,
                    ),
                ),
            )
            conn.commit()
    except sqlite3.Error:
        logger.warning("STUMP series suggestion not stored")
    finally:
        conn.close()


def drop_stale(db_path: Path) -> None:
    """Delete `stale` rows older than 90 days. Rejections are never deleted."""
    conn = connect(db_path)
    try:
        conn.execute(
            "DELETE FROM series_suggestions WHERE state = 'stale' "
            "AND created_at < datetime('now', ?)",
            (f"-{STALE_DAYS} days",),
        )
        conn.commit()
    finally:
        conn.close()


def _meta(raw: str) -> dict:
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def suggestion_rows(db_path: Path, state: str, limit: int = 50) -> list[dict]:
    """Rows in *state*, newest first. `signals_json` is parsed into `meta`."""
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM series_suggestions WHERE state = ? ORDER BY score DESC, id LIMIT ?",
            (state, limit),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return [{**dict(r), "meta": _meta(r["signals_json"])} for r in rows]


def suggestion_row(db_path: Path, sid: int) -> dict | None:
    conn = connect(db_path)
    try:
        r = conn.execute("SELECT * FROM series_suggestions WHERE id = ?", (sid,)).fetchone()
    finally:
        conn.close()
    return None if r is None else {**dict(r), "meta": _meta(r["signals_json"])}


def set_state(db_path: Path, sid: int, state: str, meta: dict | None = None) -> None:
    """Set the state of one row (and its stored meta when given)."""
    conn = connect(db_path)
    try:
        if meta is None:
            conn.execute(
                "UPDATE series_suggestions SET state = ?, decided_at = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                (state, sid),
            )
        else:
            conn.execute(
                "UPDATE series_suggestions SET state = ?, signals_json = ?, "
                "decided_at = CURRENT_TIMESTAMP WHERE id = ?",
                (state, json.dumps(meta, ensure_ascii=False), sid),
            )
        conn.commit()
    finally:
        conn.close()


def reopen_group(db_path: Path, group: str) -> None:
    """A move was undone: its accepted suggestion is pending again."""
    conn = connect(db_path)
    try:
        conn.execute(
            "UPDATE series_suggestions SET state = 'pending', decided_at = NULL "
            "WHERE state = 'accepted' AND json_extract(signals_json, '$.group') = ?",
            (group,),
        )
        conn.commit()
    except sqlite3.Error:
        logger.warning("STUMP series suggestion not reopened")
    finally:
        conn.close()
