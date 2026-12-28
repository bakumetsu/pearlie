"""Web video seek: skip, overlap and cancelled ranges return the exact bytes."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import media_web_real
from tests.test_media_stash_real import stream_response
from tests.test_media_web_real import _app, _post

VIDEO = bytes((i * 7 + i // 251) % 256 for i in range(900_000))
URL = "/api/media/web/danbooru/7/full"


def _video_handler(seen: list[httpx.Request]):
    """A CDN that honours Range like a real file server (206, Content-Range, 416)."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host != "cdn.donmai.us":
            return httpx.Response(200, json=_post(file_url="https://cdn.donmai.us/original/7.mp4"))
        size = len(VIDEO)
        head = {"content-type": "video/mp4", "accept-ranges": "bytes", "etag": '"v1"'}
        spec = request.headers.get("range", "")
        if not spec.startswith("bytes="):
            return stream_response(200, VIDEO, {**head, "content-length": str(size)})
        first, _, last = spec[6:].partition("-")
        start = int(first)
        if start >= size:
            return httpx.Response(416, headers={"content-range": f"bytes */{size}"})
        end = min(int(last), size - 1) if last else size - 1
        body = VIDEO[start : end + 1]
        head["content-range"] = f"bytes {start}-{end}/{size}"
        head["content-length"] = str(len(body))
        return stream_response(206, body, head)

    return handler


def test_seek_ranges_return_exact_bytes(tmp_path):
    seen: list[httpx.Request] = []
    client = TestClient(_app(tmp_path, _video_handler(seen)))
    spans = [(0, 99_999), (400_000, 650_000), (399_000, 401_000), (200_000, None), (899_000, None)]
    for first, last in spans:
        rng = f"bytes={first}-{'' if last is None else last}"
        r = client.get(URL, headers={"Range": rng})
        end = len(VIDEO) - 1 if last is None else last
        assert r.status_code == 206, rng
        assert r.headers["content-range"] == f"bytes {first}-{end}/{len(VIDEO)}"
        assert int(r.headers["content-length"]) == len(r.content)
        assert r.content == VIDEO[first : end + 1], rng
    assert client.get(URL, headers={"Range": f"bytes={len(VIDEO)}-"}).status_code == 416


def test_seek_after_cancelled_read_is_exact(tmp_path):
    seen: list[httpx.Request] = []
    client = TestClient(_app(tmp_path, _video_handler(seen)))
    with client.stream("GET", URL, headers={"Range": "bytes=0-"}) as first:
        assert first.status_code == 206
        next(first.iter_raw(4096))
    r = client.get(URL, headers={"Range": "bytes=500000-"})
    assert r.status_code == 206
    assert r.content == VIDEO[500_000:]
    again = client.get(URL)
    assert again.status_code == 200 and again.content == VIDEO


@pytest.fixture(autouse=True)
def _clear_totals():
    """The size memory is module state: each test starts with none."""
    media_web_real._TOTALS.clear()
    yield
    media_web_real._TOTALS.clear()


def _records(caplog):
    return [
        r for r in caplog.records if r.name == "pearlie.media_web" and r.msg.startswith("range")
    ]


def test_range_log_levels_and_no_query(tmp_path, caplog):
    import logging

    caplog.set_level(logging.DEBUG, logger="pearlie.media_web")
    client = TestClient(_app(tmp_path, _video_handler([])))
    client.get(URL + "?prio=focus", headers={"Range": "bytes=10-19"})
    client.get(URL, headers={"Range": f"bytes={len(VIDEO)}-"})
    client.get(URL)  # no Range: no line
    ok, past = _records(caplog)
    assert ok.levelno == logging.DEBUG
    text = ok.getMessage()
    assert "ask=bytes=10-19" in text and "site=206" in text and "sent=206" in text
    assert f"content-range=bytes 10-19/{len(VIDEO)}" in text and "content-length=10" in text
    assert "prio" not in text and "?" not in text
    assert past.levelno == logging.INFO
    assert "site=416" in past.getMessage() and "sent=416" in past.getMessage()


def test_range_log_flags_200_and_changed_total(tmp_path, caplog):
    import logging

    caplog.set_level(logging.DEBUG, logger="pearlie.media_web")
    state = {"total": 1000}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "cdn.donmai.us":
            return httpx.Response(200, json=_post(file_url="https://cdn.donmai.us/original/7.mp4"))
        head = {"content-type": "video/mp4"}
        if request.headers.get("range") == "bytes=0-4":
            return stream_response(200, b"12345", head)  # a site that ignores Range
        t = state["total"]
        return stream_response(206, b"1234", {**head, "content-range": f"bytes 0-3/{t}"})

    client = TestClient(_app(tmp_path, handler))
    client.get(URL, headers={"Range": "bytes=0-4"})
    client.get(URL, headers={"Range": "bytes=0-3"})
    state["total"] = 2000
    client.get(URL, headers={"Range": "bytes=0-3"})
    full, first, changed = _records(caplog)
    assert full.levelno == logging.INFO and "site=200" in full.getMessage()
    assert first.levelno == logging.DEBUG
    assert changed.levelno == logging.INFO and "TOTAL-CHANGED" in changed.getMessage()
