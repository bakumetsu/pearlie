"""Reader settings router: one global set (mode, fit, dir, zoom, turn) for all books and devices."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, ValidationError

from app.db import connect

router = APIRouter(prefix="/api")

KEY = "reader.settings"


class ReaderSettings(BaseModel):
    mode: Literal["single", "spread", "scroll"] | None = None
    fit: Literal["width", "height", "both", "actual"] = "both"
    dir: Literal["ltr", "rtl"] = "ltr"
    zoom: int = Field(default=100, ge=50, le=300)
    turn: Literal["none", "slide", "swipe"] = "slide"


class ReaderSettingsState(BaseModel):
    stored: bool
    settings: ReaderSettings


def _read(request: Request) -> str | None:
    if request.app.state.settings.mode == "fixture":
        mem: dict[str, str] = getattr(request.app.state, "reader_settings_mem", {})
        return mem.get(KEY)
    conn = connect(request.app.state.settings.db_path)
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (KEY,)).fetchone()
    finally:
        conn.close()
    return row["value"] if row is not None else None


@router.get("/reader-settings", response_model=ReaderSettingsState)
def get_reader_settings(request: Request) -> ReaderSettingsState:
    raw = _read(request)
    if raw is None:
        return ReaderSettingsState(stored=False, settings=ReaderSettings())
    try:
        return ReaderSettingsState(stored=True, settings=ReaderSettings.model_validate_json(raw))
    except ValidationError:
        return ReaderSettingsState(stored=False, settings=ReaderSettings())


@router.put("/reader-settings", response_model=ReaderSettings)
def put_reader_settings(request: Request, body: ReaderSettings) -> ReaderSettings:
    value = body.model_dump_json()
    if request.app.state.settings.mode == "fixture":
        mem: dict[str, str] | None = getattr(request.app.state, "reader_settings_mem", None)
        if mem is None:
            mem = {}
            request.app.state.reader_settings_mem = mem
        mem[KEY] = value
    else:
        conn = connect(request.app.state.settings.db_path)
        try:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (KEY, value),
            )
            conn.commit()
        finally:
            conn.close()
    return body
