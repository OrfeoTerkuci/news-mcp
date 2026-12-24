"""The eval's own code. Nothing here calls Claude."""

import json
from pathlib import Path

import pytest
import respx
from mcp import Client
from pydantic import ValidationError

from evals.__main__ import regrade, split_for_resume
from evals.claude_cli import RunError, clean_env, parse
from evals.grader import ToolCall, grade
from evals.news.server import mock_upstreams
from evals.questions import Question, QuestionFile, load_questions
from evals.report import Call, Results, Run, to_markdown
from news_mcp.config import Settings
from news_mcp.server import create_server

QUESTIONS = load_questions(Path(__file__).parent.parent / "evals" / "news" / "questions.toml")
KNOWN = {
    "search": frozenset({"query", "section", "size"}),
    "read": frozenset({"id"}),
    "list_sources": frozenset[str](),
}
MODEL = "claude-test"


def question(**fields: object) -> Question:
    return Question.model_validate({"id": "q", "group": "g", "prompt": "p", **fields})


def search(failed: bool = False, **args: object) -> ToolCall:
    return ToolCall("search", args, failed)


class TestGrader:
    @pytest.mark.parametrize(
        ("rule", "value", "passes"),
        [
            ("Gent", " gent ", True),
            ("Gent", "Aalst", False),
            (5, 5, True),
            (5, 10, False),
            ("Gent", ["gent"], True),
            ("Gent", ["Gent", "Aalst"], False),
            (["Economie", "Bedrijven"], "bedrijven", True),
            (["Economie", "Bedrijven"], "Sport", False),
            ({"contains": ["climate|cop"]}, "COP31 AND summit", True),
            ({"contains": ["climate|cop"]}, "summit", False),
            ({"contains": ["vrt", "gva"]}, ["gva", "vrt"], True),
            ({"contains": ["vrt", "gva"]}, ["gva"], False),
            ({"present": True}, "anything", True),
            ({"present": True}, None, False),
            ({"present": False}, None, True),
            ({"present": False}, "anything", False),
        ],
    )
    def test_argument_rules(self, rule: object, value: object, passes: bool) -> None:
        q = question(expect=[{"tool": "search", "args": {"query": rule}}])
        assert (grade(q, [search(query=value)], KNOWN) == []) is passes

    def test_an_argument_may_have_two_names(self) -> None:
        q = question(expect=[{"tool": "search", "args": {"topic|section": "world"}}])
        assert grade(q, [search(section="world")], KNOWN) == []

    def test_ignores_arguments_the_tool_does_not_have(self) -> None:
        q = question(expect=[{"tool": "search", "args": {"page": 2}}])
        assert grade(q, [search(query="x", page=2)], KNOWN) != []

    def test_ungraded_arguments_do_not_matter(self) -> None:
        q = question(expect=[{"tool": "search", "args": {"query": "x"}}])
        assert grade(q, [search(query="x", size=50)], KNOWN) == []

    def test_every_expected_call_is_needed(self) -> None:
        q = question(expect=[{"tool": "search"}, {"tool": "read", "args": {"id": "a"}}])
        assert grade(q, [ToolCall("read", {"id": "a"}), search()], KNOWN) == []
        assert grade(q, [search()], KNOWN) == ["no successful call matches read(id=a)"]

    def test_a_failed_call_counts_only_if_it_is_corrected(self) -> None:
        q = question(max_calls=1, expect=[{"tool": "search", "args": {"section": "world"}}])
        assert grade(q, [search(failed=True, section="world")], KNOWN) != []
        assert grade(q, [search(failed=True, section="x"), search(section="world")], KNOWN) == []

    def test_other_tools_are_wrong_even_if_they_fail(self) -> None:
        q = question()
        assert grade(q, [], KNOWN) == []
        assert grade(q, [ToolCall("list_sources", {})], KNOWN) == []
        assert grade(q, [ToolCall("read", {}, failed=True)], KNOWN) == [
            "called read, which this question doesn't need"
        ]
        assert grade(question(allow=[]), [ToolCall("list_sources", {})], KNOWN) != []

    def test_call_limit_leaves_out_allowed_tools(self) -> None:
        q = question(max_calls=1, expect=[{"tool": "search"}])
        assert grade(q, [ToolCall("list_sources", {}), search()], KNOWN) == []
        assert grade(q, [search(), search()], KNOWN) == ["made 2 calls instead of at most 1"]

    def test_an_allowed_tool_may_have_a_limit(self) -> None:
        q = question(expect=[{"tool": "search"}], allow=[{"tool": "read", "max": 2}])
        read = ToolCall("read", {"id": "a"})
        assert grade(q, [search(), read, read], KNOWN) == []
        assert grade(q, [search(), read, read, read], KNOWN) == [
            "made 3 calls to read instead of at most 2"
        ]

    def test_an_allowed_call_may_need_certain_arguments(self) -> None:
        q = question(allow=[{"tool": "search", "args": {"section": "world"}}])
        assert grade(q, [search(section="world")], KNOWN) == []
        assert grade(q, [search(section="world"), search()], KNOWN) == [
            "called search, which this question doesn't need"
        ]


def init(**changes: object) -> dict[str, object]:
    return {
        "type": "system",
        "subtype": "init",
        "model": MODEL,
        "tools": ["mcp__news__search"],
        "mcp_servers": [{"name": "news", "status": "connected"}],
        **changes,
    }


def message(role: str, *blocks: dict[str, object]) -> dict[str, object]:
    return {"type": role, "message": {"content": list(blocks)}}


def tool_use(call_id: str, **args: object) -> dict[str, object]:
    return {"type": "tool_use", "id": call_id, "name": "mcp__news__search", "input": args}


RESULT: dict[str, object] = {
    "type": "result",
    "is_error": False,
    "result": "Done.",
    "total_cost_usd": 0.5,
}


def lines(*events: dict[str, object]) -> str:
    return "\n".join(map(json.dumps, events)) + "\n"


class TestParse:
    def test_reads_calls_and_which_of_them_failed(self) -> None:
        output = lines(
            init(),
            message("assistant", {"type": "text", "text": "Searching."}, tool_use("1", query="a")),
            message("user", {"type": "tool_result", "tool_use_id": "1", "is_error": True}),
            message("assistant", tool_use("2", query="b")),
            message("user", {"type": "tool_result", "tool_use_id": "2", "content": "ok"}),
            {"type": "rate_limit_event"},
            RESULT,
            {"type": "system", "subtype": "something_after_the_result"},
        )
        transcript = parse(output, server="news", model=MODEL)
        assert transcript.calls == (search(query="a", failed=True), search(query="b"))
        assert transcript.answer == "Done."
        assert transcript.cost_usd == 0.5

    @pytest.mark.parametrize(
        ("output", "message"),
        [
            (lines(init()), "without a result"),
            ("not json\n", "unreadable output"),
            (
                lines(init(), {**RESULT, "is_error": True, "result": "usage limit reached"}),
                "usage limit reached",
            ),
            (lines(init(model="claude-other"), RESULT), "ran on claude-other"),
            (lines(init(mcp_servers=[{"name": "news", "status": "failed"}]), RESULT), "failed"),
            (
                lines(
                    init(
                        mcp_servers=[
                            {"name": "news", "status": "connected"},
                            {"name": "gmail", "status": "connected"},
                        ]
                    ),
                    RESULT,
                ),
                "gmail",
            ),
            (lines(init(tools=["Bash", "mcp__news__search"]), RESULT), "other tools.*Bash"),
        ],
    )
    def test_an_unusable_run_is_an_error(self, output: str, message: str) -> None:
        with pytest.raises(RunError, match=message):
            parse(output, server="news", model=MODEL)


def test_the_calling_environment_does_not_leak_in() -> None:
    env = clean_env(
        {"PATH": "p", "CLAUDE_EFFORT": "max", "ANTHROPIC_API_KEY": "k", "CLAUDE_CONFIG_DIR": "c"}
    )
    assert env["PATH"] == "p"
    assert env["CLAUDE_CONFIG_DIR"] == "c"
    assert "CLAUDE_EFFORT" not in env
    assert "ANTHROPIC_API_KEY" not in env


def example_results() -> Results:
    return Results(
        date="2026-12-23",
        model=MODEL,
        effort="medium",
        claude_code="1.0",
        server_commit="abc",
        uncommitted_changes=False,
        runs_per_question=2,
        api_cost_usd=0,
        runs=[
            Run(question="a", run=1, calls=[Call(tool="search", args={}, failed=False)] * 2),
            Run(question="a", run=2, error="timed out"),
            Run(question="b", run=1, problems=["wrong tool"]),
            Run(question="b", run=2, problems=["wrong tool"]),
        ],
    )


def test_resuming_repeats_only_the_errors() -> None:
    results = example_results()
    a, b = question(id="a"), question(id="b")
    done, jobs = split_for_resume(results, [a, b])
    assert done == [r for r in results.runs if r.error is None]
    assert jobs == [(a, 2)]


def test_regrading_keeps_the_calls_and_the_errors() -> None:
    before = example_results()
    questions = [question(id="a", expect=[{"tool": "read"}], allow=["search"]), question(id="b")]
    after = regrade(before, "old.json", questions, KNOWN)
    assert [r.calls for r in after.runs] == [r.calls for r in before.runs]
    assert after.runs[0].problems == ["no successful call matches read()"]
    assert after.runs[1].error == "timed out"
    assert after.runs[2].passed
    assert "[`old.json`](old.json)" in to_markdown("news", after, questions)


def test_report_keeps_gaps_and_errors_apart() -> None:
    questions = [question(id="a"), question(id="b", gap="no paging")]
    page = to_markdown("news", example_results(), questions)
    assert "Without the known gaps: 1/1 (100%)" in page
    assert "Known gaps: 0/2 (0%)" in page
    assert "All questions: 1/3 (33%)" in page
    assert "| g (known gap) | 0/2 (0%) |" in page
    assert "| `a` | g | 1/1 (100%) | 2.0 |" in page
    assert "`a` run 2: timed out" in page
    assert "Run 1: wrong tool. Made: no calls" in page


def test_report_without_gaps_has_one_score() -> None:
    page = to_markdown("news", example_results(), [question(id="a"), question(id="b")])
    assert "**All questions: 1/3 (33%)**" in page
    assert "nown gaps" not in page


class TestNewsQuestions:
    def test_typos_and_duplicate_ids_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            question(expects=[])
        with pytest.raises(ValidationError, match="unique"):
            QuestionFile(question=(question(), question()))

    @pytest.mark.anyio
    async def test_only_gap_questions_may_need_something_the_server_lacks(self) -> None:
        server = create_server(Settings(guardian_api_key="x"))
        async with Client(server, raise_exceptions=True) as client:
            tools = (await client.list_tools()).tools
        known = {t.name: set(t.input_schema.get("properties", {})) for t in tools}
        for q in QUESTIONS:
            assert {a.tool for a in q.allow} <= set(known), q.id
            possible = all(
                e.tool in known and all(known[e.tool] & set(a.split("|")) for a in e.args)
                for e in q.expect
            )
            assert possible or q.gap is not None, q.id

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ("tool", "args", "text"),
        [
            *(
                ("latest_headlines", {"source": source, "section": "Binnenland"}, "Spoorstaking")
                for source in ("vrt", "standaard", "nieuwsblad", "gva")
            ),
            ("latest_headlines", {"source": "guardian", "section": "world"}, "world/"),
            ("search_news", {"query": "spoorstaking", "source": ["vrt", "gva"]}, "Spoorstaking"),
            ("search_news", {"query": "wind", "page": 2}, "part 11"),
            (
                "search_news",
                {"query": "coral reefs", "from_date": "2026-11-01", "to_date": "2026-11-03"},
                "world/2026/nov/03/coral-reefs-1",
            ),
            ("get_article", {"id": "world/2026/nov/03/coral-reefs-1"}, "2026-11-03T06:00:00Z"),
        ],
    )
    async def test_synthetic_data_passes_through_the_real_server(
        self, respx_mock: respx.MockRouter, tool: str, args: dict[str, object], text: str
    ) -> None:
        mock_upstreams(respx_mock)
        settings = Settings(guardian_api_key="x", guardian_rate_per_sec=1000)
        async with Client(create_server(settings), raise_exceptions=True) as client:
            result = await client.call_tool(tool, args)
        assert not result.is_error
        assert text in json.dumps(result.structured_content)
