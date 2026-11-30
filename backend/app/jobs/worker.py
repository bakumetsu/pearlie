"""Job worker."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from app import logs
from app.jobs.scan_wait import ScanWait
from app.jobs.store import JobStore
from app.models import Problem
from app.sources.base import Post, Source, SourceError
from app.targets.stash import PendingScan, SaveError, SaveResult
from app.targets.stash_client import StashError

if TYPE_CHECKING:
    from app.targets.stump import StumpTarget

logger = logging.getLogger("pearlie.jobs")

JOB_RETENTION_DAYS = 30


class SaveTarget(Protocol):
    def save(self, post: Post, tags: list[str]) -> SaveResult: ...


class JobWorker:
    def __init__(
        self,
        db_path: Path,
        sources: dict[str, Source],
        targets: dict[str, SaveTarget],
        interval_s: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
        workers: int = 1,
        startup_hooks: Sequence[Callable[[], object]] = (),
        scan_wait_s: Callable[[], float] = lambda: 10.0,
    ) -> None:
        self._store = JobStore(db_path)
        self._sources = sources
        self._targets = targets
        self._interval = interval_s
        self._clock = clock
        self._workers = workers
        self._startup_hooks = startup_hooks
        self._busy: set[str] = set()
        self._next_at: dict[str, float] = {}
        self._lock = threading.Lock()
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._stuck: dict[str, tuple[str, str]] = {}
        stump = next(
            (
                cast("StumpTarget", t)
                for t in targets.values()
                if getattr(t, "is_book_target", False)
            ),
            None,
        )
        self.scan_wait: ScanWait | None = (
            ScanWait(stump, self._store, self.finish_saved, wait_s=scan_wait_s, clock=clock)
            if stump is not None
            else None
        )

    def recover(self) -> int:
        count = self._store.requeue_running()
        purged = self._store.purge_finished(JOB_RETENTION_DAYS)
        if purged:
            logger.info("JOBS purged old finished jobs=%d", purged)
        if self.scan_wait is not None:
            pending = self._store.scan_pending()
            for job_id, source_id, library_id, name, stump_path in pending:
                self.scan_wait.add(
                    job_id,
                    source_id,
                    PendingScan(library_id=library_id, name=name, stump_path=stump_path),
                )
            if pending:
                logger.info("STUMP scan wait re-armed after restart jobs=%d", len(pending))
        for hook in self._startup_hooks:
            try:
                hook()
            except Exception as e:
                logger.warning("startup hook failed: %s", type(e).__name__)
        return count

    def start(self) -> None:
        self.recover()
        self._stop.clear()
        if self.scan_wait is not None:
            self.scan_wait.start()
        for n in range(self._workers):
            t = threading.Thread(target=self._loop, name=f"pearlie-job-{n}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        for t in self._threads:
            t.join(timeout=timeout)
        self._threads.clear()
        if self.scan_wait is not None:
            self.scan_wait.stop(timeout)

    def wake(self) -> None:
        with self._cond:
            self._cond.notify_all()

    def _claim(self) -> tuple[str, str] | None:
        with self._lock:
            now = self._clock()
            for job_id, source in self._store.queued():
                if source in self._busy:
                    continue
                if self._next_at.get(source, 0.0) > now:
                    continue
                if self._store.mark_running(job_id):
                    self._busy.add(source)
                    return (job_id, source)
        return None

    def _wait_s(self) -> float:
        with self._lock:
            now = self._clock()
            waits: list[float] = []
            for _job_id, source in self._store.queued():
                if source in self._busy:
                    continue
                waits.append(self._next_at.get(source, 0.0) - now)
            if not waits:
                return 1.0
            return min(1.0, max(0.05, min(waits)))

    def run_once(self) -> bool:
        if self._stuck:
            self._sweep_stuck()
        claimed = self._claim()
        if claimed is None:
            return False
        self._process(*claimed)
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.run_once():
                    with self._cond:
                        self._cond.wait(self._wait_s())
            except Exception as e:
                logger.error("worker loop: %s", type(e).__name__)
                with self._cond:
                    self._cond.wait(1.0)

    def _process(self, job_id: str, source_id: str) -> None:
        try:
            self._run(job_id, source_id)
        finally:
            with self._lock:
                self._busy.discard(source_id)
                self._next_at[source_id] = self._clock() + self._interval

    def _end(
        self, job_id: str, state: str, code: str = "", message: str = "", level: int = logging.INFO
    ) -> None:
        extra = f" code={code} message={message}" if code else ""
        logger.log(level, "job=%s end state=%s%s", job_id, state, extra)

    def finish_saved(
        self,
        job_id: str,
        source_id: str,
        notices: list[Problem],
        dest_path: str | None,
        library_ref_id: str | None,
    ) -> None:
        """End a saved job Done; the worker and ScanWait both end jobs through here."""
        job = self._store.get(job_id)
        token = logs.set_job(job_id, source_id, job.post_id if job else "")
        try:
            self._store.finish(
                job_id,
                "done",
                notices=notices,
                library_ref_id=library_ref_id,
                dest_path=dest_path,
            )
            self._end(job_id, "done", message=f"image={library_ref_id}")
        finally:
            logs.reset_job(token)

    def _run(self, job_id: str, source_id: str) -> None:
        job = self._store.get(job_id)
        token = logs.set_job(job_id, source_id, job.post_id if job else "")
        try:
            target = job.target if job is not None else "?"
            logger.info("job=%s start source=%s target=%s", job_id, source_id, target)
            self._run_job(job_id, source_id)
        finally:
            logs.reset_job(token)

    def _progress_cb(self, job_id: str) -> Callable[[int, int], None]:
        """Store pages done/total and a linear eta after each page."""
        t0 = self._clock()

        def report(done: int, total: int) -> None:
            elapsed = max(0.0, self._clock() - t0)
            eta = elapsed / done * (total - done) if done > 0 else None
            try:
                self._store.set_progress(job_id, done, total, eta)
            except Exception as e:
                logger.warning("job=%s progress write failed: %s", job_id, type(e).__name__)

        return report

    _FINISH_TRIES = 5

    def _finish_failed(self, job_id: str, error: str, error_code: str) -> None:
        """Write the failed row; retry with a growing pause so a transient DB error cannot
        leave the job running (a running row blocks a new job for the same post)."""
        for attempt in range(1, self._FINISH_TRIES + 1):
            try:
                self._store.finish(job_id, "failed", error=error, error_code=error_code)
                return
            except Exception as e:
                logger.error(
                    "job=%s finish failed (try %d/%d): %s",
                    job_id,
                    attempt,
                    self._FINISH_TRIES,
                    type(e).__name__,
                )
                if attempt < self._FINISH_TRIES:
                    time.sleep(0.2 * attempt)
        logger.error(
            "job=%s still running: finish failed %d times; the sweep retries it",
            job_id,
            self._FINISH_TRIES,
        )
        with self._lock:
            self._stuck[job_id] = (error, error_code)

    def _sweep_stuck(self) -> None:
        """Retry the failed write for jobs whose finish write kept failing, so a running
        row cannot block its post until the next restart."""
        with self._lock:
            pending = list(self._stuck.items())
        for job_id, (error, error_code) in pending:
            try:
                self._store.fail_running(job_id, error, error_code)
            except Exception as e:
                logger.warning("job=%s sweep write failed: %s", job_id, type(e).__name__)
                continue
            with self._lock:
                self._stuck.pop(job_id, None)
            logger.info("job=%s sweep moved the stuck job to failed", job_id)

    def _run_job(self, job_id: str, source_id: str) -> None:
        try:
            src = self._sources.get(source_id)
            if src is None:
                self._store.finish(
                    job_id, "failed", error="source is not configured", error_code="no_source"
                )
                self._end(job_id, "failed", "no_source", "source is not configured", logging.ERROR)
                return

            target_id, post_json = self._store.load_post(job_id)
            target = self._targets.get(target_id)
            if target is None:
                self._store.finish(
                    job_id,
                    "failed",
                    error=f"no save target for {target_id} yet",
                    error_code="no_target",
                )
                self._end(
                    job_id, "failed", "no_target", f"no save target for {target_id}", logging.ERROR
                )
                return

            if post_json is None:
                job = self._store.get(job_id)
                if job is None:
                    self._store.finish(
                        job_id, "failed", error="job not found", error_code="unexpected_error"
                    )
                    self._end(job_id, "failed", "unexpected_error", "job not found", logging.ERROR)
                    return
                post = src.get_post(job.post_id)
                self._store.set_post(job_id, post)
            else:
                post = Post.model_validate_json(post_json)

            tags = sorted({tag for group in post.tags.values() for tag in group})
            placement = self._store.load_placement(job_id)
            if getattr(target, "is_book_target", False):
                result = cast("StumpTarget", target).save(
                    post, tags, placement=placement, on_progress=self._progress_cb(job_id)
                )
            else:
                result = target.save(post, tags)

            if result.status == "saved":
                if result.pending_scan is not None and self.scan_wait is not None:
                    pending = result.pending_scan
                    self._store.mark_scan_wait(
                        job_id, pending.library_id, pending.name, result.dest_path, result.notices
                    )
                    self.scan_wait.add(job_id, source_id, pending)
                    logger.info("job=%s saved, waiting for Stump scan", job_id)
                else:
                    self.finish_saved(
                        job_id, source_id, result.notices, result.dest_path, result.image_id
                    )
            elif result.status == "duplicate":
                error = result.notices[0].message if result.notices else "already saved"
                self._store.finish(
                    job_id,
                    "skipped",
                    error=error,
                    error_code="duplicate",
                    notices=result.notices,
                    library_ref_id=result.image_id,
                )
                self._end(job_id, "skipped", "duplicate", error)
            else:
                self._store.finish(
                    job_id,
                    "failed",
                    error="unexpected save result",
                    error_code="unexpected_error",
                )
                self._end(
                    job_id, "failed", "unexpected_error", "unexpected save result", logging.ERROR
                )

        except (SaveError, SourceError, StashError) as e:
            self._finish_failed(job_id, e.message, e.code)
            self._end(job_id, "failed", e.code, e.message, logging.ERROR)
        except Exception as e:
            logger.error("job %s failed: %s", job_id, type(e).__name__, exc_info=True)
            self._finish_failed(
                job_id, f"unexpected error ({type(e).__name__})", "unexpected_error"
            )
            self._end(job_id, "failed", "unexpected_error", type(e).__name__, logging.ERROR)
