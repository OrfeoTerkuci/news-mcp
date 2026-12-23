import json
import logging
from collections.abc import AsyncIterator

import pytest
import respx
from mcp import Client
from mcp.types import CallToolResult, TextContent, TextResourceContents
from pydantic import SecretStr

from news_mcp import server as server_module
from news_mcp.config import DEFAULT_FEEDS, GUARDIAN_BASE_URL, GUARDIAN_KEY_URL, Settings
from news_mcp.credentials import save_key
from news_mcp.errors import ConfigError
from news_mcp.log import JsonFormatter
from news_mcp.server import create_server
from tests.conftest import FakeKeyring, read_fixture

pytestmark = pytest.mark.anyio

STANDAARD = next(f for f in DEFAULT_FEEDS if f.id == "standaard")
ARTICLE_ID = "world/2026/dec/03/ai-datacentres-europe-annual-pollution"


def settings(*, api_key: str | None = "test-key") -> Settings:
    # A high rate keeps the limiter from sleeping between test requests.
    return Settings(guardian_api_key=api_key, guardian_rate_per_sec=1000)


@pytest.fixture
async def client() -> AsyncIterator[Client]:
    async with Client(create_server(settings()), raise_exceptions=True) as c:
        yield c


@pytest.fixture
async def keyless_client() -> AsyncIterator[Client]:
    async with Client(create_server(settings(api_key=None)), raise_exceptions=True) as c:
        yield c


def error_text(result: CallToolResult) -> str:
    assert result.is_error
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


async def test_lists_the_tools(client: Client) -> None:
    tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == {"search_news", "get_article", "latest_headlines", "list_sources"}
    for tool in tools.values():
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.idempotent_hint is True
        assert tool.annotations.open_world_hint is True
    schema = tools["latest_headlines"].input_schema
    assert schema["properties"]["source"]["$ref"] == "#/$defs/SourceId"
    assert set(schema["$defs"]["SourceId"]["enum"]) == {
        "guardian",
        "vrt",
        "standaard",
        "nieuwsblad",
        "gva",
    }


async def test_list_sources(client: Client) -> None:
    result = await client.call_tool("list_sources", {})
    assert not result.is_error
    assert result.structured_content is not None
    sources = {s["id"]: s for s in result.structured_content["sources"]}
    assert set(sources) == {"guardian", "vrt", "standaard", "nieuwsblad", "gva"}
    assert sources["guardian"]["capabilities"] == {"search": True, "full_text": True}
    assert sources["vrt"]["capabilities"] == {"search": False, "full_text": False}


async def test_sources_resource(client: Client) -> None:
    result = await client.read_resource("news://sources")
    content = result.contents[0]
    assert isinstance(content, TextResourceContents)
    assert content.mime_type == "application/json"
    assert next(s["id"] for s in json.loads(content.text)) == "guardian"


async def test_latest_headlines_from_rss(client: Client, respx_mock: respx.MockRouter) -> None:
    respx_mock.get(STANDAARD.url).respond(200, content=read_fixture("rss", "standaard.xml"))
    result = await client.call_tool(
        "latest_headlines", {"source": "standaard", "section": "Binnenland", "limit": 3}
    )
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["source"] == "standaard"
    items = result.structured_content["items"]
    assert [i["section"] for i in items] == ["Binnenland"]
    assert items[0]["paywalled"] is True


async def test_search_news(client: Client, respx_mock: respx.MockRouter) -> None:
    respx_mock.get(f"{GUARDIAN_BASE_URL}/search").respond(
        200, json=json.loads(read_fixture("guardian", "search.json"))
    )
    result = await client.call_tool("search_news", {"query": "belgium", "page_size": 3})
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["total"] == 25758
    assert result.structured_content["items"][0]["id"] == ARTICLE_ID


async def test_get_article(client: Client, respx_mock: respx.MockRouter) -> None:
    respx_mock.get(f"{GUARDIAN_BASE_URL}/{ARTICLE_ID}").respond(
        200, json=json.loads(read_fixture("guardian", "item.json"))
    )
    result = await client.call_tool("get_article", {"id": ARTICLE_ID})
    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["body_text"].startswith("Europe\u2019s planned AI boom")


class TestWithoutGuardianKey:
    async def test_guardian_is_listed_as_unavailable(self, keyless_client: Client) -> None:
        result = await keyless_client.call_tool("list_sources", {})
        assert result.structured_content is not None
        sources = {s["id"]: s for s in result.structured_content["sources"]}
        assert sources["guardian"]["available"] is False
        assert "GUARDIAN_API_KEY" in sources["guardian"]["notes"]
        assert "news-mcp setup" in sources["guardian"]["notes"]
        assert all(sources[i]["available"] for i in ("vrt", "standaard", "nieuwsblad", "gva"))

    @pytest.mark.parametrize(
        ("tool", "arguments"),
        [
            ("search_news", {"query": "belgium"}),
            ("get_article", {"id": ARTICLE_ID}),
            ("latest_headlines", {"source": "guardian"}),
        ],
    )
    async def test_guardian_tools_explain_how_to_set_the_key(
        self, keyless_client: Client, tool: str, arguments: dict[str, object]
    ) -> None:
        text = error_text(await keyless_client.call_tool(tool, arguments))
        assert "GUARDIAN_API_KEY" in text
        assert "news-mcp setup" in text
        assert GUARDIAN_KEY_URL in text


async def test_rss_works_without_a_key(
    keyless_client: Client, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(STANDAARD.url).respond(200, content=read_fixture("rss", "standaard.xml"))
    result = await keyless_client.call_tool("latest_headlines", {"source": "standaard"})
    assert not result.is_error


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("search_news", {"query": "x", "page_size": 0}, "page_size"),
        ("search_news", {"query": "x", "page_size": 51}, "page_size"),
        (
            "search_news",
            {"query": "x", "from_date": "2026-12-15", "to_date": "2026-12-01"},
            "from_date must be on or before to_date",
        ),
        ("search_news", {"query": "   "}, "Invalid search"),
        ("search_news", {"query": "x", "from_date": "15/12/2026"}, "from_date"),
        ("latest_headlines", {"source": "hln"}, "source"),
        ("get_article", {"id": "search"}, "not a Guardian article id"),
    ],
)
async def test_invalid_arguments(
    client: Client, tool: str, arguments: dict[str, object], message: str
) -> None:
    result = await client.call_tool(tool, arguments)
    assert message in error_text(result)


async def test_unknown_section_suggests_others(
    client: Client, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(STANDAARD.url).respond(200, content=read_fixture("rss", "standaard.xml"))
    result = await client.call_tool("latest_headlines", {"source": "standaard", "section": "x"})
    assert "Sections in it right now" in error_text(result)


async def test_upstream_failure_is_a_tool_error(
    client: Client, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(STANDAARD.url).respond(403)
    result = await client.call_tool("latest_headlines", {"source": "standaard"})
    assert "HTTP 403" in error_text(result)


async def test_rss_source_rejects_get_article_style_calls(client: Client) -> None:
    result = await client.call_tool("get_article", {"id": "https://www.standaard.be/x/1.html"})
    assert "not a theguardian.com URL" in error_text(result)


class TestSettings:
    def test_defaults_match_the_developer_key(self) -> None:
        s = Settings.from_env({})
        assert (s.guardian_rate_per_sec, s.guardian_daily_limit) == (1.0, 500)
        assert s.guardian_api_key is None
        assert s.feeds == DEFAULT_FEEDS

    def test_reads_env_and_ignores_the_rest(self) -> None:
        s = Settings.from_env({"GUARDIAN_API_KEY": "k", "LOG_LEVEL": "debug", "feeds": "x"})
        assert s.guardian_api_key is not None
        assert s.guardian_api_key.get_secret_value() == "k"
        assert s.log_level == "DEBUG"
        assert s.feeds == DEFAULT_FEEDS

    def test_key_is_hidden_in_repr(self) -> None:
        assert "k3y" not in repr(Settings.from_env({"GUARDIAN_API_KEY": "k3y"}))

    def test_blank_key_counts_as_missing(self) -> None:
        assert Settings.from_env({"GUARDIAN_API_KEY": "  "}).guardian_api_key is None

    def test_invalid_values_are_reported(self) -> None:
        with pytest.raises(ConfigError, match="GUARDIAN_RATE_PER_SEC"):
            Settings.from_env({"GUARDIAN_RATE_PER_SEC": "0"})


def test_json_log_lines_carry_extra_fields() -> None:
    record = logging.makeLogRecord(
        {"name": "news_mcp.test", "levelname": "INFO", "msg": "hello %s", "args": ("you",)}
    )
    record.source = "vrt"
    line = json.loads(JsonFormatter().format(record))
    assert line["msg"] == "hello you"
    assert line["source"] == "vrt"
    assert line["level"] == "INFO"


@pytest.mark.usefixtures("restore_logging")
class TestMain:
    def run_main(self, monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> list[Settings]:
        started: list[Settings] = []

        class FakeServer:
            def __init__(self, settings: Settings) -> None:
                started.append(settings)

            def run(self) -> None:
                pass

        for name in ("GUARDIAN_API_KEY", "GUARDIAN_RATE_PER_SEC", "LOG_LEVEL"):
            monkeypatch.delenv(name, raising=False)
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        monkeypatch.setattr(server_module, "create_server", FakeServer)
        server_module.main()
        return started

    def test_starts_without_a_key_and_warns_once(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        started = self.run_main(monkeypatch, {})
        assert len(started) == 1
        assert started[0].guardian_api_key is None
        lines = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
        warnings = [line for line in lines if line["level"] == "WARNING"]
        assert len(warnings) == 1
        assert "GUARDIAN_API_KEY" in warnings[0]["msg"]
        assert "news-mcp setup" in warnings[0]["msg"]
        assert capsys.readouterr().out == ""

    def test_no_warning_with_a_key(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self.run_main(monkeypatch, {"GUARDIAN_API_KEY": "k"})
        assert '"WARNING"' not in capsys.readouterr().err

    def test_uses_the_stored_key(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        fake_keyring: FakeKeyring,
    ) -> None:
        save_key(SecretStr("stored-key"))
        started = self.run_main(monkeypatch, {})
        assert started[0].guardian_api_key == SecretStr("stored-key")
        output = capsys.readouterr()
        assert '"WARNING"' not in output.err
        assert "stored-key" not in output.err

    def test_starts_with_a_broken_credential_store(
        self, monkeypatch: pytest.MonkeyPatch, fake_keyring: FakeKeyring
    ) -> None:
        fake_keyring.error = OSError("store is locked")
        started = self.run_main(monkeypatch, {})
        assert len(started) == 1
        assert started[0].guardian_api_key is None

    def test_invalid_settings_stop_startup(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as info:
            self.run_main(monkeypatch, {"GUARDIAN_RATE_PER_SEC": "fast"})
        assert info.value.code == 2
        assert "GUARDIAN_RATE_PER_SEC" in capsys.readouterr().err
