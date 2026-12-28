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
