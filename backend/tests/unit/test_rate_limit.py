import pytest

from app.core.exceptions import RateLimitError
from app.core.rate_limit import FailureRateLimiter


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
