"""The Guardian Open Platform adapter: search, latest by section, full article text."""

import json
import logging

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, HttpUrl, ValidationError
from pydantic.alias_generators import to_camel

from news_mcp.config import (
    GUARDIAN_ARTICLE_FIELDS,
    GUARDIAN_ARTICLE_ID,
    GUARDIAN_HOMEPAGE,
    GUARDIAN_HOSTS,
    GUARDIAN_KEY_HELP,
    GUARDIAN_KEY_URL,
    GUARDIAN_SEARCH_FIELDS,
    GUARDIAN_SECTIONS,
)
from news_mcp.errors import ConfigError, InvalidInputError, NotFoundError, UpstreamError
from news_mcp.models import (
    Article,
    Capabilities,
    Headline,
    SearchQuery,
    SearchResults,
    SourceInfo,
    SourceKind,
)
from news_mcp.text import html_to_text
from news_mcp.upstream.cache import LoadingCache
from news_mcp.upstream.client import UpstreamClient

logger = logging.getLogger(__name__)


class _WireModel(BaseModel):
    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, populate_by_name=True)


class GuardianFields(_WireModel):
    headline: str | None = None
    trail_text: str | None = None
    byline: str | None = None
    body_text: str | None = None
    wordcount: int | None = None  # sent as a string; Pydantic converts it


class GuardianContent(_WireModel):
    id: str
    type: str
    section_id: str | None = None
    section_name: str | None = None
    web_publication_date: AwareDatetime
    web_title: str
    web_url: HttpUrl
    fields: GuardianFields | None = None


class GuardianSearchResponse(_WireModel):
    status: str
    total: int
    current_page: int
    pages: int
    results: list[GuardianContent]


class GuardianItemResponse(_WireModel):
    status: str
    content: GuardianContent


class GuardianSearchEnvelope(_WireModel):
    response: GuardianSearchResponse


class GuardianItemEnvelope(_WireModel):
    response: GuardianItemResponse


class GuardianSource:
    """Constructed without a client when no API key is configured: the source is
    then listed as unavailable and every call explains how to get a key.
    """

    def __init__(
        self,
        client: UpstreamClient | None,
        *,
        search_ttl: float,
        article_ttl: float,
    ) -> None:
        self._client = client
        self._search_cache = LoadingCache[SearchResults](search_ttl, name="guardian-search")
        self._latest_cache = LoadingCache[tuple[Headline, ...]](search_ttl, name="guardian-latest")
        self._article_cache = LoadingCache[Article](article_ttl, name="guardian-article")
        self._info = SourceInfo(
            id="guardian",
            name="The Guardian",
            publisher="Guardian News & Media",
            language="en",
            kind=SourceKind.API,
            homepage=HttpUrl(GUARDIAN_HOMEPAGE),
            capabilities=Capabilities(search=True, full_text=True),
            available=client is not None,
            sections=GUARDIAN_SECTIONS,
            notes=(
                None
                if client
                else f"Needs a free API key ({GUARDIAN_KEY_URL}). To enable: {GUARDIAN_KEY_HELP}."
            ),
        )

    @property
    def info(self) -> SourceInfo:
        return self._info

    async def latest(self, section: str | None, limit: int) -> list[Headline]:
        params: dict[str, str | int] = {"order-by": "newest", "page-size": limit}
        if section is not None:
            params["section"] = section.strip().lower()

        async def load() -> tuple[Headline, ...]:
            results = await self._search(params)
            if section is not None and not results.results:
                raise NotFoundError(f"No Guardian section {section!r}. {self._info.sections}")
            return tuple(_headline(c) for c in results.results)

        return list(await self._latest_cache.get_or_load((section, limit), load))

    async def search(self, query: SearchQuery) -> SearchResults:
        params: dict[str, str | int] = {
            "q": query.query,
            "order-by": query.order_by,
            "page": query.page,
            "page-size": query.page_size,
        }
        if query.headline_only:
            params["query-fields"] = "headline"
        if query.from_date is not None:
            params["from-date"] = query.from_date.isoformat()
        if query.to_date is not None:
            params["to-date"] = query.to_date.isoformat()
        if query.section is not None:
            params["section"] = query.section.strip().lower()

        async def load() -> SearchResults:
            response = await self._search(params)
            return SearchResults(
                query=query.query,
                total=response.total,
                page=response.current_page,
                pages=response.pages,
                items=[_headline(c) for c in response.results],
            )

        return await self._search_cache.get_or_load(query, load)

    async def get_article(self, article_id: str) -> Article:
        content_id = normalise_article_id(article_id)

        async def load() -> Article:
            client = self._require_client()
            response = await client.get(
                f"/{content_id}", params={"show-fields": GUARDIAN_ARTICLE_FIELDS}
            )
            content = _parse(response, GuardianItemEnvelope).response.content
            fields = content.fields or GuardianFields()
            if fields.body_text is None:
                raise UpstreamError(
                    f"Guardian item {content.id!r} is a {content.type} without article text."
                )
            return Article(
                **_headline(content).model_dump(),
                body_text=fields.body_text,
                word_count=fields.wordcount,
            )

        return await self._article_cache.get_or_load(content_id, load)

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    async def _search(self, params: dict[str, str | int]) -> GuardianSearchResponse:
        client = self._require_client()
        response = await client.get(
            "/search", params={**params, "show-fields": GUARDIAN_SEARCH_FIELDS}
        )
        return _parse(response, GuardianSearchEnvelope).response

    def _require_client(self) -> UpstreamClient:
        if self._client is None:
            raise ConfigError(
                "The Guardian needs an API key. Get a free developer key at "
                f"{GUARDIAN_KEY_URL}, then {GUARDIAN_KEY_HELP}. Restart the server afterwards."
            )
        return self._client


def normalise_article_id(value: str) -> str:
    """Accept a Guardian content id or a theguardian.com article URL."""
    candidate = value.strip()
    if candidate.startswith(("http://", "https://")):
        url = httpx.URL(candidate)
        if url.host not in GUARDIAN_HOSTS:
            raise InvalidInputError(f"{value!r} is not a theguardian.com URL.")
        candidate = url.path
    candidate = candidate.strip("/")
    if not GUARDIAN_ARTICLE_ID.fullmatch(candidate):
        raise InvalidInputError(
            f"{value!r} is not a Guardian article id. Ids look like "
            "'world/2026/dec/15/some-headline'; use the id from search_news or "
            "latest_headlines, or the article URL."
        )
    return candidate


def _headline(content: GuardianContent) -> Headline:
    fields = content.fields or GuardianFields()
    return Headline(
        source="guardian",
        id=content.id,
        title=fields.headline or content.web_title,
        summary=html_to_text(fields.trail_text),
        url=content.web_url,
        published_at=content.web_publication_date,
        section=content.section_name,
        byline=fields.byline,
        paywalled=False,
    )


def _parse[M: BaseModel](response: httpx.Response, model: type[M]) -> M:
    status = response.status_code
    if status in (401, 403):
        raise ConfigError(
            "The Guardian rejected the API key. To replace it, run `news-mcp setup` in a "
            "terminal, or change GUARDIAN_API_KEY if no key is stored "
            f"(keys are issued at {GUARDIAN_KEY_URL})."
        )
    if status == 404:
        raise NotFoundError("The Guardian has no item with that id.")
    if status == 400:
        raise InvalidInputError(f"The Guardian rejected the request: {_error_message(response)}")
    if status != 200:
        raise UpstreamError(f"The Guardian returned HTTP {status}.", status)
    try:
        return model.model_validate_json(response.content)
    except ValidationError as exc:
        logger.warning(
            "unexpected guardian response",
            extra={"model": model.__name__, "errors": exc.errors(include_url=False)},
        )
        raise UpstreamError("The Guardian returned a response in an unexpected shape.") from exc


def _error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except json.JSONDecodeError:
        return "no details given"
    inner = body.get("response", body) if isinstance(body, dict) else {}
    message = inner.get("message") if isinstance(inner, dict) else None
    return str(message) if message else "no details given"
