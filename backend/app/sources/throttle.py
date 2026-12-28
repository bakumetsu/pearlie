"""Per-site rate throttle with exponential back-off and ease-in."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable

from app import logs

logger = logging.getLogger("pearlie.throttle")

MAX_WAIT: float = 300.0
EASE_AFTER: int = 10
DEFAULT_PACE: dict[str, float] = {
    "danbooru": 1.0,
    "gelbooru": 1.0,
    # Probed 2026-11-20: 120 anonymous calls, 0.1 s to 2 s apart, median 235 ms, no 429/503.
    "rule34": 0.5,
    "nhentai": 2.0,
}


class Throttle:
    """Thread-safe per-site pacing with exponential back-off."""

    def __init__(
        self,
        min_interval: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        site: str = "",
    ) -> None:
        self._site = site
        self._user: float = min_interval
        self._current: float = min_interval
        self._clean: int = 0
        self._next_at: float = 0.0
        self._bucket_next: dict[str, float] = {}
        self._pause_until: float = 0.0
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()

    def reserve(self, floor: float = 0.0, bucket: str = "") -> float:
        """Take the next slot and return the seconds to wait (the caller sleeps).

        `floor` spaces the slot at least that far from the previous one. `bucket` names
        an own clock (empty: the shared one); the interval is max(current, floor).
        """
        with self._lock:
            now = self._clock()
            start = max(now, self._at(bucket))
            self._set_at(bucket, start + max(self._current, floor))
        return max(0.0, start - now)

    def reserve_within(self, max_wait: float, floor: float = 0.0, bucket: str = "") -> float | None:
        """Like reserve, but take no slot and return None when the wait exceeds `max_wait`."""
        with self._lock:
            now = self._clock()
            start = max(now, self._at(bucket))
            if start - now > max_wait:
                return None
            self._set_at(bucket, start + max(self._current, floor))
        return max(0.0, start - now)

    def _at(self, bucket: str) -> float:
        if not bucket:
            return self._next_at
        # a running back-off pause covers every bucket, also one not used yet
        return max(self._bucket_next.get(bucket, 0.0), self._pause_until)

    def _set_at(self, bucket: str, value: float) -> None:
        if bucket:
            self._bucket_next[bucket] = value
        else:
            self._next_at = value

    def hold_until(self, delay: float, bucket: str = "") -> None:
        """Push the next slot of a bucket at least `delay` seconds out (RateLimit-Remaining 0)."""
        with self._lock:
            self._set_at(bucket, max(self._at(bucket), self._clock() + max(0.0, delay)))

    def nap(self, delay: float) -> None:
        """Sleep `delay` seconds with the throttle's own sleep function."""
        logger.debug("THROTTLE site=%s wait=%.1fs", self._site, delay)
        self._sleep(delay)
        logs.timing_step(f"{self._site}.throttle_wait", delay * 1000)

    def wait(self) -> None:
        """Block until the next slot, then advance."""
        delay = self.reserve()
        if delay > 0:
            logger.debug("THROTTLE site=%s wait=%.1fs", self._site, delay)
            self._sleep(delay)
            logs.timing_step(f"{self._site}.throttle_wait", delay * 1000)

    def report(self, status: int, retry_after: float | None = None, floor: float = 0.0) -> None:
        """Record a response; raise pace on 429/503, ease on success.

        `floor` is the documented-limit pace: back-off doubles from at least that.
        """
        with self._lock:
            if status in (429, 503):
                self._clean = 0
                now = self._clock()
                if retry_after is not None:
                    new = min(MAX_WAIT, max(0.0, retry_after))
                elif now < self._pause_until:
                    # one back-off per pause: a concurrent 429 from the same burst adds nothing
                    return
                else:
                    new = min(MAX_WAIT, (max(self._current, floor) or 1.0) * 2)
                self._current = max(self._user, new)
                self._next_at = max(self._next_at, now + self._current)
                for name in self._bucket_next:
                    self._bucket_next[name] = max(self._bucket_next[name], now + self._current)
                self._pause_until = max(self._pause_until, now + self._current)
                logger.warning(
                    "THROTTLE site=%s backoff status=%d retry_after=%s wait=%.1fs",
                    self._site,
                    status,
                    "none" if retry_after is None else f"{retry_after:.1f}s",
                    self._current,
                )
            else:
                self._clean += 1
                if self._clean >= EASE_AFTER:
                    self._current = max(self._user, self._current / 2)
                    self._clean = 0

    @property
    def backing_off(self) -> bool:
        return self._current > self._user

    def set_interval(self, v: float) -> None:
        """Change the user-set base interval."""
        if not math.isfinite(v) or v < 0:
            raise ValueError("interval must be finite and >= 0")
        with self._lock:
            self._user = v
            if not self.backing_off:
                self._current = v
            else:
                self._current = max(self._current, v)

    @property
    def interval(self) -> float:
        return self._user
