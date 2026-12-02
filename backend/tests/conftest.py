import ssl
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        mode="fixture",
        db_path=tmp_path / "p.db",
        static_dir=tmp_path / "nostatic",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


@pytest.fixture(autouse=True)
def _allowed_test_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Starlette's default Host 'localhost' is not on the Host allowlist; use localhost."""
    original_init = TestClient.__init__

    def _patched_init(self: TestClient, *args: Any, **kwargs: Any) -> None:
        if len(args) < 2:
            kwargs.setdefault("base_url", "http://localhost")
        original_init(self, *args, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", _patched_init)


@pytest.fixture(autouse=True)
def _same_origin_header(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutating /api routes require Origin; browsers always send it."""
    if request.node.get_closest_marker("no_default_origin"):
        return
    original_init = TestClient.__init__

    def _patched_init(self: TestClient, *args: Any, **kwargs: Any) -> None:
        original_init(self, *args, **kwargs)
        self.headers.setdefault("Origin", str(self.base_url).rstrip("/"))

    monkeypatch.setattr(TestClient, "__init__", _patched_init)


_ssl_contexts: dict[tuple, ssl.SSLContext] = {}


@pytest.fixture(autouse=True)
def _cached_ssl_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every httpx.Client loads the CA bundle (about 0.15 s); build each context once per run."""
    original = ssl.create_default_context

    def _cached(*args: Any, **kwargs: Any) -> ssl.SSLContext:
        key = (args, tuple(sorted(kwargs.items())))
        if key not in _ssl_contexts:
            _ssl_contexts[key] = original(*args, **kwargs)
        return _ssl_contexts[key]

    monkeypatch.setattr(ssl, "create_default_context", _cached)
