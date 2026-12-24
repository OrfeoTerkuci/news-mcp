from datetime import UTC, datetime

import pytest
import respx

from news_mcp.config import DEFAULT_FEEDS, FeedConfig
from news_mcp.errors import NotFoundError, UnsupportedOperationError, UpstreamError
from news_mcp.models import SearchQuery
from news_mcp.sources.rss import RssSource, parse_feed
from news_mcp.text import cut_words, html_to_text
from news_mcp.upstream.client import UpstreamClient
from tests.conftest import FakeClock, read_fixture

pytestmark = pytest.mark.anyio

FEED_BY_ID = {feed.id: feed for feed in DEFAULT_FEEDS}
VRT = FEED_BY_ID["vrt"]
STANDAARD = FEED_BY_ID["standaard"]


def feed_bytes(config: FeedConfig) -> bytes:
    return read_fixture("rss", f"{config.id}.xml")


def make_source(config: FeedConfig, clock: FakeClock) -> RssSource:
    client = UpstreamClient(config.name, sleep=clock.sleep, uniform=lambda _lo, hi: hi)
    return RssSource(config, client, ttl=120)


class TestParseFeed:
    @pytest.mark.parametrize("config", DEFAULT_FEEDS, ids=lambda f: f.id)
    def test_every_recorded_feed_parses(self, config: FeedConfig) -> None:
        headlines = parse_feed(feed_bytes(config), config)
        assert len(headlines) == 5
        assert all(h.source == config.id for h in headlines)
        assert all(h.published_at.tzinfo is not None for h in headlines)
        dates = [h.published_at for h in headlines]
        assert dates == sorted(dates, reverse=True)

    def test_atom_feed_fields(self) -> None:
        first = parse_feed(feed_bytes(VRT), VRT)[0]
        assert first.title.startswith("Anzegem gaat alle gemeentelijke diensten")
        assert str(first.url) == "https://vrtnws.be/p.bDo0oOaN5"
        assert first.section == "Binnenland"
        assert first.published_at == datetime(2026, 12, 15, 20, 1, 38, tzinfo=UTC)
        assert first.paywalled is None

    def test_empty_atom_category_becomes_none(self) -> None:
        sections = [h.section for h in parse_feed(feed_bytes(VRT), VRT)]
        assert None in sections

    def test_mediahuis_fields(self) -> None:
        first = parse_feed(feed_bytes(STANDAARD), STANDAARD)[0]
        assert first.section == "Cultuur en media"
        assert first.byline == "Karsten Lemmens"
        assert first.paywalled is True
        assert first.summary is not None
        assert first.summary.startswith("Bij de Waalse krant")

    def test_free_articles_are_marked(self) -> None:
        paywalled = [h.paywalled for h in parse_feed(feed_bytes(STANDAARD), STANDAARD)]
        assert False in paywalled

    def test_invalid_item_is_skipped(self, caplog: pytest.LogCaptureFixture) -> None:
        xml = feed_bytes(STANDAARD).decode()
        start = xml.index("<title>", xml.index("<item>"))
        end = xml.index("</title>", start) + len("</title>")
        broken = xml[:start] + "<title></title>" + xml[end:]
        headlines = parse_feed(broken.encode(), STANDAARD)
        assert len(headlines) == 4
        assert "skipped invalid feed item" in caplog.text

    def test_all_items_invalid_is_an_error(self) -> None:
        xml = (
            "<rss version='2.0'><channel><title>x</title>"
            "<item><title>No link or date</title></item></channel></rss>"
        )
        with pytest.raises(UpstreamError, match="None of the 1 items"):
            parse_feed(xml.encode(), STANDAARD)

    def test_garbage_is_an_error(self) -> None:
        with pytest.raises(UpstreamError, match="could not be parsed"):
            parse_feed(b"<html><body>Login required</body", STANDAARD)

    def test_empty_feed_is_empty(self) -> None:
        xml = b"<rss version='2.0'><channel><title>x</title></channel></rss>"
        assert parse_feed(xml, STANDAARD) == ()


class TestRssSource:
    async def test_latest_respects_limit(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(STANDAARD.url).respond(200, content=feed_bytes(STANDAARD))
        items = await make_source(STANDAARD, clock).latest(section=None, limit=2)
        assert len(items) == 2

    async def test_section_filter_is_case_insensitive(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(STANDAARD.url).respond(200, content=feed_bytes(STANDAARD))
        items = await make_source(STANDAARD, clock).latest(section=" cultuur EN media", limit=10)
        assert len(items) == 2
        assert {h.section for h in items} == {"Cultuur en media"}

    async def test_unknown_section_lists_the_present_ones(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(STANDAARD.url).respond(200, content=feed_bytes(STANDAARD))
        with pytest.raises(NotFoundError, match="Binnenland, Cultuur en media"):
            await make_source(STANDAARD, clock).latest(section="Weer", limit=10)

    async def test_feed_is_cached(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        route = respx_mock.get(VRT.url).respond(200, content=feed_bytes(VRT))
        source = make_source(VRT, clock)
        await source.latest(section=None, limit=5)
        await source.latest(section="Binnenland", limit=5)
        assert route.call_count == 1

    async def test_http_error_is_reported(
        self, respx_mock: respx.MockRouter, clock: FakeClock
    ) -> None:
        respx_mock.get(STANDAARD.url).respond(403)
        with pytest.raises(UpstreamError, match="HTTP 403"):
            await make_source(STANDAARD, clock).latest(section=None, limit=5)

    async def test_follows_redirects(self, respx_mock: respx.MockRouter, clock: FakeClock) -> None:
        config = FeedConfig(
            id="standaard",
            name="De Standaard",
            publisher="Mediahuis",
            homepage="https://www.standaard.be/",
            url="https://www.standaard.be/rss",
            sections="",
        )
        respx_mock.get(config.url).respond(301, headers={"Location": STANDAARD.url})
        respx_mock.get(STANDAARD.url).respond(200, content=feed_bytes(STANDAARD))
        items = await make_source(config, clock).latest(section=None, limit=1)
        assert len(items) == 1

    async def test_get_article_is_unsupported(self, clock: FakeClock) -> None:
        with pytest.raises(UnsupportedOperationError, match="headlines and teasers only"):
            await make_source(VRT, clock).get_article("anything")

    def test_info(self, clock: FakeClock) -> None:
        info = make_source(VRT, clock).info
        assert info.kind == "rss"
        assert info.capabilities.search is True
        assert info.available is True


def feed_of(*items: tuple[str, str, int]) -> bytes:
    """A feed of (title, teaser, day in December 2026)."""
    entries = "".join(
        f"<item><title>{title}</title><description>{teaser}</description>"
        f"<link>https://www.standaard.be/{n}</link><category>Sport</category>"
        f"<pubDate>{day:02} Dec 2026 12:00:00 GMT</pubDate></item>"
        for n, (title, teaser, day) in enumerate(items)
    )
    return f"<rss version='2.0'><channel>{entries}</channel></rss>".encode()


class TestRssSearch:
    @pytest.fixture
    def source(self, respx_mock: respx.MockRouter, clock: FakeClock) -> RssSource:
        content = feed_of(
            ("Weer", "Regen na de staking", 14),
            ("Staking op het spoor", "", 13),
            ("Staking voorbij", "Na de staking rijdt alles weer", 12),
            ("Voetbal", "Bekerduels geloot", 11),
        )
        respx_mock.get(STANDAARD.url).respond(200, content=content)
        return make_source(STANDAARD, clock)

    async def titles(self, source: RssSource, **fields: object) -> list[str]:
        query = SearchQuery.model_validate({"query": "staking", **fields})
        return [h.title for h in (await source.search(query)).items]

    async def test_newest_first(self, source: RssSource) -> None:
        assert await self.titles(source) == ["Weer", "Staking op het spoor", "Staking voorbij"]

    async def test_relevance(self, source: RssSource) -> None:
        titles = await self.titles(source, order_by="relevance")
        assert titles == ["Staking voorbij", "Staking op het spoor", "Weer"]

    async def test_headline_only(self, source: RssSource) -> None:
        titles = await self.titles(source, headline_only=True)
        assert titles == ["Staking op het spoor", "Staking voorbij"]

    async def test_dates_are_inclusive(self, source: RssSource) -> None:
        titles = await self.titles(source, from_date="2026-12-13", to_date="2026-12-13")
        assert titles == ["Staking op het spoor"]

    async def test_pages(self, source: RssSource) -> None:
        result = await source.search(SearchQuery(query="staking", page=2, page_size=2))
        assert (result.total, result.page, result.pages) == (3, 2, 2)
        assert [h.title for h in result.items] == ["Staking voorbij"]
        assert await self.titles(source, page=3, page_size=2) == []

    async def test_no_match(self, source: RssSource) -> None:
        result = await source.search(SearchQuery(query="verkiezingen"))
        assert (result.total, result.pages, result.items) == (0, 0, [])

    async def test_unknown_section(self, source: RssSource) -> None:
        with pytest.raises(NotFoundError, match="Sections in it right now: Sport"):
            await self.titles(source, section="Weer")

    async def test_uses_the_cached_feed(
        self, source: RssSource, respx_mock: respx.MockRouter
    ) -> None:
        await source.latest(section=None, limit=1)
        await self.titles(source)
        await self.titles(source, page=2)
        assert respx_mock.calls.call_count == 1


class TestCutWords:
    @pytest.mark.parametrize(
        ("start", "limit", "expected"),
        [
            (1, None, ("one two\nthree  four", 4, 4)),
            (1, 3, ("one two\nthree", 3, 4)),
            (3, 10, ("three  four", 4, 4)),
            (5, 1, ("", 4, 4)),
        ],
    )
    def test_cut(self, start: int, limit: int | None, expected: tuple[str, int, int]) -> None:
        assert cut_words(" one two\nthree  four ", start, limit) == expected


class TestHtmlToText:
    @pytest.mark.parametrize(
        ("html", "text"),
        [
            ("<p>One</p><p>Two &amp; three</p>", "One Two & three"),
            ("plain   text\n here", "plain text here"),
            ("<strong></strong>", None),
            (None, None),
        ],
    )
    def test_conversions(self, html: str | None, text: str | None) -> None:
        assert html_to_text(html) == text
