"""Measure whether Claude picks the right tools, using your own Claude Code login.

    uv run python -m evals news --only vrt-latest --runs 1
    uv run python -m evals news --save
    uv run python -m evals news --save --resume evals/news/results/<file>.json
    uv run python -m evals news --save --regrade evals/news/results/<file>.json

This uses your Claude plan's limits, so it never runs in CI or as part of pytest. Only
--regrade doesn't: it grades saved calls again, after a change to the questions.
"""

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from mcp import Client, StdioServerParameters

from evals.claude_cli import RunError, ask, parse
from evals.grader import KnownArgs, ToolCall, grade
from evals.questions import Question, load_questions
from evals.report import Call, Results, Run, score, to_markdown

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
DEFAULT_MODEL = "claude-sonnet-5-6"
GIVE_UP_AFTER = 3


class Runner:
    def __init__(self, args: argparse.Namespace, config: Path, known: KnownArgs, raw: Path) -> None:
        self._name: str = args.name
        self._model: str = args.model
        self._raw = raw
        self._known = known
        self._ask = partial(
            ask,
            claude=args.claude,
            model=args.model,
            effort=args.effort,
            mcp_config=config,
            server=args.name,
            timeout=args.timeout,
        )
        self._lock = threading.Lock()
        self._errors_in_a_row = 0
        self.cost = 0.0

    def __call__(self, job: tuple[Question, int]) -> Run:
        question, number = job
        cost = 0.0
        if self._errors_in_a_row >= GIVE_UP_AFTER:
            return Run(question=question.id, run=number, error="not run: too many errors before it")
        try:
            output = self._ask(question.prompt)
            (self._raw / f"{question.id}-{number}.jsonl").write_text(output, encoding="utf-8")
            transcript = parse(output, server=self._name, model=self._model)
        except RunError as exc:
            run = Run(question=question.id, run=number, error=str(exc))
        else:
            cost = transcript.cost_usd
            run = Run(
                question=question.id,
                run=number,
                problems=grade(question, transcript.calls, self._known),
                calls=[
                    Call(tool=c.tool, args=dict(c.args), failed=c.failed) for c in transcript.calls
                ],
            )
        with self._lock:
            self._errors_in_a_row = 0 if run.error is None else self._errors_in_a_row + 1
            self.cost += cost
        label = "ERROR" if run.error is not None else "pass" if run.passed else "FAIL"
        print(
            f"{label:5} {run.question} {number}", run.error or "; ".join(run.problems), flush=True
        )
        return run


async def known_arguments(server: StdioServerParameters) -> KnownArgs:
    """Ask the server for its tools. Also shows that it starts, before any usage is spent."""
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    return {t.name: frozenset(t.input_schema.get("properties", {})) for t in tools}


def split_for_resume(
    previous: Results, questions: Sequence[Question]
) -> tuple[list[Run], list[tuple[Question, int]]]:
    """The runs to keep, and the ones to repeat because they were errors."""
    by_id = {q.id: q for q in questions}
    done = [r for r in previous.runs if r.error is None]
    jobs = [(by_id[r.question], r.run) for r in previous.runs if r.error is not None]
    return done, jobs


def regrade(
    previous: Results, name: str, questions: Sequence[Question], known: KnownArgs
) -> Results:
    """Grade the saved calls again. Runs that were errors stay errors."""
    by_id = {q.id: q for q in questions}
    runs = [
        run
        if run.error is not None
        else run.model_copy(
            update={
                "problems": grade(
                    by_id[run.question],
                    [ToolCall(c.tool, c.args, failed=c.failed) for c in run.calls],
                    known,
                )
            }
        )
        for run in previous.runs
    ]
    return previous.model_copy(update={"runs": runs, "regraded_from": name})


def write(results: Results, folder: Path, name: str, questions: Sequence[Question]) -> Path:
    """Write the JSON file and the readable page. Returns the path of the page."""
    folder.mkdir(exist_ok=True)
    suffix = "-regraded" if results.regraded_from is not None else ""
    stem = f"{results.date}-{results.model}-{results.server_commit}{suffix}"
    (folder / f"{stem}.json").write_text(
        results.model_dump_json(indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    page = folder / f"{stem}.md"
    page.write_text(to_markdown(name, results, questions), encoding="utf-8", newline="\n")
    return page


def git(*args: str) -> str:
    command = ["git", *args]
    return subprocess.run(  # noqa: S603
        command, cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__)
    parser.formatter_class = argparse.RawDescriptionHelpFormatter
    parser.add_argument("name", help="folder in evals/ with a server.py and a questions.toml")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these questions")
    parser.add_argument("--runs", type=int, default=3, help="runs per question (default: 3)")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"default: {DEFAULT_MODEL}")
    parser.add_argument("--effort", default="medium", help="default: medium")
    parser.add_argument("--timeout", type=int, default=180, help="seconds per run (default: 180)")
    parser.add_argument("--parallel", type=int, default=4, help="runs at a time (default: 4)")
    parser.add_argument("--save", action="store_true", help="write the results to the repository")
    again = parser.add_mutually_exclusive_group()
    again.add_argument(
        "--regrade",
        type=Path,
        metavar="JSON",
        help="grade the calls in these results again, without running Claude",
    )
    again.add_argument(
        "--resume",
        type=Path,
        metavar="JSON",
        help="repeat only the errors in these results, with the same model, effort and questions",
    )
    args = parser.parse_args(argv)
    args.claude = shutil.which("claude")
    if args.claude is None and args.regrade is None:
        parser.error("Claude Code isn't on the PATH")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    folder = EVALS / args.name
    questions = load_questions(folder / "questions.toml")
    if args.only:
        if unknown := set(args.only) - {q.id for q in questions}:
            print(f"No such question: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        questions = tuple(q for q in questions if q.id in args.only)

    jobs = [(q, n) for n in range(1, args.runs + 1) for q in questions]
    done: list[Run] = []
    date = f"{datetime.now(UTC):%Y-%m-%d}"
    cost = 0.0
    if args.resume is not None:
        previous = Results.model_validate_json(args.resume.read_text(encoding="utf-8"))
        args.model, args.effort = previous.model, previous.effort
        args.runs, date, cost = previous.runs_per_question, previous.date, previous.api_cost_usd
        done, jobs = split_for_resume(previous, questions)
        questions = tuple(q for q in questions if any(r.question == q.id for r in previous.runs))

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", f"evals.{args.name}.server"],
        env={"PYTHONPATH": str(ROOT)},
    )
    known = asyncio.run(known_arguments(server))
    raw = EVALS / ".runs" / f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
    raw.mkdir(parents=True)
    output = folder / "results" if args.save else raw

    if args.regrade is not None:
        previous = Results.model_validate_json(args.regrade.read_text(encoding="utf-8"))
        results = regrade(previous, args.regrade.name, questions, known)
        page = write(results, output, args.name, questions)
        print(f"Passed {score(results.runs)}. Results: {page}")
        return 0

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder_name:
        config = Path(folder_name) / "mcp.json"
        config.write_text(
            json.dumps(
                {"mcpServers": {args.name: server.model_dump(include={"command", "args", "env"})}}
            ),
            encoding="utf-8",
        )
        runner = Runner(args, config, known, raw)
        with ThreadPoolExecutor(args.parallel) as pool:
            runs = done + list(pool.map(runner, jobs))

    results = Results(
        date=date,
        model=args.model,
        effort=args.effort,
        claude_code=subprocess.run(  # noqa: S603
            [args.claude, "--version"], capture_output=True, text=True, check=True
        ).stdout.split()[0],
        server_commit=git("log", "-1", "--format=%h", "--", "src"),
        uncommitted_changes=bool(
            git("status", "--porcelain", "--", "src", "evals", ":!evals/*/results")
        ),
        runs_per_question=args.runs,
        api_cost_usd=round(cost + runner.cost, 2),
        runs=runs,
    )
    page = write(results, output, args.name, questions)
    print(f"\nPassed {score(runs)}. API price ${results.api_cost_usd}. Results: {page}")
    return 1 if any(r.error is not None for r in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
