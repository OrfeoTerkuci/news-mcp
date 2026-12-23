"""Entry point: starts the MCP server, or hands over to a command."""

import argparse
from collections.abc import Sequence

from news_mcp import __version__, server


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command is None:
        server.main()
        return 0

    # Imported here so that a normal server start doesn't load it.
    from news_mcp import commands

    return commands.run(args)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="news-mcp",
        description="MCP server for The Guardian and four Belgian news sites. "
        "Without a command, it starts the server over stdio.",
    )
    parser.add_argument("--version", action="version", version=f"news-mcp {__version__}")
    commands = parser.add_subparsers(dest="command", title="commands")
    setup_parser = commands.add_parser(
        "setup", help="store a Guardian API key in the system's credential store"
    )
    action = setup_parser.add_mutually_exclusive_group()
    action.add_argument(
        "--show", action="store_true", help="say whether a key is set and where it comes from"
    )
    action.add_argument("--reset", action="store_true", help="remove the stored key")
    commands.add_parser("check", help="test every source with one live request")
    return parser
