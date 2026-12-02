"""Update API: status, settings, and apply endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.api.errors import ApiError
from app.api.guard import write_guard
from app.db import connect, schema_version
from app.jobs.store import JobStore
from app.update import runner
from app.update import version as update_version

router = APIRouter(prefix="/api/update")

_STARTED_AT = datetime.now(UTC).isoformat(timespec="seconds")


# ── Pydantic models ──────────────────────────────────────────────────────────


class InstalledOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    channel: str
    commit: str | None


class LatestOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    commit: str | None
    url: str


class RollbackOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    schema_: Literal["same", "changed", "unknown"] = Field(alias="schema")
    backup_at: str | None


class StatusOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    installed: InstalledOut
    latest: LatestOut | None
    available: bool
    checked_at: str | None
    check_enabled: bool
    channel: Literal["main", "dev"]
    state: str
    step: str | None
    error: str | None
    retry_after: int | None
    can_apply: bool
    rollback: RollbackOut | None
    jobs_running: int
    started_at: str
    can_restart: bool


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: Literal["main", "dev"] | None = None
    check_enabled: StrictBool | None = None


class ChangeItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area: str | None
    text: str
    commits: list[str]


class ChangeGroupOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["added", "changed", "deprecated", "removed", "fixed", "security"]
    items: list[ChangeItemOut]


class ChangeEntryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["main", "dev"]
    version: str
    date: str | None
    groups: list[ChangeGroupOut]
    more: int
    more_url: str | None
    source: Literal["release", "commits"]


class ChangelogOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_filter: Literal["main", "dev"]
    unavailable: bool
    stale: bool
    entries: list[ChangeEntryOut]
    whats_new: list[ChangeEntryOut] | None
    has_more: bool


class ApplyOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["running"]


class RestartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force: StrictBool = False


class RestartOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: Literal["restarting"]


class RollbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restore_db: StrictBool = False
    force: StrictBool = False


# ── Settings helpers ─────────────────────────────────────────────────────────


def _get(db_path: Path, key: str) -> str | None:
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def _set(db_path: Path, key: str, value: str) -> None:
    conn = connect(db_path)
    try:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()
    finally:
        conn.close()


# ── Shared status builder ────────────────────────────────────────────────────


def _status(request: Request, refresh: bool, manual: bool) -> StatusOut:
    app_state = request.app.state
    db_path: Path = app_state.settings.db_path
    mode: str = app_state.settings.mode
    root: Path = app_state.update_root
    run = app_state.update_run
    checker = app_state.update_checker

    raw_channel = _get(db_path, "update.channel")
    channel: Literal["main", "dev"] = raw_channel if raw_channel in ("main", "dev") else "main"

    raw_check = _get(db_path, "update.check")
    check_enabled = raw_check != "off"  # default "on"

    if refresh and (check_enabled or manual):
        result = checker.check(channel, force=True)
    else:
        result = checker.cached(channel)

    installed = update_version.current_version()

    available = False
    if result and result.latest:
        latest_ref = result.latest.version if channel == "main" else (result.latest.commit or "")
        installed_ref = installed.version if channel == "main" else (installed.commit or "")
        available = update_version.is_newer(latest_ref, installed_ref, channel)

    status = runner.effective_status(root, run)
    state: str = status.get("state") or "idle"
    step: str | None = status.get("step")
    status_error: str | None = status.get("error")
    check_error: str | None = result.error if result else None
    # check error wins only when status-file error is absent
    error: str | None = status_error if status_error is not None else check_error

    if state == "idle" and runner.is_running(run=run):
        state = "running"

    can_apply = mode == "real" and runner.supported(root)

    rollback: RollbackOut | None = None
    if can_apply:
        prev = runner.read_previous(root)
        if prev is not None:
            prev_version, prev_schema, backup_at = prev
            live = schema_version(db_path)
            if prev_schema is None:
                verdict: Literal["same", "changed", "unknown"] = "unknown"
            elif live > prev_schema:
                verdict = "changed"
            else:
                verdict = "same"
            rollback = RollbackOut(version=prev_version, schema=verdict, backup_at=backup_at)

    latest_out: LatestOut | None = None
    if result and result.latest:
        latest_out = LatestOut(
            version=result.latest.version,
            commit=result.latest.commit,
            url=result.latest.url,
        )

    return StatusOut(
        installed=InstalledOut(
            version=installed.version,
            channel=installed.channel,
            commit=installed.commit,
        ),
        latest=latest_out,
        available=available,
        checked_at=result.checked_at if result else None,
        check_enabled=check_enabled,
        channel=channel,
        state=state,
        step=step,
        error=error,
        retry_after=result.retry_after if result else None,
        can_apply=can_apply,
        rollback=rollback,
        jobs_running=JobStore(db_path).count_running(),
        started_at=_STARTED_AT,
        can_restart=can_apply,
    )


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/status")
def get_status(
    request: Request,
    refresh: bool = Query(False),
    manual: bool = Query(False),
) -> StatusOut:
    return _status(request, refresh, manual)


@router.get("/changelog")
def get_changelog(
    request: Request,
    refresh: bool = Query(False),
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=10),
) -> ChangelogOut:
    app_state = request.app.state
    db_path: Path = app_state.settings.db_path
    checker = app_state.update_checker

    raw_channel = _get(db_path, "update.channel")
    own: Literal["main", "dev"] = raw_channel if raw_channel in ("main", "dev") else "main"
    enabled = _get(db_path, "update.check") != "off"

    def latest(view: str) -> Any:
        """Latest of a channel: cached; a check only for the user's own channel."""
        result = checker.cached(view)
        if result is None and enabled and view == own:
            result = checker.check(view)
        return result.latest if result else None

    main_latest, dev_latest = latest("main"), latest("dev")
    installed = update_version.current_version()
    data = app_state.update_changelog.get(
        own,
        installed_version=installed.version,
        installed_commit=installed.commit,
        installed_known=not (installed.channel == "dev" and installed.commit is None),
        latest_main=main_latest.version if main_latest else None,
        dev_head=dev_latest.commit if dev_latest else None,
        dev_label=dev_latest.version if dev_latest else None,
        enabled=enabled,
        force=refresh,
        offset=offset,
        limit=limit,
    )
    return ChangelogOut.model_validate(data)


@router.put("/settings", dependencies=[Depends(write_guard)])
def put_settings(request: Request, body: SettingsIn) -> StatusOut:
    if body.channel is None and body.check_enabled is None:
        raise ApiError(422, "invalid", "at least one field required")

    app_state = request.app.state
    db_path: Path = app_state.settings.db_path
    root: Path = app_state.update_root

    if runner.supported(root):
        conf_kw: dict[str, str] = {}
        if body.channel is not None:
            conf_kw["channel"] = body.channel
        if body.check_enabled is not None:
            conf_kw["check"] = "on" if body.check_enabled else "off"
        runner.write_conf(root, **conf_kw)

    if body.channel is not None:
        _set(db_path, "update.channel", body.channel)
    if body.check_enabled is not None:
        _set(db_path, "update.check", "on" if body.check_enabled else "off")

    return _status(request, refresh=False, manual=False)


@router.post("/apply", status_code=202)
def apply_update(request: Request) -> ApplyOut:
    app_state = request.app.state
    db_path: Path = app_state.settings.db_path
    mode: str = app_state.settings.mode
    root: Path = app_state.update_root
    run = app_state.update_run
    checker = app_state.update_checker

    if not (mode == "real" and runner.supported(root)):
        raise ApiError(503, "unsupported", "update not supported here")

    if runner.is_running(run=run):
        raise ApiError(409, "already_running", "update already in progress")

    raw_channel = _get(db_path, "update.channel")
    channel: Literal["main", "dev"] = raw_channel if raw_channel in ("main", "dev") else "main"

    result = checker.cached(channel)
    if result is None and _get(db_path, "update.check") != "off":
        result = checker.check(channel)

    installed = update_version.current_version()
    available = False
    if result and result.latest:
        latest_ref = result.latest.version if channel == "main" else (result.latest.commit or "")
        installed_ref = installed.version if channel == "main" else (installed.commit or "")
        available = update_version.is_newer(latest_ref, installed_ref, channel)

    if not available:
        raise ApiError(409, "up_to_date", "no update available")

    if not runner.start_update(run=run):
        if runner.is_running(run=run):
            raise ApiError(409, "already_running", "update already in progress")
        raise ApiError(500, "start_failed", "could not start update process")

    return ApplyOut(state="running")


def _guard_action(request: Request, force: bool) -> Path:
    app_state = request.app.state
    root: Path = app_state.update_root
    run = app_state.update_run
    if not (app_state.settings.mode == "real" and runner.supported(root)):
        raise ApiError(503, "unsupported", "not supported here")
    if runner.is_running(run=run):
        raise ApiError(409, "already_running", "update already in progress")
    count = JobStore(app_state.settings.db_path).count_running()
    if count and not force:
        raise ApiError(409, "jobs_running", f"{count} jobs are running", count=count)
    return root


@router.post("/restart", status_code=202, dependencies=[Depends(write_guard)])
def restart_server(request: Request, body: RestartIn) -> RestartOut:
    _guard_action(request, body.force)
    if not runner.start_restart(run=request.app.state.update_run):
        raise ApiError(500, "start_failed", "could not restart the server")
    return RestartOut(state="restarting")


@router.post("/rollback", status_code=202, dependencies=[Depends(write_guard)])
def rollback_release(request: Request, body: RollbackIn) -> ApplyOut:
    root = _guard_action(request, body.force)
    if runner.read_previous(root) is None:
        raise ApiError(409, "no_previous", "no earlier version is kept")
    if body.restore_db:
        prev = runner.read_previous(root)
        if prev is None or prev[2] is None:
            raise ApiError(409, "no_backup", "no database backup to restore")
    if not runner.start_rollback(body.restore_db, run=request.app.state.update_run):
        raise ApiError(500, "start_failed", "could not start rollback")
    return ApplyOut(state="running")
