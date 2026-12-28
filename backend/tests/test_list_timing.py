"""T-534: one LIST timing line per /api/search request."""

from __future__ import annotations

import logging

import httpx

from tests.test_search_real import load, make_client


def test_list_request_logs_arrival_total_and_steps(tmp_path, caplog):
    """The line has page, total, lag and the fetch step; no query text."""
    client = make_client(tmp_path, lambda r: httpx.Response(200, json=load("search")))
    with caplog.at_level(logging.INFO, logger="pearlie.timing"):
        resp = client.get("/api/search?q=secretword&sources=danbooru&page=2")
    assert resp.status_code == 200
    lines = [r.getMessage() for r in caplog.records if r.name == "pearlie.timing"]
    assert len(lines) == 1
    line = lines[0]
    assert "page=2" in line and "sources=danbooru" in line and "status=200" in line
    assert "total_ms=" in line and "lag_ms=" in line and "arrived=" in line
    assert "danbooru.fetch=" in line and "danbooru.saved_refs=" in line
    assert "secretword" not in line


def test_cached_second_call_marks_cached_step(tmp_path, caplog):
    """A repeat inside the TTL shows the cached step, not a fetch."""
    client = make_client(tmp_path, lambda r: httpx.Response(200, json=load("search")))
    url = "/api/search?q=a&sources=danbooru&page=1"
    client.get(url)
    with caplog.at_level(logging.INFO, logger="pearlie.timing"):
        client.get(url)
    lines = [r.getMessage() for r in caplog.records if r.name == "pearlie.timing"]
    assert "danbooru.cached_or_joined=" in lines[-1]


def test_throttle_wait_is_a_step():
    """A throttle sleep inside a list request adds a throttle_wait step."""
    from app import logs
    from app.sources.throttle import Throttle

    cur: dict = {"t0": 0.0, "lag": None, "steps": [], "status": 0}
    token = logs._timing.set(cur)  # pyright: ignore[reportPrivateUsage]
    try:
        th = Throttle(1.0, sleep=lambda s: None, site="rule34")
        th.reserve()
        th.wait()
        th.nap(0.25)
    finally:
        logs._timing.reset(token)  # pyright: ignore[reportPrivateUsage]
    assert any(x.startswith("rule34.throttle_wait=") for x in cur["steps"])


def _lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "pearlie.timing"]


def test_gap_s_marks_time_since_the_previous_arrival(tmp_path, caplog):
    """First request has no gap_s; the next one has it."""
    from app import logs

    logs._last_arrival.clear()  # pyright: ignore[reportPrivateUsage]
    client = make_client(tmp_path, lambda r: httpx.Response(200, json=load("search")))
    with caplog.at_level(logging.INFO, logger="pearlie.timing"):
        client.get("/api/search?q=a&sources=danbooru&page=1")
        client.get("/api/search?q=b&sources=danbooru&page=1")
    first, second = _lines(caplog)
    assert "gap_s=" not in first
    assert "gap_s=" in second


def test_transit_ms_from_sent_at_header(tmp_path, caplog):
    """A valid X-Sent-At gives transit_ms; a missing or bad one gives nothing."""
    import time

    client = make_client(tmp_path, lambda r: httpx.Response(200, json=load("search")))
    url = "/api/search?q=a&sources=danbooru&page=1"
    with caplog.at_level(logging.INFO, logger="pearlie.timing"):
        client.get(url, headers={"X-Sent-At": str(int(time.time() * 1000) - 15000)})
        client.get(url, headers={"X-Sent-At": "abc"})
        client.get(url, headers={"X-Sent-At": "1"})
        client.get(url)
    ok, bad, old, none = _lines(caplog)
    transit = int(ok.split("transit_ms=")[1].split()[0])
    assert 14000 < transit < 20000
    assert "transit_ms=" not in bad
    assert "transit_ms=" not in old
    assert "transit_ms=" not in none
