"""The MCP server: tools, the sources resource, and wiring."""

import asyncio
import logging
import sys
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator, Iterable, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field, TypeAdapter, ValidationError

from news_mcp import __version__
from news_mcp.config import GUARDIAN_BASE_URL, GUARDIAN_KEY_HELP, Settings
from news_mcp.credentials import with_stored_key
from news_mcp.errors import ConfigError, InvalidInputError, NewsError
from news_mcp.log import configure_logging
from news_mcp.models import (
    Article,
    Headline,
    HeadlineList,
    SearchQuery,
    SearchResults,
    SortOrder,
    SourceFailure,
    SourceId,
    SourceInfo,
    SourceList,
)
from news_mcp.sources.base import NewsSource
from news_mcp.sources.guardian import GuardianSource
from news_mcp.sources.rss import RssSource
from news_mcp.text import cut_words
from news_mcp.upstream.client import UpstreamClient
from news_mcp.upstream.ratelimit import RateLimiter

logger = logging.getLogger(__name__)

INSTRUCTIONS = """\
News from The Guardian (English, searchable, full article text) and four Belgian
Dutch-language sources via RSS: VRT NWS, De Standaard, Het Nieuwsblad and Gazet van
Antwerpen (current headlines and teasers only). Call list_sources to see what each supports.
Always give the article URL when citing a story.
"""

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)

_SOURCE_LIST = TypeAdapter(list[SourceInfo])


@dataclass(frozen=True, slots=True)
class AppContext:
    sources: Mapping[SourceId, NewsSource]


def build_sources(settings: Settings) -> dict[SourceId, NewsSource]:
    sources: dict[SourceId, NewsSource] = {}

    guardian_client = None
    if settings.guardian_api_key is not None:
        guardian_client = UpstreamClient(
            "The Guardian",
            base_url=GUARDIAN_BASE_URL,
            default_params={"api-key": settings.guardian_api_key.get_secret_value()},
            limiter=RateLimiter(
                settings.guardian_rate_per_sec,
                settings.guardian_daily_limit,
                name="the Guardian",
            ),
        )
    sources["guardian"] = GuardianSource(
        guardian_client, search_ttl=settings.search_ttl, article_ttl=settings.article_ttl
    )

    for feed in settings.feeds:
        sources[feed.id] = RssSource(feed, UpstreamClient(feed.name), ttl=settings.rss_ttl)
    return sources


@contextmanager
def reporting_errors() -> Generator[None]:
    """Turn expected failures into MCP tool errors the model can read and act on."""
    try:
        yield
    except NewsError as exc:
        logger.info("tool error", extra={"error": type(exc).__name__, "detail": str(exc)})
        raise ToolError(str(exc)) from exc


def _sources(ctx: Context[AppContext]) -> Mapping[SourceId, NewsSource]:
    return ctx.request_context.lifespan_context.sources


type OneOrMoreSources = SourceId | Annotated[list[SourceId], Field(min_length=1)]


async def _ask_each[T](
    ctx: Context[AppContext],
    source: SourceId | list[SourceId],
    ask: Callable[[NewsSource], Awaitable[T]],
) -> tuple[dict[SourceId, T], list[SourceFailure]]:
    """Ask the sources at the same time. One that fails is reported next to the others' answers;
    it is only an error if none of them answered.
    """
    ids = list(dict.fromkeys([source] if isinstance(source, str) else source))

    async def attempt(source_id: SourceId) -> T | NewsError:
        try:
            return await ask(_sources(ctx)[source_id])
        except NewsError as exc:
            return exc

    outcomes = dict(zip(ids, await asyncio.gather(*map(attempt, ids)), strict=True))
    errors = {i: o for i, o in outcomes.items() if isinstance(o, NewsError)}
    if len(errors) == len(ids):
        if len(ids) == 1:
            raise errors[ids[0]]
        raise NewsError("Every source failed. " + " ".join(f"{i}: {e}" for i, e in errors.items()))
    for source_id, exc in errors.items():
        logger.info(
            "source failed",
            extra={"source": source_id, "error": type(exc).__name__, "detail": str(exc)},
        )
    return (
        {i: o for i, o in outcomes.items() if not isinstance(o, NewsError)},
        [SourceFailure(source=i, error=str(e)) for i, e in errors.items()],
    )


def _newest_first(items: Iterable[Headline]) -> list[Headline]:
    return sorted(items, key=lambda h: h.published_at, reverse=True)


async def search_news(
    query: Annotated[
        str,
        Field(description="Search terms. Supports AND, OR, NOT and quoted phrases."),
    ],
    ctx: Context[AppContext],
    source: Annotated[
        OneOrMoreSources,
        Field(description="Source id, or a list of them to search several in one call."),
    ] = "guardian",
    from_date: Annotated[
        date | None, Field(description="Earliest publication date, YYYY-MM-DD.")
    ] = None,
    to_date: Annotated[
        date | None, Field(description="Latest publication date, YYYY-MM-DD.")
    ] = None,
    section: Annotated[
        str | None,
        Field(
            description=(
                "Guardian: a section id, e.g. world, politics, technology, business. "
                "Belgian sources: a category in Dutch."
            )
        ),
    ] = None,
    headline_only: Annotated[
        bool, Field(description="Match headlines only, which leaves out passing mentions.")
    ] = False,
    order_by: Annotated[
        SortOrder, Field(description="newest, or relevance for the best matches first.")
    ] = "newest",
    page: Annotated[
        int, Field(ge=1, description="Page of results; `pages` in the result says how many.")
    ] = 1,
    page_size: Annotated[
        int, Field(ge=1, le=50, description="Number of results per page, for each source.")
    ] = 10,
) -> SearchResults:
    """Search the Guardian's articles, or the Belgian sources' current headlines.

    The Belgian sources have no archive: only the headlines and teasers in their feeds right now
    are searched, so use Dutch words. Pass a Guardian result's id to get_article for the full text.
    """
    if from_date is not None and to_date is not None and from_date > to_date:
        raise ToolError("from_date must be on or before to_date.")
    with reporting_errors():
        try:
            search = SearchQuery(
                query=query,
                from_date=from_date,
                to_date=to_date,
                section=section,
                headline_only=headline_only,
                order_by=order_by,
                page=page,
                page_size=page_size,
            )
        except ValidationError as exc:
            raise ToolError(f"Invalid search: {exc.errors()[0]['msg']}") from exc
        results, failed = await _ask_each(ctx, source, lambda s: s.search(search))
    items = [h for r in results.values() for h in r.items]
    return SearchResults(
        query=search.query,
        total=sum(r.total for r in results.values()),
        page=page,
        pages=max(r.pages for r in results.values()),
        # Relevance can't be compared between sources, so those stay grouped by source.
        items=_newest_first(items) if order_by == "newest" else items,
        failed=failed,
    )


async def get_article(
    id: Annotated[  # noqa: A002 - the tool's public parameter name
        str,
        Field(description="Guardian article id from search_news or latest_headlines, or its URL."),
    ],
    ctx: Context[AppContext],
    max_words: Annotated[
        int | None,
        Field(ge=1, description="Return at most this many words. Leave out for the full text."),
    ] = None,
    start_word: Annotated[
        int, Field(ge=1, description="First word to return, to go on after a cut text.")
    ] = 1,
) -> Article:
    """Get the text of a Guardian article: all of it, or at most max_words words.

    If the text was cut, `cut` in the result says which part this is and how to get the rest.

    The Belgian sources only publish headlines and teasers; link to those instead.
    """
    with reporting_errors():
        article = await _sources(ctx)["guardian"].get_article(id)
        text, last, total = cut_words(article.body_text, start_word, max_words)
        if start_word > max(total, 1):
            raise InvalidInputError(f"start_word is {start_word}, but the text has {total} words.")
    if start_word == 1 and last == total:
        return article
    rest = (
        f"For the rest, call get_article again with start_word={last + 1}."
        if last < total
        else "This is the last part."
    )
    cut = f"Words {start_word} to {last} of {total}. {rest}"
    return article.model_copy(update={"body_text": text, "cut": cut})


async def latest_headlines(
    source: Annotated[
        OneOrMoreSources,
        Field(description="Source id, or a list of them to get several in one call."),
    ],
    ctx: Context[AppContext],
    section: Annotated[
        str | None,
        Field(
            description=(
                "Optional section. Guardian: a section id such as world. Belgian sources: "
                "a category in Dutch such as Binnenland or Economie."
            )
        ),
    ] = None,
    limit: Annotated[int, Field(ge=1, le=50, description="Number of headlines per source.")] = 10,
) -> HeadlineList:
    """Get the newest headlines from one or more sources, optionally from one section."""
    with reporting_errors():
        headlines, failed = await _ask_each(ctx, source, lambda s: s.latest(section, limit))
    return HeadlineList(
        sources=list(headlines),
        section=section,
        items=_newest_first(h for items in headlines.values() for h in items),
        failed=failed,
    )


async def list_sources(ctx: Context[AppContext]) -> SourceList:
    """List the news sources, what each supports, and the sections they use."""
    return SourceList(sources=[s.info for s in _sources(ctx).values()])


def create_server(settings: Settings) -> MCPServer[AppContext]:
    """Build the server. Its HTTP clients are closed when it shuts down, so run it once."""
    sources = build_sources(settings)
    sources_json = _SOURCE_LIST.dump_json([s.info for s in sources.values()], indent=2).decode()

    @asynccontextmanager
    async def lifespan(_server: MCPServer[AppContext]) -> AsyncGenerator[AppContext]:
        try:
            yield AppContext(sources=sources)
        finally:
            await asyncio.gather(*(s.aclose() for s in sources.values()))

    def sources_resource() -> str:
        """The news sources and their capabilities, as JSON."""
        return sources_json

    server = MCPServer(
        "news-mcp",
        version=__version__,
        instructions=INSTRUCTIONS,
        lifespan=lifespan,
        log_level=settings.log_level,
    )
    for tool in (search_news, get_article, latest_headlines, list_sources):
        server.tool(annotations=READ_ONLY)(tool)
    server.resource("news://sources", name="sources", mime_type="application/json")(
        sources_resource
    )
    return server


def main() -> None:
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        configure_logging("INFO")
        logger.error("cannot start: %s", exc)  # noqa: TRY400 - the message is the whole story
        sys.exit(2)

    configure_logging(settings.log_level)
    settings = with_stored_key(settings)
    if settings.guardian_api_key is None:
        logger.warning(
            "no Guardian API key; Guardian tools will report it when called. To enable them, %s",
            GUARDIAN_KEY_HELP,
        )
    logger.info("starting news-mcp", extra={"version": __version__})
    create_server(settings).run()
