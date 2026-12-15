from collections.abc import Iterator
from pathlib import Path

import pytest
import respx

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def respx_mock() -> Iterator[respx.MockRouter]:
    """Mock all httpx traffic. Any request without a matching route fails the test."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


class FakeClock:
    """A monotonic clock that only moves when told to, plus a matching sleep."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def read_fixture(*parts: str) -> bytes:
    return FIXTURES.joinpath(*parts).read_bytes()
