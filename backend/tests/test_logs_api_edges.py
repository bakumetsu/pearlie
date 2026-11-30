"""Edge cases of /api/logs: GET never deletes or re-reads, cursor snaps to a line start."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from app.api import logs as logs_api
from tests.test_logs_api import _line, _log_dir, day_file


@pytest.fixture
def day() -> str:
    """Today, taken per test so a run across midnight cannot mix two day files."""
    return date.today().isoformat()


def _lines(day: str, n: int) -> list[str]:
    return [
        _line(f"{day} 10:00:{i:02d}.000", "INFO", "pearlie.app", f"line-{i:02d}") for i in range(n)
    ]


def test_listing_does_not_delete_old_files(client: Any, day: str) -> None:
    ld = _log_dir(client)
    ld.mkdir(parents=True, exist_ok=True)
    day_file(ld, day, _lines(day, 2))
    old = day_file(ld, (date.fromisoformat(day) - timedelta(days=12)).isoformat(), _lines(day, 1))
    body = client.get("/api/logs").json()
    assert [f["date"] for f in body["files"]] == [day]
    assert old.exists()


def test_listing_counts_unchanged_file_once(
    client: Any, day: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ld = _log_dir(client)
    ld.mkdir(parents=True, exist_ok=True)
    day_file(ld, day, _lines(day, 3))
    calls: list[str] = []
    real = logs_api._count_lines

    def counting(path: Any) -> int:
        calls.append(path.name)
        return real(path)

    monkeypatch.setattr(logs_api, "_count_lines", counting)
    logs_api._line_counts.clear()
    assert client.get("/api/logs").json()["files"][0]["lines"] == 3
    assert client.get("/api/logs").json()["files"][0]["lines"] == 3
    assert len(calls) == 1


def test_mid_line_cursor_snaps_to_line_start(client: Any, day: str) -> None:
    ld = _log_dir(client)
    ld.mkdir(parents=True, exist_ok=True)
    lines = _lines(day, 5)
    path = day_file(ld, day, lines)
    data = path.read_bytes()
    third_start = len((lines[0] + "\n" + lines[1] + "\n").encode())
    mid = third_start + 10  # inside line-02
    assert data[mid - 1 : mid] != b"\n"
    body = client.get(f"/api/logs/{day}", params={"cursor": str(mid), "level": "debug"}).json()
    assert [ln["text"] for ln in body["lines"]] == ["line-01", "line-00"]


@pytest.mark.parametrize("cursor", [" 40", "4_0", "-1", "+4", "٤٠", "1.5", ""])
def test_cursor_must_be_plain_digits(client: Any, day: str, cursor: str) -> None:
    ld = _log_dir(client)
    ld.mkdir(parents=True, exist_ok=True)
    day_file(ld, day, _lines(day, 5))
    r = client.get(f"/api/logs/{day}", params={"cursor": cursor, "level": "debug"})
    assert r.status_code == 422


def test_log_removed_after_check_gives_404(
    client: Any, day: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ld = _log_dir(client)
    ld.mkdir(parents=True, exist_ok=True)
    path = day_file(ld, day, _lines(day, 2))

    def gone(_ld: Any, _date: str) -> Any:
        path.unlink()
        return path

    monkeypatch.setattr(logs_api, "_log_file", gone)
    r = client.get(f"/api/logs/{day}", params={"level": "debug"})
    assert r.status_code == 404
