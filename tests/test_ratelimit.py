import asyncio
from datetime import date

import pytest

from news_mcp.errors import QuotaExhaustedError
from news_mcp.upstream.ratelimit import RateLimiter
from tests.conftest import FakeClock

pytestmark = pytest.mark.anyio


class FakeDay:
    def __init__(self) -> None:
        self.today = date(2026, 12, 15)

    def __call__(self) -> date:
        return self.today


def make_limiter(
    clock: FakeClock, *, rate: float = 1.0, daily: int | None = None, day: FakeDay | None = None
) -> RateLimiter:
    return RateLimiter(
        rate, daily, clock=clock, sleep=clock.sleep, today=day or FakeDay(), name="Example"
    )


async def test_first_call_does_not_wait(clock: FakeClock) -> None:
    await make_limiter(clock).acquire()
    assert clock.sleeps == []


async def test_calls_are_spaced_by_the_interval(clock: FakeClock) -> None:
    limiter = make_limiter(clock, rate=2.0)
    for _ in range(3):
        await limiter.acquire()
    assert clock.sleeps == [0.5, 0.5]


async def test_no_wait_once_the_interval_has_passed(clock: FakeClock) -> None:
    limiter = make_limiter(clock)
    await limiter.acquire()
    clock.now += 5
    await limiter.acquire()
    assert clock.sleeps == []


async def test_partial_wait(clock: FakeClock) -> None:
    limiter = make_limiter(clock)
    await limiter.acquire()
    clock.now += 0.25
    await limiter.acquire()
    assert clock.sleeps == [0.75]


async def test_concurrent_callers_are_serialised(clock: FakeClock) -> None:
    limiter = make_limiter(clock)
    await asyncio.gather(*(limiter.acquire() for _ in range(4)))
    assert clock.sleeps == [1.0, 1.0, 1.0]


async def test_daily_budget_fails_fast(clock: FakeClock) -> None:
    limiter = make_limiter(clock, rate=100.0, daily=2)
    await limiter.acquire()
    await limiter.acquire()
    with pytest.raises(QuotaExhaustedError, match=r"Example \(2 calls\)"):
        await limiter.acquire()
    assert limiter.used_today == 2


async def test_daily_budget_resets_on_a_new_utc_day(clock: FakeClock) -> None:
    day = FakeDay()
    limiter = make_limiter(clock, rate=100.0, daily=1, day=day)
    await limiter.acquire()
    day.today = date(2026, 12, 16)
    await limiter.acquire()
    assert limiter.used_today == 1


def test_rejects_non_positive_rate() -> None:
    with pytest.raises(ValueError, match="positive"):
        RateLimiter(0)
