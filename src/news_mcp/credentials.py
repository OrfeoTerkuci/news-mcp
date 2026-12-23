"""The Guardian API key in the operating system's credential store.

``keyring`` picks the store: Windows Credential Manager, macOS Keychain or the
Linux Secret Service. Every failure becomes a ``CredentialStoreError``.
"""

import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from pydantic import SecretStr

from news_mcp.config import KEYRING_SERVICE, KEYRING_USERNAME, Settings
from news_mcp.errors import CredentialStoreError

if TYPE_CHECKING:
    from keyring.backend import KeyringBackend

logger = logging.getLogger(__name__)


def with_stored_key(settings: Settings) -> Settings:
    """Use the stored key if there is one, and otherwise keep the one from the environment.

    The stored key wins so that a new key from ``news-mcp setup`` takes effect even if an old
    one is still in a client's config. A missing or failing store counts as no stored key, so
    it can't stop the server.
    """
    try:
        key = read_key()
    except CredentialStoreError as exc:
        logger.info("cannot read a stored Guardian API key", extra={"detail": str(exc)})
        return settings
    if key is None:
        return settings
    return settings.model_copy(update={"guardian_api_key": key})


def read_key() -> SecretStr | None:
    with _open_store() as store:
        key = store.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    return None if key is None or not key.strip() else SecretStr(key)


def save_key(key: SecretStr) -> None:
    with _open_store() as store:
        store.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key.get_secret_value())


def delete_key() -> bool:
    """Remove the stored key. Returns ``False`` if there was none."""
    with _open_store() as store:
        if store.get_password(KEYRING_SERVICE, KEYRING_USERNAME) is None:
            return False
        store.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
        return True


def ensure_store() -> None:
    """Raise ``CredentialStoreError`` if there is no store to save a key in."""
    with _open_store():
        pass


@contextmanager
def _open_store() -> Generator["KeyringBackend"]:
    try:
        # Imported here so that a broken keyring installation is handled like a missing store.
        import keyring

        store = keyring.get_keyring()
        # keyring's own scale: its placeholder backends are below 1, and so are plain text files.
        usable = store.priority >= 1
        if usable:
            yield store
    except Exception as exc:  # noqa: BLE001 - see below
        # Backends raise their own exception types (D-Bus, Win32, ...). Name the type only and
        # drop the cause, because a backend's message could contain the key.
        raise CredentialStoreError(
            f"The system's credential store failed ({type(exc).__name__})."
        ) from None
    if not usable:
        raise CredentialStoreError("This system has no usable credential store.")
