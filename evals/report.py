"""Results as data, and as a readable Markdown page."""

from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from evals.questions import Question


class Call(BaseModel):
    tool: str
    args: dict[str, object]
    failed: bool


class Run(BaseModel):
    question: str
    run: int
    error: str | None = None
    """Why the run couldn't be graded. ``None`` if it was."""
    problems: list[str] = []
    calls: list[Call] = []

    @property
    def passed(self) -> bool:
        return self.error is None and not self.problems


class Results(BaseModel):
    date: str
    model: str
    effort: str
    claude_code: str
    server_commit: str
    uncommitted_changes: bool
    runs_per_question: int
    api_cost_usd: float
    regraded_from: str | None = None
    """The results whose saved calls were graded again, after a change to the questions."""
    runs: list[Run]


def score(runs: Iterable[Run]) -> str:
    graded = [r for r in runs if r.error is None]
    if not graded:
        return "not graded"
    passed = sum(r.passed for r in graded)
    return f"{passed}/{len(graded)} ({passed / len(graded):.0%})"


def to_markdown(name: str, results: Results, questions: Sequence[Question]) -> str:
    by_question = {q.id: [r for r in results.runs if r.question == q.id] for q in questions}
    current = [r for q in questions if q.gap is None for r in by_question[q.id]]
    gaps = [r for q in questions if q.gap is not None for r in by_question[q.id]]
    errors = [r for r in results.runs if r.error is not None]
    changed = " plus uncommitted changes" if results.uncommitted_changes else ""

    regraded = " (regraded)" if results.regraded_from is not None else ""

    lines = [f"# Tool-use eval: {name}, {results.date}{regraded}", ""]
    if results.regraded_from is not None:
        lines += [
            f"The saved calls of [`{results.regraded_from}`]({results.regraded_from}), "
            "graded again with corrected questions. Claude was not run again.",
            "",
        ]
    lines += [
        *(
            [
                f"- **Without the known gaps: {score(current)}**",
                f"- Known gaps: {score(gaps)}",
                f"- All questions: {score(results.runs)}",
            ]
            if gaps
            else [f"- **All questions: {score(results.runs)}**"]
        ),
        f"- Errors, not counted above: {len(errors)}",
        "",
        "| | |",
        "|---|---|",
        f"| Model | `{results.model}`, effort `{results.effort}` |",
        f"| Claude Code | {results.claude_code} |",
        f"| Server | commit `{results.server_commit}`{changed} |",
        f"| Runs | {results.runs_per_question} per question, {len(results.runs)} in total |",
        "",
        "## Per group",
        "",
        "| Group | Passed |",
        "|---|---|",
        *(
            f"| {group} | {score(r for q in members for r in by_question[q.id])} |"
            for group in dict.fromkeys(map(_group, questions))
            for members in [[q for q in questions if _group(q) == group]]
        ),
        "",
        "## Per question",
        "",
        "| Question | Group | Passed | Calls per run |",
        "|---|---|---|---|",
        *(
            f"| `{q.id}` | {_group(q)} | {score(runs)} | {_calls_per_run(runs)} |"
            for q in questions
            for runs in [by_question[q.id]]
        ),
        "",
        "## Failures",
        "",
    ]
    for question in questions:
        failures = [r for r in by_question[question.id] if r.error is None and not r.passed]
        if not failures:
            continue
        lines += [f"**`{question.id}`**: {question.prompt}", ""]
        if question.gap is not None:
            lines += [f"Known gap: {question.gap}", ""]
        for run in failures:
            calls = ", ".join(map(_call, run.calls)) or "no calls"
            lines.append(f"- Run {run.run}: {'; '.join(run.problems)}. Made: {calls}")
        lines.append("")
    if all(r.passed or r.error is not None for r in results.runs):
        lines += ["None.", ""]
    if errors:
        lines += ["## Errors", ""]
        lines += [f"- `{r.question}` run {r.run}: {r.error}" for r in errors]
    return "\n".join(lines).rstrip() + "\n"


def _calls_per_run(runs: Sequence[Run]) -> str:
    graded = [len(r.calls) for r in runs if r.error is None]
    return f"{sum(graded) / len(graded):.1f}" if graded else "-"


def _group(question: Question) -> str:
    return question.group if question.gap is None else f"{question.group} (known gap)"


def _call(call: Call) -> str:
    args = ", ".join(f"{k}={v!r}" for k, v in call.args.items())
    return f"`{call.tool}({args})`{' (failed)' if call.failed else ''}"
