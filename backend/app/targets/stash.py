"""Stash save target for Pearlie."""

from __future__ import annotations

import hashlib
import logging
import os
import posixpath
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app import logs
from app.config import Settings
from app.db import connect
from app.library.trash import TrashStore
from app.models import Problem
from app.sources.base import Post, Source
from app.sources.throttle import Throttle
from app.targets import destinations
from app.targets.stash_client import StashClient, StashError

logger = logging.getLogger("pearlie.save")

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".webm"}
TEMP_PREFIX = "pearlie-"


_NON_MEDIA_TYPES = frozenset({"application/json", "application/xml", "application/xhtml+xml"})


class SaveError(Exception):
    """Error raised during a save operation."""

    def __init__(self, code: str, message: str, status: int = 502) -> None:
        self.code = code
        self.message = message
        self.status = status
        super().__init__(message)


class PendingScan(BaseModel):
    """A placed file that waits for a Stump library scan."""

    library_id: str
    name: str
    stump_path: str
    source: str = ""
    post_id: str = ""


class SaveResult(BaseModel):
    """Result of a save operation."""

    status: Literal["saved", "duplicate"]
    image_id: str | None = None
    dest_path: str | None = None
    pending_scan: PendingScan | None = None
    notices: list[Problem] = Field(default_factory=list)


def normalize_tag(tag: str) -> str:
    """Normalise a tag: underscores to spaces, lowercase, collapse whitespace."""
    return re.sub(r"\s+", " ", tag.replace("_", " ").lower()).strip()


def _safe(value: str) -> str:
    """Replace characters outside [A-Za-z0-9._-] with underscores."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", value)


def _md5_of(path: Path) -> str:
    """Compute the MD5 hex digest of a file in 1 MiB chunks."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _retry_after(resp: httpx.Response) -> float | None:
    """Parse the Retry-After header as a float, or None if absent or non-numeric."""
    val = resp.headers.get("retry-after")
    if val is None:
        return None
    try:
        return float(val)
    except ValueError:
        return None


def move_into(temp: Path, target: Path) -> None:
    """Move *temp* to *target*; a cross-device copy goes to a .part file first.

    On a failed copy the .part file is removed and *temp* stays, so no partial file
    is left in the library.
    """
    try:
        os.replace(temp, target)
        return
    except OSError:
        pass
    part = target.with_name(target.name + ".part")
    try:
        shutil.copyfile(temp, part)
        os.replace(part, target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    temp.unlink(missing_ok=True)


class StashTarget:
    """Stash save target."""

    def __init__(
        self,
        settings: Settings,
        client: StashClient | None,
        http: httpx.Client,
        sources: dict[str, Source],
        throttles: dict[str, Throttle] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._c = client
        self._http = http
        self._sources = sources
        self._throttles = throttles or {}
        self._sleep = sleep
        self._clock = clock

    def set_client(self, client: StashClient) -> None:
        self._c = client

    @property
    def _client(self) -> StashClient:
        if self._c is None:
            raise SaveError("not_configured", "Stash is not configured", 503)
        return self._c

    @_client.setter
    def _client(self, client: StashClient) -> None:
        self._c = client

    def _check_host(self, post: Post) -> str:
        """Validate that the file URL host is allowed for the post's source."""
        url = post.file_url
        if not url:
            raise SaveError("no_file", "post has no file url", 422)
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise SaveError("host_not_allowed", f"file host not allowed for {post.source}", 422)
        source = self._sources.get(post.source)
        if source is None or parsed.hostname not in source.file_hosts:
            raise SaveError("host_not_allowed", f"file host not allowed for {post.source}", 422)
        return url

    def _ext(self, url: str) -> str:
        """Extract the file extension from a URL and validate it."""
        ext = posixpath.splitext(posixpath.basename(urlparse(url).path))[1].lower()
        if ext not in ALLOWED_EXT:
            raise SaveError("bad_extension", "file type not allowed", 422)
        return ext

    def _temp_path(self, post: Post, md5: str, ext: str, part: bool) -> Path:
        """Build the temp file path (creating the directory if needed)."""
        temp_dir = self._settings.stash_temp_dir
        temp_dir.mkdir(parents=True, exist_ok=True)
        name = f"{TEMP_PREFIX}{_safe(post.source)}-{_safe(post.post_id)}-{md5}{ext}"
        if part:
            name += ".part"
        return temp_dir / name

    @staticmethod
    def _fail_log(
        step: str,
        code: str,
        url: str = "",
        status: int | None = None,
        error: str = "",
        detail: str = "",
    ) -> None:
        parts = [f"step={step}", f"code={code}"]
        if url:
            parts.append(logs.safe_url(url))
        if status is not None:
            parts.append(f"status={status}")
        if error:
            parts.append(f"error={error}")
        if detail:
            parts.append(detail)
        logger.error("%s%s", logs.ctx(), " ".join(parts))

    _VIDEO_EXT = {".mp4", ".webm"}

    def _download(self, url: str, post: Post, ext: str, lenient: bool = False) -> tuple[Path, str]:
        """Stream the file to a temp .part file and verify size/MD5."""
        md5_placeholder = (post.md5 or "unknown").lower()
        part_path = self._temp_path(post, md5_placeholder, ext, part=True)
        h = hashlib.md5()
        bytes_written = 0
        content_length: str | None = None

        throttle = self._throttles.get(post.source)
        if throttle:
            throttle.wait()

        started = self._clock()
        status: int | None = None
        ctype = ""
        try:
            with self._http.stream("GET", url, follow_redirects=False) as response:
                status = response.status_code
                if throttle:
                    throttle.report(response.status_code, _retry_after(response))
                if response.status_code != 200:
                    self._fail_log("download", "download_failed", url, status=status)
                    raise SaveError(
                        "download_failed",
                        f"download returned {response.status_code}",
                        502,
                    )
                ctype = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if not post.md5:
                    if ctype.startswith("text/") or ctype in _NON_MEDIA_TYPES:
                        self._fail_log("download", "bad_content", url, detail=f"type={ctype}")
                        raise SaveError("bad_content", "download is not a media file", 502)
                content_length = response.headers.get("content-length")
                if content_length is not None and not (
                    content_length.strip().isascii() and content_length.strip().isdigit()
                ):
                    content_length = None  # a bad header counts as missing
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    # Content-Length counts the encoded bytes; we write the decoded ones.
                    content_length = None
                with open(part_path, "wb") as f:
                    for chunk in response.iter_bytes():
                        f.write(chunk)
                        h.update(chunk)
                        bytes_written += len(chunk)
        except httpx.HTTPError as e:
            part_path.unlink(missing_ok=True)
            self._fail_log("download", "download_failed", url, error=type(e).__name__)
            raise SaveError("download_failed", "download failed", 502) from None
        except SaveError:
            raise
        except Exception:
            part_path.unlink(missing_ok=True)
            raise

        digest = h.hexdigest()
        ms = int((self._clock() - started) * 1000)
        info = f"status={status} bytes={bytes_written} content_length={content_length} ms={ms}"
        info += f" md5_expected={post.md5 or 'none'} md5_got={digest}"

        if bytes_written == 0:
            part_path.unlink(missing_ok=True)
            self._fail_log("download", "size_mismatch", url, detail=info)
            raise SaveError("size_mismatch", "downloaded file is empty", 502)
        if content_length is not None and int(content_length.strip()) != bytes_written:
            part_path.unlink(missing_ok=True)
            self._fail_log("download", "size_mismatch", url, detail=info)
            raise SaveError("size_mismatch", "downloaded size differs from Content-Length", 502)
        if post.md5 and post.md5.lower() != digest:
            host = urlparse(url).hostname or ""
            if (
                lenient
                and ext in self._VIDEO_EXT
                and ctype.startswith("video/")
                and bytes_written > 0
                and (content_length is None or int(content_length.strip()) == bytes_written)
            ):
                logger.warning(
                    "%sstep=download md5_mismatch_accepted "
                    "post=%s host=%s md5_expected=%s md5_got=%s",
                    logs.ctx(),
                    post.post_id,
                    host,
                    post.md5.lower(),
                    digest,
                )
            else:
                part_path.unlink(missing_ok=True)
                self._fail_log("download", "md5_mismatch", url, detail=info)
                raise SaveError("md5_mismatch", "downloaded file does not match the post MD5", 502)
        match = "yes" if post.md5 else "n/a"
        logger.info("%sstep=download %s %s match=%s", logs.ctx(), logs.safe_url(url), info, match)

        final_path = self._temp_path(post, digest, ext, part=False)
        os.replace(part_path, final_path)
        return final_path, digest

    def _move(
        self,
        temp: Path,
        folder: str,
        name_base: str,
        md5: str,
        notices: list[Problem],
    ) -> tuple[Path, bool]:
        """Move temp file into the destination folder, handling name clashes."""
        dest_dir = Path(folder)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / name_base

        if target.exists():
            if _md5_of(target) == md5:
                temp.unlink()
                return (target, True)
            stem = target.stem
            suffix = target.suffix
            counter = 2
            while True:
                candidate = dest_dir / f"{stem}_{counter}{suffix}"
                if not candidate.exists():
                    target = candidate
                    break
                counter += 1
            notices.append(Problem(code="name_clash", message=f"renamed to {target.name}"))

        move_into(temp, target)

        return (target, False)

    def cleanup_temp(self) -> list[str]:
        """Remove stale temp files, keeping those with active jobs."""
        temp_dir = self._settings.stash_temp_dir
        deleted: list[str] = []
        if not temp_dir.exists():
            return deleted

        conn = connect(self._settings.db_path)
        try:
            active_jobs = [
                (r["source"], r["post_id"])
                for r in conn.execute(
                    "SELECT source, post_id FROM jobs "
                    "WHERE status IN ('queued', 'running', 'failed')"
                )
            ]
            for f in temp_dir.iterdir():
                if not f.name.startswith(TEMP_PREFIX):
                    continue
                if f.name.endswith(".part"):
                    f.unlink()
                    deleted.append(f.name)
                    continue

                if any(
                    f.name.startswith(f"{TEMP_PREFIX}{_safe(src)}-{_safe(pid)}-")
                    for src, pid in active_jobs
                ):
                    continue

                f.unlink()
                deleted.append(f.name)
        finally:
            conn.close()

        if deleted:
            logger.info("step=cleanup_temp removed=%d files=%s", len(deleted), ",".join(deleted))
        return deleted

    def save(self, post: Post, tags: list[str]) -> SaveResult:
        """Save one post to Stash.

        No throttling here: one download at a time per site is the worker's job.
        """
        notices: list[Problem] = []

        dup = self._dedupe(post.source, post.post_id, post.md5)
        if dup is not None:
            img, via = dup
            logger.info("%sstep=dedupe duplicate via=%s image=%s", logs.ctx(), via, img or "none")
            return SaveResult(
                status="duplicate",
                image_id=img or None,
                notices=[
                    Problem(
                        code="duplicate",
                        message=f"already saved ({via})" + (f", image {img}" if img else ""),
                    )
                ],
            )

        url = self._check_host(post)
        ext = self._ext(url)

        pp, ps, _env = destinations.get_mapping(
            self._settings.db_path,
            self._settings.stash_path_prefix_pearlie,
            self._settings.stash_path_prefix_stash,
        )
        folder = destinations.resolve(
            self._settings.db_path,
            post.source,
            self._settings.stash_default_dir.as_posix(),
        )
        try:
            folder = destinations.validate_folder(folder, self._client.library_paths(), pp, ps)
        except destinations.DestinationError as e:
            raise SaveError(e.code, e.message, e.status) from e

        source_obj = self._sources.get(post.source)
        url_host = urlparse(url).hostname or ""
        lenient = url_host in getattr(source_obj, "reencoded_hosts", frozenset())
        temp, md5 = self._download(url, post, ext, lenient=lenient)
        index_md5 = post.md5 or md5

        if post.md5 is None:
            dup = self._dedupe(post.source, post.post_id, md5)
            if dup is not None:
                temp.unlink(missing_ok=True)
                img, via = dup
                logger.info(
                    "%sstep=dedupe duplicate via=%s image=%s", logs.ctx(), via, img or "none"
                )
                return SaveResult(
                    status="duplicate",
                    image_id=img or None,
                    notices=[
                        Problem(
                            code="duplicate",
                            message=f"already saved ({via})" + (f", image {img}" if img else ""),
                        )
                    ],
                )

        dest, resumed = self._move(
            temp,
            folder,
            f"{_safe(post.source)}_{_safe(post.post_id)}{ext}",
            md5,
            notices,
        )
        clash = next((n.message for n in notices if n.code == "name_clash"), "no")
        logger.info(
            "%sstep=move temp=%s dest=%s resumed=%s clash=%s",
            logs.ctx(),
            temp.name,
            dest.as_posix(),
            "yes" if resumed else "no",
            clash,
        )

        stash_path = destinations.to_stash_path(dest.as_posix(), pp, ps)
        logger.info("%sstep=path_sent disk=%s stash=%s", logs.ctx(), dest.as_posix(), stash_path)
        logger.debug("%sstep=path_mapping pearlie_prefix=%s stash_prefix=%s", logs.ctx(), pp, ps)

        try:
            try:
                job = self._client.metadata_scan(stash_path)
                self._scan(job)
            except StashError as e:
                self._fail_log("scan", e.code, error=e.message)
                raise

            kind = "video" if ext in self._VIDEO_EXT else "image"
            if kind == "video":
                image_id = self._client.find_scene_by_path(stash_path)
                if image_id is None:
                    image_id = self._client.find_image_by_path(stash_path)
                    if image_id is not None:
                        kind = "image"
            else:
                image_id = self._client.find_image_by_path(stash_path)
                if image_id is None:
                    image_id = self._client.find_scene_by_path(stash_path)
                    if image_id is not None:
                        kind = "video"
            logger.info(
                "%sstep=lookup path=%s result=%s kind=%s",
                logs.ctx(),
                stash_path,
                image_id or "none",
                kind,
            )
            if image_id is None:
                self._lookup_miss(dest, stash_path, md5)
                raise SaveError("image_not_found", "Stash did not index the file", 502)
        except BaseException:
            # Any failure (also a cancel) before the row exists (not only SaveError/StashError)
            # must not leave a placed file that nothing tracks.
            self._discard_orphan(dest, resumed)
            raise

        created: list[str] = []
        try:
            tag_ids, created = self._tag_ids(tags)
            if kind == "video":
                self._client.update_item(
                    "scenes",
                    image_id,
                    {"tag_ids": tag_ids, "urls": [post.source_url] if post.source_url else []},
                )
            else:
                self._client.image_update(
                    image_id,
                    tag_ids,
                    [post.source_url] if post.source_url else [],
                )
            logger.info(
                "%sstep=tags applied=%d created=%s imageUpdate=ok",
                logs.ctx(),
                len(tag_ids),
                ",".join(created) or "none",
            )
        except StashError as e:
            logger.warning("%sstep=tags code=%s imageUpdate=failed", logs.ctx(), e.code)
            msg = "tags and url could not be applied in Stash"
            notices.append(Problem(code="tags_not_applied", message=msg))
        if created:
            notices.append(
                Problem(
                    code="tags_created",
                    message="created tags: " + ", ".join(created),
                )
            )

        self._record(post, index_md5, image_id, kind)
        logger.info(
            "%sstep=record source=%s post=%s md5=%s image=%s kind=%s",
            logs.ctx(),
            post.source,
            post.post_id,
            index_md5,
            image_id,
            kind,
        )

        return SaveResult(
            status="saved",
            image_id=image_id,
            dest_path=stash_path,
            notices=notices,
        )

    def _discard_orphan(self, dest: Path, resumed: bool) -> None:
        """Remove a file this save put in the library when Stash never took it.

        Nothing tracks it (no saved_items row), so a retry would only add a
        numbered copy. A file that was already there (resumed) is left alone.
        """
        if resumed:
            return
        try:
            dest.unlink(missing_ok=True)
            logger.info("%sstep=cleanup removed=%s", logs.ctx(), dest.as_posix())
        except OSError as e:
            logger.warning(
                "%sstep=cleanup failed path=%s error=%s",
                logs.ctx(),
                dest.as_posix(),
                type(e).__name__,
            )

    def _lookup_miss(self, dest: Path, stash_path: str, md5: str) -> None:
        """Evidence for a lookup miss (read-only; every failure here is swallowed)."""
        try:
            size = dest.stat().st_size if dest.exists() else None
        except OSError:
            size = None
        logger.warning(
            "%sstep=lookup_miss path=%s exists_on_disk=%s size=%s",
            logs.ctx(),
            stash_path,
            "yes" if size is not None else "no",
            size if size is not None else "n/a",
        )
        try:
            roots = self._client.library_paths()
            logger.warning("%sstep=lookup_miss stash_library_paths=%s", logs.ctx(), roots)
        except Exception as e:
            logger.warning(
                "%sstep=lookup_miss library_paths failed error=%s", logs.ctx(), type(e).__name__
            )
        try:
            other = self._client.find_image_by_checksum(md5)
            logger.warning(
                "%sstep=lookup_miss checksum=%s found_elsewhere=%s",
                logs.ctx(),
                md5,
                other or "no",
            )
        except Exception as e:
            logger.warning(
                "%sstep=lookup_miss checksum query failed error=%s", logs.ctx(), type(e).__name__
            )
        logger.error(
            "%sstep=lookup code=image_not_found path=%s md5=%s", logs.ctx(), stash_path, md5
        )

    def drop_if_gone(self, image_id: str, kind: str = "image") -> bool:
        """Drop the index rows of *image_id* when Stash no longer has that image.

        One lookup per dedupe hit. A Stash error or a row without an image id
        keeps the row: only a clear "not found" counts as gone.
        """
        if not image_id:
            return False
        if TrashStore(self._settings.db_path, self._settings.trash_dir).active_for_entity(
            "stash", image_id
        ):
            return False
        try:
            entity = (
                self._client.get_scene(image_id)
                if kind == "video"
                else self._client.get_image(image_id)
            )
            if entity is not None:
                return False
        except Exception as e:
            logger.warning(
                "%sstep=dedupe stale check failed image=%s error=%s",
                logs.ctx(),
                image_id,
                type(e).__name__,
            )
            return False
        conn = connect(self._settings.db_path)
        try:
            conn.execute(
                "DELETE FROM saved_items WHERE target = 'stash' AND image_id = ?",
                (image_id,),
            )
            conn.commit()
        finally:
            conn.close()
        logger.info("%sstep=dedupe stale index row dropped image=%s", logs.ctx(), image_id)
        return True

    def _dedupe(self, source: str, post_id: str, md5: str | None) -> tuple[str, str] | None:
        md5 = md5.lower() if md5 else md5
        trashed = TrashStore(self._settings.db_path, self._settings.trash_dir).find_in_trash(
            source, post_id, md5
        )
        if trashed is not None:
            return (trashed["entity_id"], "in trash")
        conn = connect(self._settings.db_path)
        try:
            hits: list[tuple[str, str, str]] = []
            cur = conn.execute(
                "SELECT image_id, kind FROM saved_items WHERE source = ? AND post_id = ?",
                (source, post_id),
            )
            row = cur.fetchone()
            if row is not None:
                hits.append((row["image_id"] or "", row["kind"] or "image", "saved_items by post"))
            if md5:
                cur = conn.execute(
                    "SELECT image_id, kind FROM saved_items WHERE md5 = ? LIMIT 1",
                    (md5,),
                )
                row = cur.fetchone()
                if row is not None:
                    hits.append(
                        (row["image_id"] or "", row["kind"] or "image", "saved_items by md5")
                    )
        finally:
            conn.close()

        gone: set[str] = set()
        for image_id, kind, via in hits:
            if image_id in gone:
                continue
            if self.drop_if_gone(image_id, kind):
                gone.add(image_id)
                continue
            return (image_id, via)

        if md5:
            img = self._client.find_image_by_checksum(md5)
            if img:
                self._insert(source, post_id, md5, img)
                return (img, "Stash checksum")
        return None

    def _record(self, post: Post, md5: str, image_id: str, kind: str = "image") -> None:
        self._insert(post.source, post.post_id, md5, image_id, kind)

    def _insert(
        self, source: str, post_id: str, md5: str | None, image_id: str, kind: str = "image"
    ) -> None:
        md5 = md5.lower() if md5 else md5
        conn = connect(self._settings.db_path)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO saved_items "
                "(source, post_id, md5, target, image_id, kind) "
                "VALUES (?, ?, ?, 'stash', ?, ?)",
                (source, post_id, md5, image_id, kind),
            )
            conn.commit()
        finally:
            conn.close()

    def _scan(self, job_id: str) -> None:
        started = self._clock()
        deadline = started + self._settings.stash_scan_timeout_s
        polls = 0
        while True:
            job = self._client.find_job(job_id)
            polls += 1
            status = job["status"]
            ms = int((self._clock() - started) * 1000)
            if status == "FINISHED":
                logger.info(
                    "%sstep=scan scan_job=%s status=%s polls=%d ms=%d",
                    logs.ctx(),
                    job_id,
                    status,
                    polls,
                    ms,
                )
                return
            if status == "UNKNOWN":
                # Stash dropped the finished job from its queue; the lookup
                # after the scan decides whether the file was indexed.
                logger.info(
                    "%sstep=scan scan_job=%s status=gone polls=%d ms=%d",
                    logs.ctx(),
                    job_id,
                    polls,
                    ms,
                )
                return
            if status in ("FAILED", "CANCELLED"):
                self._fail_log(
                    "scan",
                    "scan_failed",
                    detail=f"scan_job={job_id} status={status} polls={polls} ms={ms}",
                )
                raise SaveError("scan_failed", "Stash scan failed", 502)
            if self._clock() >= deadline:
                self._fail_log(
                    "scan",
                    "scan_timeout",
                    detail=f"scan_job={job_id} status={status} polls={polls} ms={ms}",
                )
                raise SaveError("scan_timeout", "Stash scan timed out", 504)
            self._sleep(1.0)

    def _tag_ids(self, tags: list[str]) -> tuple[list[str], list[str]]:
        seen: set[str] = set()
        names: list[str] = []
        for t in tags:
            n = normalize_tag(t)
            if n and n not in seen:
                seen.add(n)
                names.append(n)
        ids: list[str] = []
        created: list[str] = []
        hits = self._client.find_tags_many(names) if names else {}
        for n in names:
            tid, was_created = self._tag_id(n, hits[n])
            ids.append(tid)
            if was_created:
                created.append(n)
        return ids, created

    def _tag_id(self, name: str, hits: list[dict] | None = None) -> tuple[str, bool]:
        if hits is None:
            hits = self._client.find_tags(name)
        for h in hits:
            if h["name"].lower() == name:
                return h["id"], False
        try:
            return self._client.tag_create(name), True
        except StashError:
            for h in self._client.find_tags(name):
                if h["name"].lower() == name:
                    return h["id"], False
            raise
