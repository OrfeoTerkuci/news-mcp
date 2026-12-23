"""The ``setup`` and ``check`` commands.

They print to the terminal, so nothing the server runs may import this module: under the
server, stdout carries the MCP protocol.
"""

import argparse
import asyncio
import getpass
import sys

from pydantic import SecretStr

from news_mcp import server
from news_mcp.config import GUARDIAN_KEY_HELP, GUARDIAN_KEY_URL, Settings
from news_mcp.credentials import delete_key, ensure_store, read_key, save_key
from news_mcp.errors import ConfigError, CredentialStoreError, NewsError
from news_mcp.log import configure_logging
from news_mcp.sources.base import NewsSource

VARIABLE_IGNORED = "GUARDIAN_API_KEY is also set here. It is ignored, so you can remove it."
USE_THE_VARIABLE = "Set the GUARDIAN_API_KEY environment variable of the MCP server instead."


def run(args: argparse.Namespace) -> int:
    """Run the parsed command and return its exit code."""
    # The commands report failures themselves, so the request logs would only repeat them.
    configure_logging("ERROR")
    try:
        if args.command == "check":
            return asyncio.run(check(Settings.from_env()))
        if args.reset:
            return reset(Settings.from_env())
        if args.show:
            return show(Settings.from_env())
        return setup(Settings.from_env())
    except NewsError as exc:
        return _fail(str(exc))
    except (KeyboardInterrupt, EOFError):
        return _fail("\nCancelled.")


def setup(settings: Settings) -> int:
    """Ask for a Guardian key, test it, and store it only if it works."""
    try:
        ensure_store()
    except CredentialStoreError as exc:
        return _fail(f"{exc} {USE_THE_VARIABLE}")
    # Without a terminal, getpass would wait forever on Windows and echo the key elsewhere.
    # stdin alone doesn't tell: Windows also reports the null device as a terminal.
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return _fail("Run `news-mcp setup` in an interactive terminal, so it can hide the key.")

    print(f"Get a free Guardian developer key at {GUARDIAN_KEY_URL} (choose Developer).")
    print("Paste it below. It stays hidden, and is only saved if a test call works.")
    key = SecretStr(getpass.getpass("Guardian API key: ").strip())
    if not key.get_secret_value():
        return _fail("No key entered. Nothing was saved.")

    try:
        asyncio.run(_test_guardian_key(settings, key))
    except ConfigError:
        return _fail("The Guardian rejected this key. Nothing was saved.")
    except NewsError as exc:
        return _fail(f"Could not test the key: {exc} Nothing was saved.")

    try:
        save_key(key)
    except CredentialStoreError as exc:
        return _fail(f"The key works, but was not saved. {exc} {USE_THE_VARIABLE}")
    print("The key works and is saved in the system's credential store.")
    if settings.guardian_api_key is not None:
        print(VARIABLE_IGNORED)
    print("Restart your MCP client to use it.")
    return 0


def show(settings: Settings) -> int:
    """Say whether a key is set and where it comes from, without any part of the key."""
    stored = None
    try:
        stored = read_key()
    except CredentialStoreError as exc:
        print(exc)
    if stored is not None:
        print("Guardian API key: set, from the system's credential store.")
        if settings.guardian_api_key is not None:
            print(VARIABLE_IGNORED)
    elif settings.guardian_api_key is not None:
        print("Guardian API key: set, from the GUARDIAN_API_KEY environment variable.")
    else:
        print(f"Guardian API key: not set. To enable the Guardian, {GUARDIAN_KEY_HELP}.")
    return 0


def reset(settings: Settings) -> int:
    if delete_key():
        print("Removed the Guardian API key from the system's credential store.")
    else:
        print("There is no stored Guardian API key.")
    if settings.guardian_api_key is not None:
        print("GUARDIAN_API_KEY is set here, so that key applies now.")
    else:
        print("If your MCP client's config sets GUARDIAN_API_KEY, that key applies now.")
    return 0


async def check(settings: Settings) -> int:
    """Request the newest item from every source. Returns 1 if a configured source fails."""
    try:
        stored = read_key()
    except CredentialStoreError as exc:
        print(exc, file=sys.stderr)
    else:
        if stored is not None:
            settings = settings.model_copy(update={"guardian_api_key": stored})

    sources = list(server.build_sources(settings).values())
    try:
        # A source without a key is listed as unavailable: that is a choice, not a failure.
        results = await asyncio.gather(*(_check_source(s) for s in sources if s.info.available))
    finally:
        await asyncio.gather(*(s.aclose() for s in sources))

    for source in sources:
        if not source.info.available:
            print(f"[skip] {source.info.name}: not configured. To enable it, {GUARDIAN_KEY_HELP}.")
    for _, line in results:
        print(line)
    return 0 if all(ok for ok, _ in results) else 1


async def _check_source(source: NewsSource) -> tuple[bool, str]:
    try:
        newest = await source.latest(None, 1)
    except NewsError as exc:
        return False, f"[fail] {source.info.name}: {exc}"
    # No headline here: a redirected Windows console can't encode every character in one.
    detail = (
        f"newest item from {newest[0].published_at:%Y-%m-%d %H:%M %Z}" if newest else "no items"
    )
    return True, f"[ ok ] {source.info.name}: {detail}"


async def _test_guardian_key(settings: Settings, key: SecretStr) -> None:
    only_guardian = settings.model_copy(update={"guardian_api_key": key, "feeds": ()})
    guardian = server.build_sources(only_guardian)["guardian"]
    try:
        await guardian.latest(None, 1)
    finally:
        await guardian.aclose()


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1
