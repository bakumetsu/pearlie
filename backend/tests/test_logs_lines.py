"""Tests for the lines API of /api/logs/{date}: filters, line fields, Follow, scan budget."""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import pytest

from app import logs as logs_mod
from app.api import logs as logs_api

DAY = "2026-11-13"


@pytest.fixture(autouse=True)
def _reset_logging():
    os.environ.pop(logs_mod.ENV_DEBUG, None)
    logs_mod.clear_secrets()
    yield
    if logs_mod._handler is not None:
        logging.getLogger().removeHandler(logs_mod._handler)
        logs_mod._handler.close()
    logs_mod._handler = None
    logs_mod.clear_secrets()


def _ln(clock: str, level: str, logger: str, msg: str, day: str = DAY) -> str:
    return f"{day} {clock}.000 {level}  {logger}  {msg}"


def _write(client: Any, lines: list[str], day: str = DAY) -> Path:
    ld = logs_mod.log_dir()
    assert ld is not None
    ld.mkdir(parents=True, exist_ok=True)
    path = ld / f"pearlie-{day}.log"
    path.write_bytes(("\n".join(lines) + "\n").encode())  # no CRLF conversion on Windows
    return path


def _get(client: Any, day: str = DAY, **params: Any) -> dict:
    params.setdefault("level", "debug")
    r = client.get(f"/api/logs/{day}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _texts(body: dict) -> list[str]:
    return [ln["text"] for ln in body["lines"]]


# ---------------------------------------------------------------------------
# Line fields
# ---------------------------------------------------------------------------


def test_line_fields(client: Any) -> None:
    lines = [
        _ln("05:56:53", "INFO", "pearlie.jobs", "job=117 start source=rule34 target=stash"),
        _ln(
            "05:56:54",
            "INFO",
            "pearlie.save",
            "job=117 rule34/19510864 step=download api-cdn.x/a.jpg status=200 bytes=46 ms=8",
        ),
        _ln("05:56:55", "WARNING", "app.targets.stash_library", "plain words"),
    ]
    _write(client, lines)
    body = _get(client)
    first, second, third = body["lines"]
    assert first["pos"] == 0
    assert second["pos"] == len(lines[0].encode()) + 1
    assert (first["source"], first["job"], first["ref"], first["step"]) == (
        "jobs",
        "117",
        None,
        None,
    )
    assert first["msg"] == "start source=rule34 target=stash"
    assert first["fields"] == [["source", "rule34"], ["target", "stash"]]
    assert second["ref"] == "rule34/19510864"
    assert second["step"] == "download"
    assert second["fields"] == [["status", "200"], ["bytes", "46"], ["ms", "8"]]
    assert second["text"].startswith("job=117 rule34/19510864")  # text stays the full text
    assert (third["source"], third["job"], third["fields"], third["msg"]) == (
        "stash",
        None,
        [],
        "plain words",
    )
    assert body["tail"] == (Path(logs_mod.log_dir() or ".") / f"pearlie-{DAY}.log").stat().st_size
    assert (body["partial"], body["scanned_to"], body["reset"], body["next_day"]) == (
        False,
        None,
        False,
        None,
    )


def test_fields_capped_at_24() -> None:
    text = "job=5 " + " ".join(f"k{i}=v{i}" for i in range(40))
    _job, _ref, _step, _msg, fields = logs_api._split_text(text)
    assert len(fields) == 24


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


def test_source_filter(client: Any) -> None:
    _write(
        client,
        [
            _ln("10:00:00", "INFO", "pearlie.jobs", "job=1 a"),
            _ln("10:00:01", "INFO", "pearlie.out", "b"),
            _ln("10:00:02", "INFO", "pearlie.stump", "c"),
            _ln("10:00:03", "INFO", "some.unknown", "d"),
            "no timestamp here",
        ],
    )
    assert _texts(_get(client, source="jobs")) == ["job=1 a"]
    assert _texts(_get(client, source="sites,stump")) == ["b", "c"]
    assert _texts(_get(client, source="system")) == ["d"]
    assert len(_get(client)["lines"]) == 5  # no filter: the line with no time is kept
    r = client.get(f"/api/logs/{DAY}", params={"source": "nope"})
    assert r.status_code == 422


def test_job_filter_edges(client: Any) -> None:
    _write(
        client,
        [
            _ln("10:00:00", "INFO", "pearlie.jobs", "job=117"),  # tag alone
            _ln("10:00:01", "INFO", "pearlie.jobs", "job=117 start"),
            _ln("10:00:02", "INFO", "pearlie.jobs", "job=1170 start"),
            _ln("10:00:03", "INFO", "pearlie.jobs", "see job=117 later"),  # mid text
            _ln("10:00:04", "INFO", "pearlie.jobs", "xjob=117 start"),
            _ln("10:00:05", "INFO", "pearlie.jobs", "job=11 start"),
        ],
    )
    assert _texts(_get(client, job="117")) == ["job=117", "job=117 start"]
    assert _texts(_get(client, job="1170")) == ["job=1170 start"]
    for bad in ("abc", "1 7", "-1", "٤"):
        assert client.get(f"/api/logs/{DAY}", params={"job": bad}).status_code == 422


def test_time_range(client: Any) -> None:
    _write(
        client,
        [_ln(f"{h:02d}:30:00", "INFO", "pearlie", f"at-{h:02d}") for h in range(24)],
    )
    assert _texts(_get(client, **{"from": "10:00", "to": "12:30"})) == [
        "at-10",
        "at-11",
        "at-12",
    ]
    assert _texts(_get(client, **{"from": "10:30:00", "to": "11:30:00"})) == ["at-10", "at-11"]
    assert _texts(_get(client, **{"from": "22:00"})) == ["at-22", "at-23"]
    assert _texts(_get(client, to="00:30")) == ["at-00"]
    assert _texts(_get(client, **{"from": "10:31", "to": "10:59"})) == []
    for bad in ({"from": "12:00", "to": "11:00"}, {"from": "25:00"}, {"to": "9:5"}, {"to": "x"}):
        assert client.get(f"/api/logs/{DAY}", params=bad).status_code == 422


def test_time_range_without_timestamp_lines_dropped(client: Any) -> None:
    _write(
        client,
        [_ln("10:00:00", "INFO", "pearlie", "a"), "orphan", _ln("10:00:02", "INFO", "p", "b")],
    )
    assert _texts(_get(client, **{"from": "09:00"})) == ["a", "b"]


def test_q_min_two_chars_and_combined(client: Any) -> None:
    _write(
        client,
        [
            _ln("10:00:00", "INFO", "pearlie.jobs", "job=1 Needle one"),
            _ln("10:00:01", "INFO", "pearlie.out", "needle two"),
            _ln("10:00:02", "DEBUG", "pearlie.out", "needle three"),
        ],
    )
    assert client.get(f"/api/logs/{DAY}", params={"q": "n"}).status_code == 422
    assert _texts(_get(client, q="NEEDLE", level="info")) == ["job=1 Needle one", "needle two"]
    assert _texts(_get(client, q="needle", source="sites", level="debug")) == [
        "needle two",
        "needle three",
    ]
    assert _texts(_get(client, q="needle", source="sites", level="info", job="1")) == []
    assert _texts(_get(client, q="needle", level="info", job="1")) == ["job=1 Needle one"]
    assert _texts(_get(client, q="ÄÖ-nothing")) == []


def test_q_does_not_reveal_secret_registered_later(client: Any) -> None:
    secret = "SENTINEL-KEY-91ac03"
    _write(client, [_ln("10:00:00", "INFO", "pearlie", f"value {secret} end")])
    logs_mod.register_secret(secret)
    body = _get(client, q="sentinel-key")
    assert secret not in str(body)
    assert body["lines"] == []


# ---------------------------------------------------------------------------
# Paging, time seek, scan budget
# ---------------------------------------------------------------------------


def test_pages_oldest_to_newest_with_cursor(client: Any) -> None:
    _write(client, [_ln("10:00:00", "INFO", "pearlie", f"n{i:02d}") for i in range(10)])
    page1 = _get(client, limit=4)
    assert _texts(page1) == ["n06", "n07", "n08", "n09"]
    page2 = _get(client, limit=4, cursor=page1["next_cursor"])
    assert _texts(page2) == ["n02", "n03", "n04", "n05"]
    page3 = _get(client, limit=4, cursor=page2["next_cursor"])
    assert _texts(page3) == ["n00", "n01"]
    assert page3["next_cursor"] is None
    assert page1["lines"][0]["pos"] == int(page1["next_cursor"])


def _big_day(path: Path, size: int) -> int:
    """Write a day of about `size` bytes; one line per 50 ms; a rare word in a few lines."""
    parts: list[str] = []
    total = 0
    i = 0
    while total < size:
        sec = i // 20
        clock = f"{sec // 3600 % 24:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}.{i % 20 * 50:03d}"
        rare = " rarewordZ" if i in (5, 77) else ""
        job = f"job={i % 300} " if i % 3 == 0 else ""
        line = (
            f"{DAY} {clock} INFO  pearlie.out  {job}GET site.example/posts/{i} "
            f"status=200 ms=12 padding-padding-padding-padding{rare}"
        )
        parts.append(line)
        total += len(line) + 1
        i += 1
    path.write_bytes(("\n".join(parts) + "\n").encode())
    return i


def test_20mb_day_speed_and_partial(client: Any) -> None:
    ld = logs_mod.log_dir()
    assert ld is not None
    ld.mkdir(parents=True, exist_ok=True)
    path = ld / f"pearlie-{DAY}.log"
    n = _big_day(path, 20 * 1024 * 1024)
    assert n > 100_000

    # Rare text near the start: the 8 MB budget ends first -> partial, with a way on.
    t0 = time.monotonic()
    body = _get(client, q="rarewordz", level="info")
    assert time.monotonic() - t0 < 1.5 + 1.0  # budget plus slack for a slow runner
    assert body["partial"] is True
    assert body["scanned_to"] is not None
    assert re.fullmatch(r"\d\d:\d\d:\d\d", body["scanned_to"])
    assert body["lines"] == []
    assert body["next_cursor"] is not None
    # Continue until found: the two rare lines come back, none lost.
    seen: list[str] = []
    cursor = body["next_cursor"]
    for _ in range(10):
        body = _get(client, q="rarewordz", level="info", cursor=cursor)
        seen += [ln["pos"] for ln in body["lines"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == 2
    assert cursor is None

    # A time range reads only its part of the file.
    t0 = time.monotonic()
    ranged = _get(client, **{"from": "00:10", "to": "00:11"}, level="info", limit=1000)
    assert time.monotonic() - t0 < 1.5
    assert ranged["partial"] is False
    assert ranged["lines"]
    assert all("00:10:00" <= ln["ts"][11:19] <= "00:11:59" for ln in ranged["lines"])

    # A job filter on the full day stays inside the budget.
    t0 = time.monotonic()
    jobbed = _get(client, job="117", level="info")
    assert time.monotonic() - t0 < 1.5 + 1.0
    assert jobbed["lines"]
    assert all(ln["job"] == "117" for ln in jobbed["lines"])


def test_partial_budget_small(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logs_api, "_SCAN_BYTES", 2000)
    _write(
        client,
        [_ln(f"10:{i // 60:02d}:{i % 60:02d}", "INFO", "p", f"x{i:03d}") for i in range(100)],
    )
    body = _get(client, q="x000")
    assert body["partial"] is True
    assert body["lines"] == []
    assert body["scanned_to"] is not None
    # The cursor goes on until the oldest line is reached; the match is found once.
    found: list[str] = []
    cursor = body["next_cursor"]
    while cursor is not None:
        body = _get(client, q="x000", cursor=cursor)
        found += _texts(body)
        cursor = body["next_cursor"]
    assert found == ["x000"]
    assert body["partial"] is False


def test_partial_false_when_file_start_reached(
    client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(logs_api, "_SCAN_BYTES", 10)
    _write(client, [_ln("10:00:00", "INFO", "p", "only")])
    body = _get(client, q="zzzz")
    assert body["partial"] is False
    assert body["next_cursor"] is None


def test_time_budget(client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logs_api, "_SCAN_SECONDS", -1.0)  # already over budget at the first check
    _write(client, [_ln("10:00:00", "INFO", "p", f"x{i:04d}") for i in range(600)])
    body = _get(client, q="nomatch")
    assert body["partial"] is True
    assert body["next_cursor"] is not None


def test_first_line_after_binary_search(client: Any) -> None:
    lines = [_ln(f"10:{m:02d}:00", "INFO", "p", f"m{m:02d}") for m in range(60)]
    path = _write(client, lines)
    size = path.stat().st_size
    off = logs_api._first_line_after(path, size, "10:29:59.999")
    assert path.read_bytes()[off:].startswith(lines[30].encode())
    assert logs_api._first_line_after(path, size, "23:59:59.999") == size
    assert logs_api._first_line_after(path, size, "00:00:00.000") == 0


# ---------------------------------------------------------------------------
# Follow (after)
# ---------------------------------------------------------------------------


def test_follow_flow(client: Any) -> None:
    path = _write(
        client, [_ln("10:00:00", "INFO", "p", "one"), _ln("10:00:01", "INFO", "p", "two")]
    )
    first = _get(client)
    tail = first["tail"]
    assert tail == path.stat().st_size

    quiet = _get(client, after=tail)
    assert quiet["lines"] == []
    assert quiet["tail"] == tail

    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(_ln("10:00:02", "INFO", "p", "three") + "\n")
        fh.write(_ln("10:00:03", "DEBUG", "p", "four") + "\n")
        fh.write(_ln("10:00:04", "INFO", "p", "half-written"))  # no newline yet
    more = _get(client, after=tail)
    assert _texts(more) == ["three", "four"]
    assert more["next_cursor"] is None
    assert more["tail"] < path.stat().st_size
    assert more["lines"][0]["pos"] == tail

    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n")
    done = _get(client, after=more["tail"])
    assert _texts(done) == ["half-written"]

    filtered = _get(client, after=tail, level="info")
    assert _texts(filtered) == ["three", "half-written"]


def test_follow_limit_keeps_tail_at_last_returned(client: Any) -> None:
    path = _write(client, [_ln("10:00:00", "INFO", "p", "seed")])
    tail = _get(client)["tail"]
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        for i in range(5):
            fh.write(_ln("10:00:01", "INFO", "p", f"new{i}") + "\n")
    got: list[str] = []
    cur = tail
    for _ in range(10):
        body = _get(client, after=cur, limit=2)
        got += _texts(body)
        if not body["lines"]:
            break
        cur = body["tail"]
    assert got == [f"new{i}" for i in range(5)]
    assert cur == path.stat().st_size


def test_follow_reset_and_next_day(client: Any) -> None:
    day = "2099-01-01"
    path = _write(client, [_ln("10:00:00", "INFO", "p", "one", day=day)], day=day)
    size = path.stat().st_size
    body = _get(client, day, after=size + 100)
    assert body["reset"] is True
    assert body["lines"] == []
    assert body["tail"] == size

    assert _get(client, day, after=size)["next_day"] is None
    _write(client, [_ln("00:00:01", "INFO", "p", "later", day="2099-01-03")], day="2099-01-03")
    _write(client, [_ln("00:00:01", "INFO", "p", "later", day="2099-01-02")], day="2099-01-02")
    assert _get(client, day, after=size)["next_day"] == "2099-01-02"
    assert _get(client, day)["next_day"] is None  # only Follow asks


def test_after_validation(client: Any) -> None:
    _write(client, [_ln("10:00:00", "INFO", "p", "one")])
    for bad in ("-1", "x", " 1", ""):
        assert client.get(f"/api/logs/{DAY}", params={"after": bad}).status_code == 422


# ---------------------------------------------------------------------------
# Source map
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("logger", "source"),
    [
        ("pearlie.jobs", "jobs"),
        ("pearlie.save", "jobs"),
        ("pearlie.out", "sites"),
        ("app.sources.dapi", "sites"),
        ("httpx", "sites"),
        ("app.targets.stash_library", "stash"),
        ("app.targets.other", "system"),
        ("pearlie.stump", "stump"),
        ("app.stump", "stump"),
        ("pearlie.media_web_pages", "browse"),
        ("app.api.update", "update"),
        ("pearlie", "system"),
        ("uvicorn.error", "system"),
        ("", "system"),
    ],
)
def test_source_of(logger: str, source: str) -> None:
    assert logs_api._source_of(logger) == source


# Names that fall to "system" on purpose.
_SYSTEM_ON_PURPOSE = {
    "pearlie",
    "pearlie.logs",
    "pearlie.debugkey",
    "app.legacy",
    "app.config",
    "app.api.guard",
    "app.api.recommend",
}


def test_every_logger_in_app_has_a_source() -> None:
    app_dir = Path(logs_api.__file__).resolve().parents[1]
    names: set[str] = set()
    for py in app_dir.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        module = ".".join(("app", *py.relative_to(app_dir).with_suffix("").parts)).removesuffix(
            ".__init__"
        )
        for m in re.finditer(r"getLogger\(([^)]*)\)", text):
            arg = m.group(1).strip()
            if arg == "__name__":
                names.add(module)
            elif re.fullmatch(r'"[^"]+"', arg):
                names.add(arg.strip('"'))
    assert "pearlie.jobs" in names
    unlisted = {
        n for n in names if logs_api._source_of(n) == "system" and n not in _SYSTEM_ON_PURPOSE
    }
    assert not unlisted, (
        f"logger names with no source (add a prefix or list them): {sorted(unlisted)}"
    )
