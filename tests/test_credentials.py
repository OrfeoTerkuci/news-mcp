import sys

import keyring
import pytest
from keyring.backends import fail, null
from pydantic import SecretStr

from news_mcp.config import Settings
from news_mcp.credentials import delete_key, ensure_store, read_key, save_key, with_stored_key
from news_mcp.errors import CredentialStoreError
from tests.conftest import FakeKeyring

KEY = SecretStr("stored-key")


def test_save_read_and_delete(fake_keyring: FakeKeyring) -> None:
    assert read_key() is None
    save_key(KEY)
    assert read_key() == KEY
    assert delete_key() is True
    assert delete_key() is False
    assert fake_keyring.passwords == {}


class TestLookupOrder:
    @pytest.mark.parametrize("env", [{}, {"GUARDIAN_API_KEY": "env-key"}])
    def test_stored_key_wins(self, env: dict[str, str]) -> None:
        save_key(KEY)
        assert with_stored_key(Settings.from_env(env)).guardian_api_key == KEY

    def test_environment_is_the_fallback(self) -> None:
        settings = Settings.from_env({"GUARDIAN_API_KEY": "env-key"})
        assert with_stored_key(settings).guardian_api_key == SecretStr("env-key")

    def test_no_key_anywhere(self) -> None:
        assert with_stored_key(Settings.from_env({})).guardian_api_key is None

    def test_blank_stored_key_counts_as_missing(self) -> None:
        save_key(SecretStr(" "))
        assert with_stored_key(Settings.from_env({})).guardian_api_key is None


class TestUnusableStore:
    @pytest.mark.parametrize("env", [{}, {"GUARDIAN_API_KEY": "env-key"}])
    def test_failing_store_leaves_the_environment(
        self, fake_keyring: FakeKeyring, env: dict[str, str]
    ) -> None:
        fake_keyring.error = OSError("locked")
        settings = Settings.from_env(env)
        assert with_stored_key(settings) == settings

    def test_keyring_that_cannot_be_imported(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "keyring", None)
        assert with_stored_key(Settings.from_env({})).guardian_api_key is None

    @pytest.mark.parametrize("backend", [fail.Keyring, null.Keyring])
    def test_placeholder_backends_are_not_a_store(
        self, monkeypatch: pytest.MonkeyPatch, backend: type[fail.Keyring | null.Keyring]
    ) -> None:
        monkeypatch.setattr(keyring, "get_keyring", backend)
        with pytest.raises(CredentialStoreError, match="no usable credential store"):
            ensure_store()

    def test_errors_leave_out_the_backend_message(self, fake_keyring: FakeKeyring) -> None:
        fake_keyring.error = OSError(f"cannot write {KEY.get_secret_value()}")
        with pytest.raises(CredentialStoreError, match="OSError") as info:
            save_key(KEY)
        assert KEY.get_secret_value() not in str(info.value)
        assert info.value.__suppress_context__
