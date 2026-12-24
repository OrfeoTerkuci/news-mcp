import json
from datetime import UTC, date, datetime

import httpx
import pytest
import respx

from news_mcp.config import GUARDIAN_BASE_URL as BASE_URL
from news_mcp.errors import (
    ConfigError,
    InvalidInputError,
    NotFoundError,
    UpstreamError,
    UpstreamUnavailableError,
)
from news_mcp.models import SearchQuery
from news_mcp.sources.guardian import GuardianSource, normalise_article_id
from news_mcp.upstream.client import UpstreamClient
from tests.conftest import FakeClock, read_fixture

pytestmark = pytest.mark.anyio

ARTICLE_ID = "world/2026/dec/03/ai-datacentres-europe-annual-pollution"
SEARCH_URL = f"{BASE_URL}/search"
ITEM_URL = f"{BASE_URL}/{ARTICLE_ID}"


def guardian_json(name: str) -> object:
    return json.loads(read_fixture("guardian", f"{name}.json"))


def make_source(clock: FakeClock, *, api_key: str | None = "test-key") -> GuardianSource:
    client = None
    if api_key is not None:
        client = UpstreamClient(
            "The Guardian",
            base_url=BASE_URL,
            default_params={"api-key": api_key},
            sleep=clock.sleep,
            uniform=lambda _lo, hi: hi,
        )
    return GuardianSource(client, search_ttl=300, article_ttl=3600)


class TestSearch:
    async def test_maps_results(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("search"))
        results = await make_source(clock).search(SearchQuery(query="belgium", page_size=3))

        assert (results.total, results.page, results.pages) == (25758, 1, 8586)
        first = results.items[0]
        assert first.id == ARTICLE_ID
        assert first.source == "guardian"
        assert first.title == "AI boom in Europe could create as much annual pollution as Belgium"
        assert first.summary == (
            "Large-scale investigation finds planned datacentres would produce"
            " extra 116m tonnes of pollution a year"
        )
        assert first.byline == "Ajit Niranjan, Nico Schmidt and Ella Joyner"
        assert first.section == "World news"
        assert first.published_at == datetime(2026, 12, 3, 5, 0, 44, tzinfo=UTC)
        assert first.paywalled is False

    async def test_item_without_fields(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        body = guardian_json("search")
        assert isinstance(body, dict)
        del body["response"]["results"][1]["fields"]
        respx_mock.get(SEARCH_URL).respond(200, json=body)
        results = await make_source(clock).search(SearchQuery(query="belgium"))
        second = results.items[1]
        assert second.summary is None
        assert second.byline is None

    async def test_sends_query_parameters(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        route = respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("empty_search"))
        await make_source(clock).search(
            SearchQuery(
                query="energy prices",
                from_date=date(2026, 12, 1),
                to_date=date(2026, 12, 15),
                section=" Business ",
                page_size=5,
            )
        )
        params = route.calls.last.request.url.params
        assert params["q"] == "energy prices"
        assert params["from-date"] == "2026-12-01"
        assert params["to-date"] == "2026-12-15"
        assert params["section"] == "business"
        assert params["page-size"] == "5"
        assert params["order-by"] == "newest"
        assert params["page"] == "1"
        assert "query-fields" not in params
        assert params["show-fields"] == "trailText,byline"
        assert params["api-key"] == "test-key"

    async def test_sends_page_order_and_headline_only(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        route = respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("empty_search"))
        source = make_source(clock)
        await source.search(SearchQuery(query="x", page=2))
        assert route.calls.last.request.url.params["page"] == "2"
        await source.search(SearchQuery(query="x", order_by="relevance"))
        assert route.calls.last.request.url.params["order-by"] == "relevance"
        await source.search(SearchQuery(query="x", headline_only=True))
        assert route.calls.last.request.url.params["query-fields"] == "headline"
        assert route.call_count == 3

    async def test_repeated_search_is_cached(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        route = respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("search"))
        source = make_source(clock)
        await source.search(SearchQuery(query="belgium"))
        await source.search(SearchQuery(query="belgium"))
        await source.search(SearchQuery(query="brussels"))
        assert route.call_count == 2

    async def test_bad_request_message_is_passed_on(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(SEARCH_URL).respond(
            400, json={"response": {"status": "error", "message": "Invalid date format"}}
        )
        with pytest.raises(InvalidInputError, match="Invalid date format"):
            await make_source(clock).search(SearchQuery(query="x"))

    async def test_rejected_key(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        respx_mock.get(SEARCH_URL).respond(401, json={"message": "Unauthorized"})
        with pytest.raises(ConfigError, match=r"rejected the API key.*news-mcp setup"):
            await make_source(clock).search(SearchQuery(query="x"))

    async def test_unexpected_shape(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        body = guardian_json("search")
        assert isinstance(body, dict)
        del body["response"]["results"][0]["webUrl"]
        respx_mock.get(SEARCH_URL).respond(200, json=body)
        with pytest.raises(UpstreamError, match="unexpected shape"):
            await make_source(clock).search(SearchQuery(query="x"))

    async def test_wrong_type(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        body = guardian_json("search")
        assert isinstance(body, dict)
        body["response"]["total"] = "lots"
        respx_mock.get(SEARCH_URL).respond(200, json=body)
        with pytest.raises(UpstreamError, match="unexpected shape"):
            await make_source(clock).search(SearchQuery(query="x"))

    async def test_request_errors_leave_out_the_key(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(SEARCH_URL).mock(
            side_effect=httpx.TooManyRedirects(f"{SEARCH_URL}?api-key=test-key")
        )
        with pytest.raises(UpstreamError, match="TooManyRedirects") as info:
            await make_source(clock).search(SearchQuery(query="x"))
        assert "test-key" not in str(info.value)

    async def test_server_error_after_retries(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(SEARCH_URL).respond(502)
        with pytest.raises(UpstreamUnavailableError, match="HTTP 502"):
            await make_source(clock).search(SearchQuery(query="x"))


class TestLatest:
    async def test_newest_first_in_a_section(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        route = respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("search"))
        items = await make_source(clock).latest(section="World", limit=3)
        assert len(items) == 3
        params = route.calls.last.request.url.params
        assert "q" not in params
        assert params["section"] == "world"
        assert params["page-size"] == "3"
        assert params["order-by"] == "newest"

    async def test_unknown_section(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        respx_mock.get(SEARCH_URL).respond(200, json=guardian_json("empty_search"))
        with pytest.raises(NotFoundError, match="No Guardian section 'weather'"):
            await make_source(clock).latest(section="weather", limit=5)


class TestGetArticle:
    async def test_full_text(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        route = respx_mock.get(ITEM_URL).respond(200, json=guardian_json("item"))
        article = await make_source(clock).get_article(ARTICLE_ID)
        assert article.title == "AI boom in Europe could create as much annual pollution as Belgium"
        assert article.body_text.startswith("Europe\u2019s planned AI boom")
        assert article.word_count == 1195
        params = route.calls.last.request.url.params
        assert params["show-fields"] == "headline,trailText,byline,bodyText,wordcount"

    async def test_accepts_a_url(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        respx_mock.get(ITEM_URL).respond(200, json=guardian_json("item"))
        article = await make_source(clock).get_article(f"https://www.theguardian.com/{ARTICLE_ID}")
        assert article.id == ARTICLE_ID

    async def test_not_found(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        respx_mock.get(ITEM_URL).respond(404, json=guardian_json("not_found"))
        with pytest.raises(NotFoundError):
            await make_source(clock).get_article(ARTICLE_ID)

    async def test_item_without_body(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        body = guardian_json("item")
        assert isinstance(body, dict)
        body["response"]["content"]["type"] = "gallery"
        del body["response"]["content"]["fields"]["bodyText"]
        respx_mock.get(ITEM_URL).respond(200, json=body)
        with pytest.raises(UpstreamError, match="gallery without article text"):
            await make_source(clock).get_article(ARTICLE_ID)

    async def test_article_is_cached(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        route = respx_mock.get(ITEM_URL).respond(200, json=guardian_json("item"))
        source = make_source(clock)
        await source.get_article(ARTICLE_ID)
        await source.get_article(f"/{ARTICLE_ID}/")
        assert route.call_count == 1


class TestWithoutKey:
    def test_listed_as_unavailable(self, clock: FakeClock) -> None:
        info = make_source(clock, api_key=None).info
        assert info.available is False
        assert info.notes is not None
        assert "GUARDIAN_API_KEY" in info.notes

    async def test_calls_explain_how_to_get_a_key(self, clock: FakeClock) -> None:
        source = make_source(clock, api_key=None)
        with pytest.raises(ConfigError, match="GUARDIAN_API_KEY"):
            await source.search(SearchQuery(query="x"))
        with pytest.raises(ConfigError, match=r"open-platform\.theguardian\.com"):
            await source.latest(section=None, limit=5)
        with pytest.raises(ConfigError):
            await source.get_article(ARTICLE_ID)


class TestNormaliseArticleId:
    @pytest.mark.parametrize(
        "value",
        [
            ARTICLE_ID,
            f" /{ARTICLE_ID}/ ",
            f"https://www.theguardian.com/{ARTICLE_ID}",
            f"https://theguardian.com/{ARTICLE_ID}?CMP=share",
        ],
    )
    def test_accepted(self, value: str) -> None:
        assert normalise_article_id(value) == ARTICLE_ID

    @pytest.mark.parametrize(
        "value",
        ["", "search", "World/2026/Dec/14/x", "../search", "https://example.com/world/2026/x"],
    )
    def test_rejected(self, value: str) -> None:
        with pytest.raises(InvalidInputError):
            normalise_article_id(value)
