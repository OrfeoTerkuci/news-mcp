"""RSS/Atom feed adapter: headlines, teasers, links and dates. No article text."""

import logging
import math
from datetime import UTC, datetime
from typing import Any

import feedparser
from pydantic import AwareDatetime, BaseModel, ConfigDict, HttpUrl, ValidationError

from news_mcp.config import FeedConfig
from news_mcp.errors import NotFoundError, UnsupportedOperationError, UpstreamError
from news_mcp.matching import compile_query
from news_mcp.models import (
    Article,
    Capabilities,
    Headline,
    SearchQuery,
    SearchResults,
    SourceInfo,
    SourceKind,
    Text,
)
from news_mcp.text import html_to_text
from news_mcp.upstream.cache import LoadingCache
from news_mcp.upstream.client import UpstreamClient

logger = logging.getLogger(__name__)


class FeedEntry(BaseModel):
    """One feed item as parsed from feedparser's loose dict. Invalid items are skipped."""

    model_config = ConfigDict(extra="ignore")

    title: Text
    link: HttpUrl
    published: AwareDatetime
    summary: str | None = None
    section: str | None = None
    author: str | None = None
    premium: bool | None = None


class RssSource:
    """Publishers no longer offer per-section feeds without a login, so the whole
    feed is fetched once per cache period and filtered by category locally.
    """

    def __init__(self, config: FeedConfig, client: UpstreamClient, *, ttl: float) -> None:
        self._config = config
        self._client = client
        self._cache = LoadingCache[tuple[Headline, ...]](ttl, maxsize=1, name=config.id)
        self._info = SourceInfo(
            id=config.id,
            name=config.name,
            publisher=config.publisher,
            language=config.language,
            kind=SourceKind.RSS,
            homepage=HttpUrl(config.homepage),
            capabilities=Capabilities(search=True, full_text=False),
            available=True,
            sections=config.sections,
            notes=(
                "Headlines and teasers from the public RSS feed; links go to the publisher. "
                "Search covers only the items in the feed right now, not an archive."
            ),
        )

    @property
    def info(self) -> SourceInfo:
        return self._info

    async def latest(self, section: str | None, limit: int) -> list[Headline]:
        return (await self._items(section))[:limit]

    async def search(self, query: SearchQuery) -> SearchResults:
        """Search the items in the current feed: publishers offer no search of their own."""
        score = compile_query(query.query)
        scored = [
            (score(h.title, "" if query.headline_only else h.summary or ""), h)
            for h in await self._items(query.section)
            if (query.from_date is None or h.published_at.date() >= query.from_date)
            and (query.to_date is None or h.published_at.date() <= query.to_date)
        ]
        if query.order_by == "relevance":
            scored.sort(key=lambda pair: pair[0], reverse=True)  # stable: ties stay newest first
        matches = [h for points, h in scored if points > 0]
        start = (query.page - 1) * query.page_size
        return SearchResults(
            query=query.query,
            total=len(matches),
            page=query.page,
            pages=math.ceil(len(matches) / query.page_size),
            items=matches[start : start + query.page_size],
        )

    async def get_article(self, article_id: str) -> Article:  # noqa: ARG002 - protocol
        raise UnsupportedOperationError(
            f"{self._config.name} provides headlines and teasers only. "
            "Full article text is available for the Guardian."
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _items(self, section: str | None) -> list[Headline]:
        items = await self._cache.get_or_load("feed", self._fetch)
        if section is None:
            return list(items)
        wanted = section.strip().casefold()
        matching = [h for h in items if h.section is not None and h.section.casefold() == wanted]
        if not matching:
            present = sorted({h.section for h in items if h.section is not None})
            raise NotFoundError(
                f"No items in section {section!r} in the current {self._config.name} feed. "
                f"Sections in it right now: {', '.join(present) or 'none'}."
            )
        return matching

    async def _fetch(self) -> tuple[Headline, ...]:
        response = await self._client.get(self._config.url)
        if response.status_code != 200:
            raise UpstreamError(
                f"The {self._config.name} feed returned HTTP {response.status_code}.",
                response.status_code,
            )
        return parse_feed(response.content, self._config)


def parse_feed(content: bytes, config: FeedConfig) -> tuple[Headline, ...]:
    """Parse feed bytes into headlines, newest first, skipping invalid items."""
    parsed = feedparser.parse(content)
    entries: list[Any] = list(parsed.entries)
    if not entries:
        if parsed.bozo:
            raise UpstreamError(f"The {config.name} feed could not be parsed.")
        return ()

    headlines: list[Headline] = []
    skipped = 0
    for raw in entries:
        try:
            entry = FeedEntry.model_validate(_entry_fields(raw, config.section_key))
        except ValidationError as exc:
            skipped += 1
            logger.warning(
                "skipped invalid feed item",
                extra={"source": config.id, "errors": exc.error_count()},
            )
            continue
        headlines.append(
            Headline(
                source=config.id,
                title=entry.title,
                summary=html_to_text(entry.summary),
                url=entry.link,
                published_at=entry.published,
                section=entry.section,
                byline=entry.author,
                paywalled=entry.premium,
            )
        )

    if not headlines:
        raise UpstreamError(f"None of the {skipped} items in the {config.name} feed were usable.")
    headlines.sort(key=lambda h: h.published_at, reverse=True)
    return tuple(headlines)


def _entry_fields(raw: Any, section_key: str | None) -> dict[str, object]:
    """Pick the fields we use out of a feedparser entry. Validation happens after."""
    if section_key is not None:
        section = raw.get(section_key)
    else:
        tags = raw.get("tags") or []
        section = tags[0].get("term") if tags else None
    return {
        "title": raw.get("title"),
        "link": raw.get("link"),
        "published": _to_datetime(raw.get("published_parsed") or raw.get("updated_parsed")),
        "summary": raw.get("summary"),
        "section": section or None,
        "author": raw.get("author"),
        "premium": raw.get("premium"),
    }


def _to_datetime(value: Any) -> datetime | None:
    # feedparser normalises dates to a UTC struct_time.
    if value is None:
        return None
    return datetime(*value[:6], tzinfo=UTC)
