import time
from collections import defaultdict, deque
from collections.abc import Callable

from app.core.exceptions import RateLimitError


class FailureRateLimiter:
    """Sliding-window limiter on failed attempts, kept in process memory.

    Fine for a single development process. Phase 6 moves this to Redis so the limit
    holds across workers.
    """

    def __init__(
        self, max_failures: int, window_seconds: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._clock = clock
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str) -> deque[float]:
        events = self._failures[key]
        cutoff = self._clock() - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        return events

    def check(self, key: str) -> None:
        if len(self._prune(key)) >= self.max_failures:
            raise RateLimitError(
                "Too many failed attempts. Try again later.",
                headers={"Retry-After": str(self.window_seconds)},
            )

    def record_failure(self, key: str) -> None:
        self._prune(key).append(self._clock())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)

    def clear(self) -> None:
        self._failures.clear()
