import logging
from collections.abc import Iterator
from pathlib import Path
from typing import override

import keyring
import pytest
import respx
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def respx_mock() -> Iterator[respx.MockRouter]:
    """Mock all httpx traffic. Any request without a matching route fails the test."""
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


class FakeKeyring(KeyringBackend):
    """An in-memory credential store. Set ``error`` to make every operation fail."""

    priority = 5

    def __init__(self) -> None:
        super().__init__()
        self.passwords: dict[tuple[str, str], str] = {}
        self.error: Exception | None = None

    def _check(self) -> None:
        if self.error is not None:
            raise self.error

    @override
    def get_password(self, service: str, username: str) -> str | None:
        self._check()
        return self.passwords.get((service, username))

    @override
    def set_password(self, service: str, username: str, password: str) -> None:
        self._check()
        self.passwords[service, username] = password

    @override
    def delete_password(self, service: str, username: str) -> None:
        self._check()
        if (service, username) not in self.passwords:
            raise PasswordDeleteError(service)
        del self.passwords[service, username]


@pytest.fixture(autouse=True)
def fake_keyring(monkeypatch: pytest.MonkeyPatch) -> FakeKeyring:
    """Replaces the real credential store in every test."""
    store = FakeKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: store)
    return store


@pytest.fixture
def restore_logging() -> Iterator[None]:
    """For tests that run a command, which reconfigures the root logger."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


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
