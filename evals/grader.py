"""Grade a run by its tool calls: names and arguments only, never the answer text."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from evals.questions import Contains, ExpectedCall, Present, Question, Rule

type KnownArgs = Mapping[str, frozenset[str]]
"""The argument names in each tool's schema."""


@dataclass(frozen=True, slots=True)
class ToolCall:
    tool: str
    args: Mapping[str, object]
    failed: bool = False


def grade(question: Question, calls: Sequence[ToolCall], known_args: KnownArgs) -> list[str]:
    """What is wrong with these calls. An empty list is a pass.

    A failed call never meets an expectation, but it isn't held against the run either if a
    later call does: recovering from an error message is what the messages are for.
    """
    expected_tools = {e.tool for e in question.expect}
    unexpected = {c.tool for c in calls} - expected_tools - set(question.allow)
    problems = [f"called {tool}, which this question doesn't need" for tool in sorted(unexpected)]
    problems.extend(
        f"no successful call matches {describe(expected)}"
        for expected in question.expect
        if not any(_matches(expected, call, known_args) for call in calls)
    )

    counted = sum(not c.failed and c.tool not in question.allow for c in calls)
    if question.max_calls is not None and counted > question.max_calls:
        problems.append(f"made {counted} calls instead of at most {question.max_calls}")
    return problems


def describe(expected: ExpectedCall) -> str:
    return f"{expected.tool}({', '.join(_describe(*item) for item in expected.args.items())})"


def _describe(name: str, rule: Rule) -> str:
    match rule:
        case Present():
            return f"{name} {'given' if rule.present else 'left out'}"
        case Contains():
            return f"{name} containing {' and '.join(rule.contains)}"
        case tuple():
            return f"{name}={' or '.join(map(str, rule))}"
        case _:
            return f"{name}={rule}"


def _matches(expected: ExpectedCall, call: ToolCall, known_args: KnownArgs) -> bool:
    if call.failed or call.tool != expected.tool:
        return False
    # The server ignores arguments it doesn't have, so a made-up one achieves nothing.
    known = known_args.get(call.tool, frozenset())
    given = {k: v for k, v in call.args.items() if k in known and v is not None}
    return all(
        _accepts(rule, next((given[n] for n in names.split("|") if n in given), None))
        for names, rule in expected.args.items()
    )


def _accepts(rule: Rule, value: object) -> bool:
    if isinstance(rule, Present):
        return rule.present == (value is not None)
    if value is None:
        return False
    if isinstance(rule, Contains):
        text = _normalise(value)
        return all(any(o in text for o in _normalise(c).split("|")) for c in rule.contains)
    accepted = rule if isinstance(rule, tuple) else (rule,)
    return _normalise(value) in map(_normalise, accepted)


def _normalise(value: object) -> str:
    return str(value).strip().casefold()
