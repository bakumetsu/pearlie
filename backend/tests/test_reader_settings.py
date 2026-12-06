"""Reader settings API tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

RTL = {"mode": "spread", "fit": "width", "dir": "rtl", "zoom": 150, "turn": "swipe"}


def real_client(tmp_path):
    return TestClient(
        create_app(
            Settings(
                mode="real",
                real="search",
                db_path=tmp_path / "p.db",
                static_dir=tmp_path / "nostatic",
                _env_file=None,  # pyright: ignore[reportCallIssue]
            )
        )
    )


@pytest.fixture(params=["fixture", "real"])
def any_client(request, client, tmp_path):
    if request.param == "fixture":
        return client
    return real_client(tmp_path)


def test_get_default_not_stored(any_client):
    r = any_client.get("/api/reader-settings")
    assert r.status_code == 200
    assert r.json() == {
        "stored": False,
        "settings": {"mode": None, "fit": "both", "dir": "ltr", "zoom": 100, "turn": "slide"},
    }


def test_put_then_get(any_client):
    r = any_client.put("/api/reader-settings", json=RTL)
    assert r.status_code == 200
    assert r.json() == RTL
    got = any_client.get("/api/reader-settings").json()
    assert got == {"stored": True, "settings": RTL}


def test_put_overwrites(any_client):
    any_client.put("/api/reader-settings", json=RTL)
    any_client.put("/api/reader-settings", json={**RTL, "dir": "ltr"})
    assert any_client.get("/api/reader-settings").json()["settings"]["dir"] == "ltr"


@pytest.mark.parametrize(
    "body",
    [{"dir": "up"}, {"zoom": 10}, {"zoom": 999}, {"mode": "bogus"}, {"fit": 1}, {"turn": "x"}],
)
def test_put_invalid_422(any_client, body):
    assert any_client.put("/api/reader-settings", json=body).status_code == 422
