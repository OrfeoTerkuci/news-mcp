import getpass
import json
import sys
from collections.abc import Callable

import httpx
import pytest
import respx
from pydantic import SecretStr

from news_mcp import cli, server
from news_mcp.config import DEFAULT_FEEDS, GUARDIAN_BASE_URL, GUARDIAN_KEY_URL
from news_mcp.credentials import read_key, save_key
from tests.conftest import FakeKeyring, read_fixture

pytestmark = pytest.mark.usefixtures("restore_logging")

SEARCH_URL = f"{GUARDIAN_BASE_URL}/search"
KEY = "typed-key"


@pytest.fixture(autouse=True)
def _no_environment_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GUARDIAN_API_KEY", "GUARDIAN_RATE_PER_SEC", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def type_key(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Pretend to be a terminal in which someone types this at the key prompt."""

    def set_answer(answer: str) -> None:
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        monkeypatch.setattr(getpass, "getpass", lambda _prompt: answer)

    return set_answer


@pytest.fixture
def no_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_prompt: str) -> str:
        raise AssertionError("asked for a key")

    monkeypatch.setattr(getpass, "getpass", fail)


def mock_guardian(router: respx.MockRouter) -> respx.Route:
    return router.get(SEARCH_URL).respond(
        200, json=json.loads(read_fixture("guardian", "search.json"))
    )


def mock_feeds(router: respx.MockRouter) -> None:
    for feed in DEFAULT_FEEDS:
        router.get(feed.url).respond(200, content=read_fixture("rss", f"{feed.id}.xml"))


def test_no_arguments_starts_the_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(server, "main", lambda: calls.append("started"))
    monkeypatch.setattr(sys, "argv", ["news-mcp"])
    assert cli.main() == 0
    assert calls == ["started"]
    assert capsys.readouterr().out == ""


def test_invalid_settings_are_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GUARDIAN_RATE_PER_SEC", "fast")
    assert cli.main(["check"]) == 1
    assert "GUARDIAN_RATE_PER_SEC" in capsys.readouterr().err


class TestSetup:
    def test_saves_a_working_key(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        route = mock_guardian(respx_mock)
        type_key(f" {KEY}\n")
        assert cli.main(["setup"]) == 0
        assert route.call_count == 1
        assert route.calls.last.request.url.params["api-key"] == KEY
        assert read_key() == SecretStr(KEY)
        output = capsys.readouterr()
        assert GUARDIAN_KEY_URL in output.out
        assert KEY not in output.out + output.err

    def test_tests_the_typed_key_and_not_the_one_in_the_environment(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        route = mock_guardian(respx_mock)
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        type_key(KEY)
        assert cli.main(["setup"]) == 0
        assert route.calls.last.request.url.params["api-key"] == KEY
        assert "GUARDIAN_API_KEY is also set here. It is ignored" in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("response", "message"),
        [
            (httpx.Response(401, json={"message": "Unauthorized"}), "rejected this key"),
            (httpx.Response(404), "Could not test the key"),
        ],
    )
    def test_keeps_the_old_key_if_the_new_one_fails(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        capsys: pytest.CaptureFixture[str],
        response: httpx.Response,
        message: str,
    ) -> None:
        save_key(SecretStr("old-key"))
        respx_mock.get(SEARCH_URL).mock(return_value=response)
        type_key(KEY)
        assert cli.main(["setup"]) == 1
        assert read_key() == SecretStr("old-key")
        output = capsys.readouterr()
        assert message in output.err
        assert "Nothing was saved" in output.err
        assert KEY not in output.out + output.err

    def test_rejected_key_is_not_saved(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        fake_keyring: FakeKeyring,
    ) -> None:
        respx_mock.get(SEARCH_URL).respond(401)
        type_key(KEY)
        assert cli.main(["setup"]) == 1
        assert fake_keyring.passwords == {}

    def test_empty_input(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        type_key(" ")
        assert cli.main(["setup"]) == 1
        assert "No key entered" in capsys.readouterr().err

    @pytest.mark.usefixtures("no_prompt")
    @pytest.mark.parametrize("stdin_is_terminal", [False, True])
    def test_needs_a_terminal(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        stdin_is_terminal: bool,
    ) -> None:
        # Windows reports the null device as a terminal, so stdin alone isn't enough.
        monkeypatch.setattr(sys.stdin, "isatty", lambda: stdin_is_terminal, raising=False)
        assert cli.main(["setup"]) == 1
        assert "interactive terminal" in capsys.readouterr().err

    @pytest.mark.usefixtures("no_prompt")
    def test_broken_store_points_to_the_variable(
        self,
        fake_keyring: FakeKeyring,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(FakeKeyring, "priority", 0)
        assert cli.main(["setup"]) == 1
        error = capsys.readouterr().err
        assert "no usable credential store" in error
        assert "GUARDIAN_API_KEY" in error

    def test_store_that_fails_on_save(
        self,
        respx_mock: respx.MockRouter,
        type_key: Callable[[str], None],
        fake_keyring: FakeKeyring,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        mock_guardian(respx_mock)
        fake_keyring.error = OSError(f"cannot store {KEY}")
        type_key(KEY)
        assert cli.main(["setup"]) == 1
        error = capsys.readouterr().err
        assert "was not saved" in error
        assert KEY not in error


class TestShow:
    def test_from_the_environment(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        assert cli.main(["setup", "--show"]) == 0
        output = capsys.readouterr().out
        assert "environment variable" in output
        assert "env-key" not in output

    def test_stored_key_wins_over_the_environment(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        save_key(SecretStr("stored-key"))
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        assert cli.main(["setup", "--show"]) == 0
        output = capsys.readouterr().out
        assert "from the system's credential store" in output
        assert "It is ignored" in output
        assert "env-key" not in output

    def test_from_the_store(self, capsys: pytest.CaptureFixture[str]) -> None:
        save_key(SecretStr("stored-key"))
        assert cli.main(["setup", "--show"]) == 0
        output = capsys.readouterr().out
        assert "credential store" in output
        assert "stored-key" not in output

    def test_not_set(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["setup", "--show"]) == 0
        assert "not set" in capsys.readouterr().out

    def test_broken_store(
        self, fake_keyring: FakeKeyring, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake_keyring.error = OSError("locked")
        assert cli.main(["setup", "--show"]) == 0
        assert "credential store failed (OSError)" in capsys.readouterr().out


class TestReset:
    def test_removes_only_the_stored_key(
        self, fake_keyring: FakeKeyring, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake_keyring.passwords["other-app", "someone"] = "other"
        save_key(SecretStr("stored-key"))
        assert cli.main(["setup", "--reset"]) == 0
        assert fake_keyring.passwords == {("other-app", "someone"): "other"}
        assert "Removed" in capsys.readouterr().out

    def test_says_when_the_environment_variable_applies(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        save_key(SecretStr("stored-key"))
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        assert cli.main(["setup", "--reset"]) == 0
        assert "GUARDIAN_API_KEY is set here" in capsys.readouterr().out

    def test_nothing_stored(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["setup", "--reset"]) == 0
        assert "no stored" in capsys.readouterr().out

    def test_broken_store(
        self, fake_keyring: FakeKeyring, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake_keyring.error = OSError("locked")
        assert cli.main(["setup", "--reset"]) == 1
        assert "credential store failed" in capsys.readouterr().err


class TestCheck:
    def test_all_sources_work_with_the_stored_key(
        self,
        respx_mock: respx.MockRouter,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        save_key(SecretStr("stored-key"))
        route = mock_guardian(respx_mock)
        mock_feeds(respx_mock)
        assert cli.main(["check"]) == 0
        assert route.calls.last.request.url.params["api-key"] == "stored-key"
        assert len(respx_mock.calls) == 5
        lines = capsys.readouterr().out.splitlines()
        assert len(lines) == 5
        assert all(line.startswith("[ ok ]") for line in lines)

    def test_missing_key_is_not_a_failure(
        self, respx_mock: respx.MockRouter, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mock_feeds(respx_mock)
        assert cli.main(["check"]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert len(lines) == 5
        assert lines[0].startswith("[skip] The Guardian: not configured.")

    def test_broken_store_is_mentioned(
        self,
        respx_mock: respx.MockRouter,
        fake_keyring: FakeKeyring,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        fake_keyring.error = OSError("locked")
        mock_feeds(respx_mock)
        assert cli.main(["check"]) == 0
        assert "credential store failed (OSError)" in capsys.readouterr().err

    def test_rejected_key_fails(
        self,
        respx_mock: respx.MockRouter,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("GUARDIAN_API_KEY", "env-key")
        respx_mock.get(SEARCH_URL).respond(401)
        mock_feeds(respx_mock)
        assert cli.main(["check"]) == 1
        output = capsys.readouterr()
        assert output.out.startswith("[fail] The Guardian")
        assert "env-key" not in output.out + output.err

    def test_one_failing_feed_does_not_hide_the_others(
        self, respx_mock: respx.MockRouter, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mock_feeds(respx_mock)
        respx_mock.get(DEFAULT_FEEDS[0].url).respond(403)
        assert cli.main(["check"]) == 1
        output = capsys.readouterr().out
        assert "[fail] VRT NWS" in output
        assert output.count("[ ok ]") == 3
