"""Run one prompt through ``claude -p`` and read the tool calls from its JSON output."""

import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.grader import ToolCall

SYSTEM_PROMPT = "You are a helpful assistant."

# Checked with Claude Code 2.1.357. The model still sees the operating system, the date and the
# account's email address, which Claude Code always adds.
ISOLATION_FLAGS = (
    *("--tools", ""),  # no built-in tools
    "--strict-mcp-config",  # only the server from --mcp-config
    *("--setting-sources", ""),  # no user, project or local settings, so no plugins either
    *("--settings", '{"disableAllHooks": true}'),
    "--disable-slash-commands",  # no skills
    "--no-session-persistence",
    *("--permission-mode", "dontAsk"),  # deny whatever isn't allowed explicitly
    *("--system-prompt", SYSTEM_PROMPT),  # not the coding agent's prompt
)
ISOLATION_ENV = {
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    # Put the tools in the prompt instead of behind a search tool, as a chat client does.
    "ENABLE_TOOL_SEARCH": "false",
}


class RunError(Exception):
    """The run says nothing about the model: a timeout, a login problem, a usage limit..."""


@dataclass(frozen=True, slots=True)
class Transcript:
    calls: tuple[ToolCall, ...]
    answer: str
    cost_usd: float
    """What the run would cost through the API. A subscription isn't charged this."""


def clean_env(env: Mapping[str, str]) -> dict[str, str]:
    """Drop variables that change Claude Code's behaviour or replace the normal login."""
    kept = {
        name: value
        for name, value in env.items()
        if not name.upper().startswith(("CLAUDE", "ANTHROPIC", "MCP_"))
        or name.upper() == "CLAUDE_CONFIG_DIR"
    }
    return kept | ISOLATION_ENV


def ask(
    prompt: str,
    *,
    claude: str,
    model: str,
    effort: str,
    mcp_config: Path,
    server: str,
    timeout: int,
) -> str:
    """Return the raw JSON lines. Runs in the config's folder, which should hold nothing else."""
    command = [
        *(claude, "-p", "--output-format", "stream-json", "--verbose"),
        *("--model", model, "--effort", effort),
        *("--mcp-config", str(mcp_config), "--allowedTools", f"mcp__{server}"),
        *ISOLATION_FLAGS,
    ]
    try:
        # The exit code isn't checked: parse() finds the reason for a failure in the output.
        result = subprocess.run(  # noqa: S603
            command,
            input=prompt,
            capture_output=True,
            encoding="utf-8",
            timeout=timeout,
            cwd=mcp_config.parent,
            env=clean_env(os.environ),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RunError(f"timed out after {timeout} s") from exc
    if not result.stdout.strip():
        raise RunError(f"no output (exit code {result.returncode}): {result.stderr.strip()[:300]}")
    return result.stdout


def parse(output: str, *, server: str, model: str) -> Transcript:
    """Raises ``RunError`` for a run that didn't finish or didn't have the right setup."""
    events = [_event(line) for line in output.splitlines() if line.strip()]

    result = next((e for e in events if e.get("type") == "result"), None)
    if result is None:
        raise RunError("the output ends without a result")
    if result.get("is_error"):
        reason = result.get("result") or result.get("subtype")
        raise RunError(f"Claude Code reported an error: {reason}")

    init = next((e for e in events if e.get("subtype") == "init"), {})
    if init.get("model") != model:
        raise RunError(f"ran on {init.get('model')} instead of {model}")
    servers = {s["name"]: s["status"] for s in init.get("mcp_servers", [])}
    if servers != {server: "connected"}:
        raise RunError(f"expected only the {server} MCP server, connected, but got {servers}")
    prefix = f"mcp__{server}__"
    if other := [t for t in init.get("tools", []) if not t.startswith(prefix)]:
        raise RunError(f"other tools were available: {', '.join(other)}")

    blocks = [b for e in events for b in _blocks(e)]
    failed = {
        b["tool_use_id"] for b in blocks if b.get("type") == "tool_result" and b.get("is_error")
    }
    calls = tuple(
        ToolCall(b["name"].removeprefix(prefix), b["input"], failed=b["id"] in failed)
        for b in blocks
        if b.get("type") == "tool_use"
    )
    return Transcript(calls, str(result.get("result", "")), float(result.get("total_cost_usd", 0)))


def _event(line: str) -> dict[str, Any]:
    try:
        event = json.loads(line)
    except json.JSONDecodeError as exc:
        raise RunError(f"unreadable output line: {line[:200]}") from exc
    if not isinstance(event, dict):
        raise RunError(f"unexpected output line: {line[:200]}")
    return event


def _blocks(event: dict[str, Any]) -> list[dict[str, Any]]:
    if event.get("type") not in ("assistant", "user"):
        return []
    content = event["message"]["content"]
    return content if isinstance(content, list) else []
