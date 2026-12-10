import logging
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable

import redis

from app.core.exceptions import RateLimitError

logger = logging.getLogger(__name__)


class FailureRateLimiter:
    """Sliding-window limiter on failed attempts, kept in process memory.

    Fine for a single process. `RedisFailureRateLimiter` shares the count across workers.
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


class RedisFailureRateLimiter:
    """Same behaviour as `FailureRateLimiter`, with counts kept in Redis (one sorted set per key).

    If Redis cannot be reached the limiter falls back to a per-process one, so a Redis outage
    never locks everyone out of logging in, and never switches the protection off either.
    """

    def __init__(
        self,
        client: redis.Redis,
        max_failures: int,
        window_seconds: int,
        *,
        prefix: str = "finrisk:login-failures:",
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._client = client
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._prefix = prefix
        self._clock = clock
        self._fallback = FailureRateLimiter(max_failures, window_seconds)

    def _key(self, key: str) -> str:
        return f"{self._prefix}{key}"

    def check(self, key: str) -> None:
        try:
            name = self._key(key)
            self._client.zremrangebyscore(name, "-inf", self._clock() - self.window_seconds)
            count = int(self._client.zcard(name))
        except redis.RedisError:
            logger.warning("Redis unavailable; using the per-process login limiter")
            self._fallback.check(key)
            return
        if count >= self.max_failures:
            raise RateLimitError(
                "Too many failed attempts. Try again later.",
                headers={"Retry-After": str(self.window_seconds)},
            )

    def record_failure(self, key: str) -> None:
        try:
            name = self._key(key)
            now = self._clock()
            pipe = self._client.pipeline()
            pipe.zadd(name, {f"{now}:{uuid.uuid4().hex}": now})
            pipe.expire(name, self.window_seconds + 1)
            pipe.execute()
        except redis.RedisError:
            self._fallback.record_failure(key)

    def reset(self, key: str) -> None:
        self._fallback.reset(key)
        try:
            self._client.delete(self._key(key))
        except redis.RedisError:
            logger.warning("Redis unavailable while resetting a login limiter key")

    def clear(self) -> None:
        self._fallback.clear()
        try:
            for name in self._client.scan_iter(f"{self._prefix}*"):
                self._client.delete(name)
        except redis.RedisError:
            logger.warning("Redis unavailable while clearing login limiter keys")
