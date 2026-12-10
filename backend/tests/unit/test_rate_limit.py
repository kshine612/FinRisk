import fakeredis
import pytest

from app.core.exceptions import RateLimitError
from app.core.rate_limit import FailureRateLimiter, RedisFailureRateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def test_blocks_after_max_failures(clock: FakeClock) -> None:
    limiter = FailureRateLimiter(3, 60, clock)
    for _ in range(3):
        limiter.check("a")
        limiter.record_failure("a")
    with pytest.raises(RateLimitError) as caught:
        limiter.check("a")
    assert caught.value.status_code == 429
    assert caught.value.headers == {"Retry-After": "60"}


def test_failures_expire_after_the_window(clock: FakeClock) -> None:
    limiter = FailureRateLimiter(2, 60, clock)
    limiter.record_failure("a")
    limiter.record_failure("a")
    clock.now += 61
    limiter.check("a")


def test_keys_are_independent(clock: FakeClock) -> None:
    limiter = FailureRateLimiter(1, 60, clock)
    limiter.record_failure("a")
    limiter.check("b")
    with pytest.raises(RateLimitError):
        limiter.check("a")


def test_reset_clears_one_key(clock: FakeClock) -> None:
    limiter = FailureRateLimiter(1, 60, clock)
    limiter.record_failure("a")
    limiter.reset("a")
    limiter.check("a")


# ----- Redis-backed limiter ------------------------------------------------------------------


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _redis_limiter(server: fakeredis.FakeServer, clock: _Clock) -> RedisFailureRateLimiter:
    client = fakeredis.FakeRedis(server=server)
    return RedisFailureRateLimiter(client, 3, 60, clock=clock)


def test_redis_limiter_blocks_after_max_failures_and_expires() -> None:
    clock = _Clock()
    limiter = _redis_limiter(fakeredis.FakeServer(), clock)
    for _ in range(3):
        limiter.check("a")
        limiter.record_failure("a")
    with pytest.raises(RateLimitError):
        limiter.check("a")
    limiter.check("b")  # other keys are unaffected
    clock.now += 61
    limiter.check("a")


def test_redis_limiter_is_shared_between_instances_and_resets() -> None:
    server, clock = fakeredis.FakeServer(), _Clock()
    one, two = _redis_limiter(server, clock), _redis_limiter(server, clock)
    for _ in range(3):
        one.record_failure("a")
    with pytest.raises(RateLimitError):
        two.check("a")  # a different worker sees the same count
    two.reset("a")
    one.check("a")
    one.record_failure("x")
    one.clear()
    one.check("x")


def test_redis_limiter_falls_back_to_memory_when_redis_is_down() -> None:
    server = fakeredis.FakeServer()
    server.connected = False
    limiter = RedisFailureRateLimiter(fakeredis.FakeRedis(server=server), 2, 60)
    limiter.check("a")
    limiter.record_failure("a")
    limiter.record_failure("a")
    with pytest.raises(RateLimitError):
        limiter.check("a")
    limiter.reset("a")
    limiter.check("a")
