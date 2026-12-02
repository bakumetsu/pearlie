"""Tests for the real jobs API."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connect, init_db
from app.jobs.store import JobStore
from app.jobs.worker import JobWorker
from app.main import create_app
from app.sources.base import Post, SourceError


class FakeSource:
    def __init__(self, id: str) -> None:
        self.id = id
        self.target = "stash"
        self.file_hosts: tuple[str, ...] = ()
        self.posts: dict[str, Post] = {}
        self.calls: list[str] = []

    def get_post(self, pid: str) -> Post:
        self.calls.append(pid)
        if pid not in self.posts:
            raise SourceError("not_found", "post not found")
        return self.posts[pid]

    def search(self, *args: object, **kwargs: object) -> Any:
        raise NotImplementedError


def _make_post(source_id: str, pid: str) -> Post:
    return Post(
        source=source_id,
        post_id=pid,
        md5=pid * 32,
        file_url="https://x/y.jpg",
        preview_url="https://x/t.jpg",
        tags={"general": ["a_b", "c"]},
    )


def make_client(tmp_path: Path, **kwargs: object) -> tuple[TestClient, dict[str, FakeSource], Path]:
    db_path = tmp_path / "p.db"
    init_db(db_path)
    settings = Settings(
        mode="real",
        real="jobs",
        db_path=db_path,
        static_dir=tmp_path / "nostatic",
        stash_url="http://stash.invalid",
        worker_enabled=False,
        _env_file=None,  # pyright: ignore[reportCallIssue]
        **kwargs,
    )
    app = create_app(settings)
    fake = FakeSource("danbooru")
    fake.posts["1"] = _make_post("danbooru", "1")
    fake.posts["2"] = _make_post("danbooru", "2")
    app.state.sources = {"danbooru": fake}
    return TestClient(app), {"danbooru": fake}, db_path


def test_save_ok(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]
    resp2 = client.get(f"/api/jobs/{job_id}")
    assert resp2.status_code == 200
    body = resp2.json()
    assert body["state"] == "queued"
    assert body["source"] == "danbooru"
    assert body["target"] == "stash"
    assert body["notices"] == []


def test_save_twice_queued_same_id(tmp_path: Path) -> None:
    client, sources, _ = make_client(tmp_path)
    r1 = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    r2 = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert r1.status_code == 202
    assert r2.status_code == 202
    assert r1.json()["job_id"] == r2.json()["job_id"]
    assert sources["danbooru"].calls == ["1"]
    resp = client.get("/api/jobs")
    assert len(resp.json()["items"]) == 1


def test_save_unknown_post(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "99"})
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"


def test_save_source_unavailable(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    resp = client.post("/api/save", json={"source": "gelbooru", "post_id": "1"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "source_unavailable"


def test_save_already_saved(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    conn = connect(db_path)
    conn.execute(
        "INSERT INTO saved_items (source, post_id, md5, target, image_id) VALUES (?, ?, ?, ?, ?)",
        ("danbooru", "1", "abc", "stash", "42"),
    )
    conn.commit()
    conn.close()
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 409
    assert resp.json()["code"] == "already_saved"
    assert resp.json()["library_ref"] == {"kind": "image", "id": "42"}


def test_save_stale_index_row_allowed(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    conn = connect(db_path)
    conn.execute(
        "INSERT INTO saved_items (source, post_id, md5, target, image_id) VALUES (?, ?, ?, ?, ?)",
        ("danbooru", "1", "abc", "stash", "42"),
    )
    conn.commit()
    conn.close()
    seen: list[str] = []

    class Gone:
        def get_image(self, id: str) -> None:
            seen.append(id)
            return None

    client.app.state.stash_target._client = Gone()  # pyright: ignore[reportAttributeAccessIssue]
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202
    assert seen == ["42"]
    conn = connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM saved_items").fetchone()[0]
    conn.close()
    assert n == 0


def test_enqueue_race(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)
    pre_id = store.enqueue(_make_post("danbooru", "1"), "stash", "t", "u")
    original = JobStore.active_job_id
    call_count: list[int] = []

    def fake_active(self: JobStore, source: str, post_id: str) -> str | None:
        call_count.append(1)
        if len(call_count) == 1:
            return None
        return original(self, source, post_id)

    monkeypatch.setattr(JobStore, "active_job_id", fake_active)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202
    assert resp.json()["job_id"] == pre_id


def test_list_order_and_filter(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)
    client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    client.post("/api/save", json={"source": "danbooru", "post_id": "2"})
    jid3 = store.enqueue(_make_post("danbooru", "3"), "stash", "t", "u")
    store.finish(jid3, "failed", error="x", error_code="e")

    resp = client.get("/api/jobs")
    ids = [int(j["id"]) for j in resp.json()["items"]]
    assert ids == sorted(ids, reverse=True)

    resp_f = client.get("/api/jobs?state=failed")
    items_f = resp_f.json()["items"]
    assert len(items_f) == 1
    assert items_f[0]["id"] == jid3

    resp_qf = client.get("/api/jobs?state=queued,failed")
    assert len(resp_qf.json()["items"]) == 3

    resp_bad = client.get("/api/jobs?state=bogus")
    assert resp_bad.status_code == 422
    assert resp_bad.json()["code"] == "invalid"


def test_list_empty_state_means_all(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    resp = client.get("/api/jobs?state=")
    assert resp.status_code == 200
    assert len(resp.json()["items"]) == 1


def test_get_unknown_job(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    resp = client.get("/api/jobs/999")
    assert resp.status_code == 404
    assert resp.json()["code"] == "not_found"
    resp2 = client.get("/api/jobs/abc")
    assert resp2.status_code == 404
    assert resp2.json()["code"] == "not_found"


def test_retry(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)
    jid = store.enqueue(_make_post("danbooru", "1"), "stash", "t", "u")
    store.finish(jid, "failed", error="x", error_code="e")

    resp = client.post(f"/api/jobs/{jid}/retry")
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "queued"
    assert body["error"] is None

    resp2 = client.post(f"/api/jobs/{jid}/retry")
    assert resp2.status_code == 409
    assert resp2.json()["code"] == "bad_state"

    resp3 = client.post("/api/jobs/999/retry")
    assert resp3.status_code == 404
    assert resp3.json()["code"] == "not_found"


def test_retry_conflicts_with_active_job(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)
    post = _make_post("danbooru", "1")
    old = store.enqueue(post, "stash", "t", "u")
    store.finish(old, "failed", error="x", error_code="e")
    store.enqueue(post, "stash", "t", "u")
    resp = client.post(f"/api/jobs/{old}/retry")
    assert resp.status_code == 409
    assert resp.json()["code"] == "bad_state"
    assert "already queued" in resp.json()["message"]
    j = store.get(old)
    assert j is not None
    assert j.state == "failed"


def test_delete(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)

    jid = store.enqueue(_make_post("danbooru", "1"), "stash", "t", "u")
    resp = client.delete(f"/api/jobs/{jid}")
    assert resp.status_code == 204
    resp2 = client.get(f"/api/jobs/{jid}")
    assert resp2.status_code == 404

    jid2 = store.enqueue(_make_post("danbooru", "2"), "stash", "t", "u")
    store.mark_running(jid2)
    resp3 = client.delete(f"/api/jobs/{jid2}")
    assert resp3.status_code == 409
    assert resp3.json()["code"] == "bad_state"

    resp4 = client.delete("/api/jobs/999")
    assert resp4.status_code == 404
    assert resp4.json()["code"] == "not_found"


def test_no_secrets(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path, stash_api_key="SECRETKEY123")
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert "SECRETKEY123" not in resp.text
    resp2 = client.get("/api/jobs")
    assert "SECRETKEY123" not in resp2.text


def test_create_app_no_stash_url_answers_503(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            mode="real",
            real="jobs",
            db_path=tmp_path / "p.db",
            static_dir=tmp_path / "nostatic",
            stash_url="",
            _env_file=None,  # pyright: ignore[reportCallIssue]
        )
    )
    assert TestClient(app).get("/api/jobs").status_code == 503
    assert app.state.worker is not None
    assert app.state.stash is None


def test_worker_wake(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    assert isinstance(cast(FastAPI, client.app).state.worker, JobWorker)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202


def test_save_stump_source_without_stump_target(tmp_path: Path) -> None:
    client, sources, _ = make_client(tmp_path)
    sources["danbooru"].target = "stump"
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "no_target"


def test_save_stump_source_queues_with_title(tmp_path: Path) -> None:
    client, sources, _ = make_client(tmp_path)
    sources["danbooru"].target = "stump"
    sources["danbooru"].posts["1"].title = "Some Gallery"
    client.app.state.stump = object()  # type: ignore[attr-defined]
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202
    job = client.get(f"/api/jobs/{resp.json()['job_id']}").json()
    assert job["target"] == "stump"
    assert job["title"] == "Some Gallery"


def _stump_client(tmp_path: Path) -> tuple[TestClient, Path]:
    client, sources, db_path = make_client(tmp_path)
    sources["danbooru"].target = "stump"
    client.app.state.stump = object()  # type: ignore[attr-defined]
    return client, db_path


def _stump_row(db_path: Path) -> None:
    conn = connect(db_path)
    conn.execute(
        "INSERT INTO saved_items (source, post_id, md5, target, image_id) VALUES (?, ?, ?, ?, ?)",
        ("danbooru", "1", "abc", "stump", ""),
    )
    conn.commit()
    conn.close()


class _GoneStumpTarget:
    def __init__(self, gone: bool, db_path: Path) -> None:
        self.gone = gone
        self.db_path = db_path

    def trash_token(self, source: str, post_id: str) -> str | None:
        return None

    def drop_if_gone(self, source: str, post_id: str) -> bool:
        if self.gone:
            conn = connect(self.db_path)
            conn.execute("DELETE FROM saved_items")
            conn.commit()
            conn.close()
        return self.gone


def test_save_stump_book_deleted_allows_resave(tmp_path: Path) -> None:
    client, db_path = _stump_client(tmp_path)
    _stump_row(db_path)
    client.app.state.stump_target = _GoneStumpTarget(True, db_path)  # type: ignore[attr-defined]
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 202


def test_save_stump_book_present_is_already_saved(tmp_path: Path) -> None:
    client, db_path = _stump_client(tmp_path)
    _stump_row(db_path)
    client.app.state.stump_target = _GoneStumpTarget(False, db_path)  # type: ignore[attr-defined]
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 409
    assert resp.json()["code"] == "already_saved"


def test_save_placement_stored(tmp_path: Path) -> None:
    client, db_path = _stump_client(tmp_path)
    resp = client.post(
        "/api/save",
        json={"source": "danbooru", "post_id": "1", "placement": {"kind": "oneshot"}},
    )
    assert resp.status_code == 202
    assert JobStore(db_path).load_placement(resp.json()["job_id"]) == "oneshot"


def test_save_without_placement_stores_none(tmp_path: Path) -> None:
    client, db_path = _stump_client(tmp_path)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1"})
    assert JobStore(db_path).load_placement(resp.json()["job_id"]) is None


@pytest.mark.parametrize("bad", [{"kind": "bogus"}, {"kind": None}, "series", {}])
def test_save_placement_invalid_is_422(tmp_path: Path, bad: object) -> None:
    client, _ = _stump_client(tmp_path)
    resp = client.post("/api/save", json={"source": "danbooru", "post_id": "1", "placement": bad})
    assert resp.status_code == 422


class _FakeStumpTarget:
    def trash_token(self, source: str, post_id: str) -> str | None:
        return None

    def suggest(self, post: Post) -> Any:
        from app.targets.placement import Plan

        return Plan("series", "Root", "2", "[A] Root", "folder", ("Root.cbz",))


def test_placement_endpoint(tmp_path: Path) -> None:
    client, _ = _stump_client(tmp_path)
    client.app.state.stump_target = _FakeStumpTarget()  # type: ignore[attr-defined]
    resp = client.get("/api/save/placement", params={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 200
    assert resp.json() == {
        "kind": "series",
        "series": "Root",
        "number": "2",
        "joins_existing": True,
        "moves_first": True,
        "reason": "folder",
        "possible": None,
    }


def test_placement_endpoint_possible(tmp_path: Path) -> None:
    from app.library.series_suggest import Possible
    from app.targets.placement import Plan

    class _Unsure(_FakeStumpTarget):
        def suggest(self, post: Post) -> Any:
            poss = Possible("[A] Root Name", 0.7149, {"A1": 1.0})
            return Plan("oneshot", None, "", None, "possible", possible=poss)

    client, _ = _stump_client(tmp_path)
    client.app.state.stump_target = _Unsure()  # type: ignore[attr-defined]
    body = client.get("/api/save/placement", params={"source": "danbooru", "post_id": "1"}).json()
    assert body["kind"] == "oneshot"
    assert body["reason"] == "possible"
    assert body["possible"] == {"title": "Root Name", "folder": "[A] Root Name", "score": 0.71}


def _nhentai_client(tmp_path: Path) -> tuple[TestClient, FakeSource]:
    client, _ = _stump_client(tmp_path)
    fake = FakeSource("nhentai")
    fake.target = "stump"
    fake.posts["7"] = _make_post("nhentai", "7")
    client.app.state.sources = {"nhentai": fake}  # type: ignore[attr-defined]
    client.app.state.stump_target = _FakeStumpTarget()  # type: ignore[attr-defined]
    return client, fake


def test_placement_reuses_book_cache_for_nhentai(tmp_path: Path) -> None:
    from app.api.media_web_pages import _load_meta, _nhentai

    client, fake = _nhentai_client(tmp_path)

    class _Req:
        app = client.app

    req = cast(Any, _Req())
    _load_meta(req, _nhentai(req), "7")  # the book page load
    assert fake.calls == ["7"]
    resp = client.get("/api/save/placement", params={"source": "nhentai", "post_id": "7"})
    assert resp.status_code == 200
    assert client.post("/api/save", json={"source": "nhentai", "post_id": "7"}).status_code == 202
    assert fake.calls == ["7"]  # no second get_post


def test_placement_fetches_when_book_not_cached(tmp_path: Path) -> None:
    client, fake = _nhentai_client(tmp_path)
    resp = client.get("/api/save/placement", params={"source": "nhentai", "post_id": "7"})
    assert resp.status_code == 200
    assert fake.calls == ["7"]


def test_parallel_book_loads_share_one_get_post(tmp_path: Path) -> None:
    import threading

    from app.api.media_web_pages import _load_meta, _nhentai

    client, fake = _nhentai_client(tmp_path)

    class _Req:
        app = client.app

    req = cast(Any, _Req())
    src = _nhentai(req)
    threads = [threading.Thread(target=_load_meta, args=(req, src, "7")) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fake.calls == ["7"]


def test_placement_endpoint_not_stump(tmp_path: Path) -> None:
    client, _, _ = make_client(tmp_path)
    resp = client.get("/api/save/placement", params={"source": "danbooru", "post_id": "1"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "no_target"


def test_placement_endpoint_unknown_post(tmp_path: Path) -> None:
    client, _ = _stump_client(tmp_path)
    client.app.state.stump_target = _FakeStumpTarget()  # type: ignore[attr-defined]
    resp = client.get("/api/save/placement", params={"source": "danbooru", "post_id": "99"})
    assert resp.status_code == 404


def test_job_thumb_goes_through_media_proxy(tmp_path: Path) -> None:
    """A queue row never carries a site CDN URL, only the media proxy path."""
    client, _, _ = make_client(tmp_path)
    job_id = client.post("/api/save", json={"source": "danbooru", "post_id": "1"}).json()["job_id"]
    one = client.get(f"/api/jobs/{job_id}").json()
    assert one["thumb_url"] == "/api/media/web/danbooru/1/thumb"
    listed = client.get("/api/jobs").json()["items"]
    assert [j["thumb_url"] for j in listed] == ["/api/media/web/danbooru/1/thumb"]
    assert "x/t.jpg" not in client.get("/api/jobs").text


def test_book_hidden_by_rule_names_layer_and_tag(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from app.api.media_web_pages import _load_meta, _nhentai, _Refusal
    from app.filters.rules import RuleSet

    client, fake = _nhentai_client(tmp_path)
    fake.posts["7"].tags = {"general": ["pregnant"]}

    class _Req:
        app = client.app

    req = cast(Any, _Req())
    rules = RuleSet(version=1, reject=["pregnant"], warn=[], require=[], mapping=[])
    with (
        patch("app.api.media_web_pages.load_rules", return_value=rules),
        caplog.at_level("INFO", logger="pearlie.media_web_pages"),
        pytest.raises(_Refusal) as exc,
    ):
        _load_meta(req, _nhentai(req), "7")
    assert exc.value.code == "hidden_by_rule"
    assert exc.value.message == "Hidden by your reject rule: pregnant"
    assert "layer=reject rule=pregnant tag=pregnant" in caplog.text


def test_book_upstream_failure_is_named_and_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    from app.api.media_web_pages import _load_meta, _nhentai, _Refusal

    client, _ = _nhentai_client(tmp_path)

    class _Req:
        app = client.app

    req = cast(Any, _Req())
    with caplog.at_level("INFO", logger="pearlie.media_web_pages"), pytest.raises(_Refusal) as exc:
        _load_meta(req, _nhentai(req), "999")  # not in the fake source
    assert exc.value.status == 404
    assert exc.value.message == "nhentai: not found"
    assert "book load failed: gid=999 reason=upstream" in caplog.text


def test_list_default_cap_and_offset(tmp_path: Path) -> None:
    client, _, db_path = make_client(tmp_path)
    store = JobStore(db_path)
    ids = [store.enqueue(_make_post("danbooru", str(n)), "stash", "t", "u") for n in range(503)]
    items = client.get("/api/jobs").json()["items"]
    assert len(items) == 500
    assert items[0]["id"] == ids[-1]
    older = client.get("/api/jobs?limit=500&offset=500").json()["items"]
    assert [j["id"] for j in older] == ids[2::-1]
    assert len(client.get("/api/jobs?limit=2&offset=1").json()["items"]) == 2
    assert client.get("/api/jobs?limit=501").status_code == 422
