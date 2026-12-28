"""Log inspection and download endpoints."""

import re
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StrictBool

from app import logs
from app.api.errors import ApiError
from app.api.guard import write_guard
from app.db import connect

router = APIRouter(prefix="/api/logs")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) ([A-Z]+)  (\S+)  (.*)$")
_LEVEL_RANK: dict[str, int] = {"debug": 0, "info": 1, "warning": 2, "error": 3}
_CHUNK = 64 * 1024
_SCAN_BYTES = 8 * 1024 * 1024  # one request scans at most this much of a day file ...
_SCAN_SECONDS = 1.5  # ... or this long, whichever ends first
_MAX_FIELDS = 24
_JOB_RE = re.compile(r"^job=(\d+)(?:\s+|$)")
_FIELD_RE = re.compile(r"^([A-Za-z_][\w.-]*)=(\S+)$")
_TS_RE = re.compile(rb"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$")
_TIME_RE = re.compile(r"^(\d{2}):(\d{2})(?::(\d{2}))?$")
# Longest prefix of the logger name wins; anything else is "system".
_SOURCES: tuple[tuple[str, str], ...] = (
    ("pearlie.jobs", "jobs"),
    ("pearlie.save", "jobs"),
    ("pearlie.out", "sites"),
    ("pearlie.throttle", "sites"),
    ("app.sources.", "sites"),
    ("httpx", "sites"),
    ("httpcore", "sites"),
    ("app.targets.stash", "stash"),
    ("pearlie.stump", "stump"),
    ("app.stump", "stump"),
    ("pearlie.media_web", "browse"),
    ("pearlie.media_owned", "browse"),
    ("pearlie.thumbcache", "browse"),
    ("pearlie.image_slots", "browse"),
    ("pearlie.discover_merge", "browse"),
    ("pearlie.timing", "browse"),
    ("app.api.update", "update"),
    ("app.update", "update"),
)
SOURCE_NAMES = frozenset({"jobs", "sites", "stash", "stump", "browse", "update", "system"})


class DebugBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    debug: StrictBool


def _validate_date(date: str) -> None:
    if not _DATE_RE.match(date):
        raise ApiError(404, "not_found", "No log for that day")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ApiError(404, "not_found", "No log for that day") from None


def _log_file(log_dir: Path, date: str) -> Path:
    path = log_dir / f"pearlie-{date}.log"
    if not path.is_file():
        raise ApiError(404, "not_found", "No log for that day")
    return path


def _count_lines(path: Path) -> int:
    count = 0
    last: bytes = b""
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            count += chunk.count(b"\n")
            last = chunk[-1:]
    if last and last != b"\n":
        count += 1
    return count


_line_counts: dict[tuple[str, int, int], int] = {}


def _count_lines_cached(path: Path, size: int, mtime_ns: int) -> int:
    """Count lines once per (file, size, mtime): listing must not re-read every log."""
    key = (path.name, size, mtime_ns)
    n = _line_counts.get(key)
    if n is None:
        n = _count_lines(path)
        if len(_line_counts) > 64:
            _line_counts.clear()
        _line_counts[key] = n
    return n


def _line_start(path: Path, pos: int) -> int:
    """Snap a byte offset inside a line back to that line's start."""
    with path.open("rb") as fh:
        while pos > 0:
            n = min(_CHUNK, pos)
            fh.seek(pos - n)
            chunk = fh.read(n)
            idx = chunk.rfind(b"\n")
            if idx >= 0:
                return pos - n + idx + 1
            pos -= n
    return 0


def _iter_lines_backwards(fh: BinaryIO, end: int) -> Iterator[tuple[int, bytes]]:
    pos = end
    buf = b""
    while pos > 0:
        n = min(_CHUNK, pos)
        pos -= n
        fh.seek(pos)
        buf = fh.read(n) + buf
        parts = buf.split(b"\n")
        if pos > 0:
            first = parts[0]
            rest = parts[1:]
            base = pos + len(first) + 1
            buf = first
        else:
            rest = parts
            base = 0
            buf = b""
        lines: list[tuple[int, bytes]] = []
        offset = base
        for part in rest:
            if part:
                lines.append((offset, part))
            offset += len(part) + 1
        for start, part in reversed(lines):
            yield start, part


def _parse_line(raw: str) -> tuple[str, str, str, str]:
    m = _LINE_RE.match(raw)
    if m:
        ts, level, logger, text = m.groups()
        lvl = level.lower()
        if lvl not in _LEVEL_RANK:
            lvl = "error"
        return ts, lvl, logger, logs.scrub(text)
    return "", "info", "", logs.scrub(raw)


def _line_rank(level: str) -> int:
    if level == "critical":
        return _LEVEL_RANK["error"]
    return _LEVEL_RANK.get(level, _LEVEL_RANK["info"])


def _check_level(level: str) -> int:
    if level not in _LEVEL_RANK:
        raise ApiError(422, "invalid", "level must be debug, info, warning, or error")
    return _LEVEL_RANK[level]


@router.get("")
def list_logs() -> dict:
    log_dir = logs.log_dir()
    if log_dir is None:
        return {
            "debug": logs.is_debug(),
            "keep_days": logs.LOG_KEEP_DAYS,
            "dir_name": "logs",
            "files": [],
            "cap_bytes": logs.DAY_CAP,
        }
    cutoff = date.today() - timedelta(days=logs.LOG_KEEP_DAYS)
    files: list[dict] = []
    try:
        entries = sorted(log_dir.iterdir())
    except OSError:
        return {
            "debug": logs.is_debug(),
            "keep_days": logs.LOG_KEEP_DAYS,
            "dir_name": "logs",
            "files": [],
            "cap_bytes": logs.DAY_CAP,
        }
    for entry in entries:
        if not entry.is_file():
            continue
        m = logs.FILE_RE.fullmatch(entry.name)
        if m is None:
            continue
        try:
            if date(int(m[1]), int(m[2]), int(m[3])) < cutoff:
                continue  # waiting for the handler's purge; a GET never deletes
            stat = entry.stat()
        except (ValueError, OSError):
            continue
        files.append(
            {
                "date": f"{m[1]}-{m[2]}-{m[3]}",
                "size_bytes": stat.st_size,
                "lines": _count_lines_cached(entry, stat.st_size, stat.st_mtime_ns),
            }
        )
    files.sort(key=lambda f: f["date"], reverse=True)
    return {
        "debug": logs.is_debug(),
        "keep_days": logs.LOG_KEEP_DAYS,
        "dir_name": "logs",
        "files": files,
        "cap_bytes": logs.DAY_CAP,
    }


@router.get("/settings")
def get_settings() -> dict:
    return {"debug": logs.is_debug()}


@router.put("/settings", dependencies=[Depends(write_guard)])
def put_settings(request: Request, body: DebugBody) -> dict:
    v = body.debug
    conn = connect(request.app.state.settings.db_path)
    try:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (logs.SETTING_KEY, "1" if v else "0"),
        )
        conn.commit()
    finally:
        conn.close()
    logs.set_debug(v)
    return {"debug": v}


@router.get("/{date}/download")
def download_log(date: str, level: str | None = None) -> StreamingResponse:
    log_dir = logs.log_dir()
    if log_dir is None:
        raise ApiError(404, "not_found", "No log for that day")
    _validate_date(date)
    path = _log_file(log_dir, date)
    min_rank = _check_level(level.lower()) if level else 0

    def _stream() -> Iterator[str]:
        with path.open("rb") as fh:
            for line in fh:
                text = line.decode("utf-8", errors="replace").rstrip("\n")
                if min_rank > 0:
                    _ts, lvl, _logger, _txt = _parse_line(text)
                    if _line_rank(lvl) < min_rank:
                        continue
                yield logs.scrub(text) + "\n"

    return StreamingResponse(
        _stream(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="pearlie-{date}.log"',
        },
    )


def _source_of(logger: str) -> str:
    best = ""
    source = "system"
    for prefix, name in _SOURCES:
        if len(prefix) > len(best) and logger.startswith(prefix):
            best = prefix
            source = name
    return source


def _split_text(text: str) -> tuple[str | None, str | None, str | None, str, list[list[str]]]:
    """Split scrubbed text into (job, ref, step, msg, fields); msg is the text after the job tag."""
    job: str | None = None
    msg = text
    m = _JOB_RE.match(text)
    if m:
        job = m.group(1)
        msg = text[m.end() :]
    ref: str | None = None
    step: str | None = None
    fields: list[list[str]] = []
    for i, tok in enumerate(msg.split()):
        if i == 0 and job is not None and "/" in tok and "=" not in tok:
            ref = tok
            continue
        fm = _FIELD_RE.match(tok)
        if fm is None:
            continue
        if fm.group(1) == "step":
            if step is None:
                step = fm.group(2)
        elif len(fields) < _MAX_FIELDS:
            fields.append([fm.group(1), fm.group(2)])
    return job, ref, step, msg, fields


def _parse_clock(value: str | None, name: str, *, end: bool) -> str | None:
    """HH:MM or HH:MM:SS to a 'HH:MM:SS.mmm' bound (an end bound covers the whole minute)."""
    if value is None:
        return None
    m = _TIME_RE.match(value)
    if m is None or int(m[1]) > 23 or int(m[2]) > 59 or int(m[3] or 0) > 59:
        raise ApiError(422, "invalid", f"{name} must be HH:MM or HH:MM:SS")
    if m[3] is not None:
        return f"{m[1]}:{m[2]}:{m[3]}.{'999' if end else '000'}"
    return f"{m[1]}:{m[2]}:{'59.999' if end else '00.000'}"


def _complete_end(path: Path, size: int) -> int:
    """Offset just after the last complete line (a line being written is not complete yet)."""
    if size == 0:
        return 0
    with path.open("rb") as fh:
        fh.seek(size - 1)
        if fh.read(1) == b"\n":
            return size
    return _line_start(path, size)


def _first_line_after(path: Path, size: int, to_clock: str) -> int:
    """Byte offset of the first line whose time is after to_clock (size if none).

    Lines are written in time order, so this is a binary search by byte offset.
    """
    lo, hi = 0, size
    with path.open("rb") as fh:
        while lo < hi:
            start = _line_start(path, (lo + hi) // 2)
            fh.seek(start)
            raw = fh.readline()
            m = _LINE_RE.match(raw.decode("utf-8", errors="replace").rstrip("\r\n"))
            if m is not None and m.group(1)[11:] > to_clock:
                hi = start
            else:
                lo = start + len(raw)
    return lo


class _Filter:
    """The per-line filters of one request, cheapest check first."""

    def __init__(
        self,
        min_rank: int,
        q: str | None,
        sources: frozenset[str] | None,
        job: str | None,
        from_clock: str | None,
        to_clock: str | None,
    ) -> None:
        self.min_rank = min_rank
        self.q_lower = q.lower() if q else None
        self.q_bytes = re.compile(re.escape(q.encode()), re.I) if q and q.isascii() else None
        self.sources = sources
        self.job = job
        self.job_bytes = f"job={job}".encode() if job else None
        self.from_clock = from_clock
        self.to_clock = to_clock

    def match(self, raw: bytes, start: int) -> dict | None:
        """The line object when raw passes every filter, else None."""
        if self.job_bytes is not None and self.job_bytes not in raw:
            return None
        if self.q_bytes is not None and self.q_bytes.search(raw) is None:
            return None
        text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        ts, lvl, logger, scrubbed = _parse_line(text)
        if _line_rank(lvl) < self.min_rank:
            return None
        source = _source_of(logger)
        if ts:
            if self.sources is not None and source not in self.sources:
                return None
            clock = ts[11:]
            if self.from_clock is not None and clock < self.from_clock:
                return None
            if self.to_clock is not None and clock > self.to_clock:
                return None
        elif (
            self.sources is not None
            or self.job is not None
            or self.from_clock is not None
            or self.to_clock is not None
        ):
            return None
        if self.q_lower is not None and self.q_lower not in scrubbed.lower():
            return None
        job, ref, step, msg, fields = _split_text(scrubbed)
        if self.job is not None and job != self.job:
            return None
        return {
            "pos": start,
            "ts": ts,
            "level": lvl,
            "logger": logger,
            "source": source,
            "job": job,
            "ref": ref,
            "step": step,
            "msg": msg,
            "fields": fields,
            "text": scrubbed,
        }


def _next_day(log_dir: Path, date: str) -> str | None:
    """The first later day that has a log file."""
    later: list[str] = []
    try:
        for entry in log_dir.iterdir():
            m = logs.FILE_RE.fullmatch(entry.name)
            if m is not None and f"{m[1]}-{m[2]}-{m[3]}" > date:
                later.append(f"{m[1]}-{m[2]}-{m[3]}")
    except OSError:
        return None
    return min(later) if later else None


def _read_after(
    path: Path, after: int, size: int, limit: int, flt: _Filter
) -> tuple[list[dict], int]:
    """Lines from byte offset `after` to the last complete line, plus the new tail."""
    after = _line_start(path, after)
    with path.open("rb") as fh:
        fh.seek(after)
        data = fh.read(min(size - after, _SCAN_BYTES))
    cut = data.rfind(b"\n") + 1
    results: list[dict] = []
    offset = after
    for raw in data[:cut].split(b"\n")[:-1]:
        start = offset
        offset += len(raw) + 1
        if not raw:
            continue
        line = flt.match(raw, start)
        if line is None:
            continue
        results.append(line)
        if len(results) >= limit:
            return results, offset  # the client polls again at once for the rest
    return results, after + cut


def _scan_back(
    path: Path, end: int, limit: int, flt: _Filter
) -> tuple[list[dict], str | None, bool, str | None]:
    """Walk backwards from `end`; returns (lines newest first, next_cursor, partial, scanned_to)."""
    results: list[dict] = []
    last_start: int | None = None
    last_ts = ""
    partial = False
    t0 = time.monotonic()
    n = 0
    with path.open("rb") as fh:
        for start, raw in _iter_lines_backwards(fh, end):
            last_start = start
            line = flt.match(raw, start)
            if line is not None:
                results.append(line)
                if line["ts"]:
                    last_ts = line["ts"]
                if len(results) >= limit:
                    break
            else:
                m = _TS_RE.match(raw[:23])
                if m is not None:
                    last_ts = m.group().decode()
                    if flt.from_clock is not None and last_ts[11:] < flt.from_clock:
                        last_start = None  # older than `from`: nothing more to find
                        break
            n += 1
            if end - start >= _SCAN_BYTES or (
                n % 256 == 0 and time.monotonic() - t0 > _SCAN_SECONDS
            ):
                partial = True
                break
    next_cursor = str(last_start) if last_start else None
    partial = partial and next_cursor is not None
    scanned_to = last_ts[11:19] if partial and last_ts else None
    return results, next_cursor, partial, scanned_to


@router.get("/{date}")
def get_log_lines(
    date: str,
    level: str = "info",
    limit: int = 200,
    cursor: str | None = None,
    q: str | None = None,
    source: str | None = None,
    job: str | None = None,
    from_: str | None = Query(None, alias="from"),
    to: str | None = None,
    after: str | None = None,
) -> dict:
    log_dir = logs.log_dir()
    if log_dir is None:
        raise ApiError(404, "not_found", "No log for that day")
    _validate_date(date)
    path = _log_file(log_dir, date)
    level = level.lower()
    min_rank = _check_level(level)
    if not 1 <= limit <= 1000:
        raise ApiError(422, "invalid", "limit must be between 1 and 1000")
    if q is not None and len(q) < 2:
        raise ApiError(422, "invalid", "q must have at least 2 characters")
    sources: frozenset[str] | None = None
    if source:
        names = frozenset(p.strip() for p in source.split(",") if p.strip())
        if not names or not names <= SOURCE_NAMES:
            raise ApiError(422, "invalid", "unknown source")
        sources = names
    if job is not None and not (job.isascii() and job.isdigit()):
        raise ApiError(422, "invalid", "job must be digits only")
    from_clock = _parse_clock(from_, "from", end=False)
    to_clock = _parse_clock(to, "to", end=True)
    if from_clock is not None and to_clock is not None and from_clock > to_clock:
        raise ApiError(422, "invalid", "from must not be after to")
    for name, value in (("cursor", cursor), ("after", after)):
        if value is not None and not (value.isascii() and value.isdigit()):
            raise ApiError(422, "invalid", f"invalid {name}")
    flt = _Filter(min_rank, q, sources, job, from_clock, to_clock)

    lines: list[dict] = []
    next_cursor: str | None = None
    partial = False
    scanned_to: str | None = None
    reset = False
    next_day: str | None = None
    try:
        size = path.stat().st_size
        if after is not None:
            if int(after) > size:
                reset = True
                tail = size
            else:
                lines, tail = _read_after(path, int(after), size, limit, flt)
                if tail >= _complete_end(path, size):
                    next_day = _next_day(log_dir, date)
        else:
            tail = _complete_end(path, size)
            end = size
            if cursor is not None:
                end = int(cursor)
                if end > size:
                    raise ApiError(422, "invalid", "invalid cursor")
                end = _line_start(path, end)
            if to_clock is not None:
                end = min(end, _first_line_after(path, size, to_clock))
            lines, next_cursor, partial, scanned_to = _scan_back(path, end, limit, flt)
            lines.reverse()
    except OSError:
        # The file went away (rotation or cleanup) after the is_file check.
        raise ApiError(404, "not_found", "No log for that day") from None

    return {
        "date": date,
        "level": level,
        "lines": lines,
        "next_cursor": next_cursor,
        "tail": tail,
        "partial": partial,
        "scanned_to": scanned_to,
        "reset": reset,
        "next_day": next_day,
    }
