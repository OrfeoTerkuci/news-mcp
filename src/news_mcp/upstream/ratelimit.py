"""Client-side rate limiting, so we stay inside an API key's limits."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime

from news_mcp.errors import QuotaExhaustedError


def _utc_today() -> date:
    return datetime.now(UTC).date()


class RateLimiter:
    """Spaces calls at least ``1 / rate_per_sec`` apart and counts them per UTC day.

    Callers queue on a lock and are released one interval apart, so bursts are
    smoothed rather than rejected. The daily budget is different: when it runs
    out, waiting would mean hours, so ``acquire`` fails at once instead.

    The count lives in memory, so it restarts with the process. It is a guard
    against runaway loops, not an exact mirror of the provider's own counter.
    """

    def __init__(
        self,
        rate_per_sec: float,
        daily_limit: int | None = None,
        *,
        name: str = "upstream",
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        today: Callable[[], date] = _utc_today,
    ) -> None:
        if rate_per_sec <= 0:
            raise ValueError("rate_per_sec must be positive")
        self._interval = 1.0 / rate_per_sec
        self._daily_limit = daily_limit
        self._name = name
        self._clock = clock
        self._sleep = sleep
        self._today = today
        self._lock = asyncio.Lock()
        self._next_at = float("-inf")
        self._day = today()
        self._used_today = 0

    @property
    def used_today(self) -> int:
        return self._used_today

    async def acquire(self) -> None:
        """Wait for the next free slot, or raise if today's budget is spent."""
        async with self._lock:
            self._take_daily_slot()
            now = self._clock()
            if now < self._next_at:
                await self._sleep(self._next_at - now)
                now = max(self._clock(), self._next_at)
            self._next_at = now + self._interval

    def _take_daily_slot(self) -> None:
        today = self._today()
        if today != self._day:
            self._day = today
            self._used_today = 0
        if self._daily_limit is not None and self._used_today >= self._daily_limit:
            raise QuotaExhaustedError(
                f"The daily request budget for {self._name} ({self._daily_limit} calls) "
                "is used up. It resets at midnight UTC."
            )
        self._used_today += 1
