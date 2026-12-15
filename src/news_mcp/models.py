"""The data the tools return.

These models are strict (frozen, no extra fields, aware datetimes, real URLs).
Each adapter has its own lenient wire models for what its upstream sends and
converts to these, so anything that reaches a tool has been validated.
"""

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

type SourceId = Literal["guardian", "vrt", "standaard", "nieuwsblad", "gva"]

type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class OutputModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceKind(StrEnum):
    API = "api"
    RSS = "rss"


class Capabilities(OutputModel):
    search: bool = Field(description="Supports search_news.")
    full_text: bool = Field(description="Supports get_article with the full article text.")


class SourceInfo(OutputModel):
    id: SourceId
    name: str
    publisher: str
    language: str = Field(description="ISO 639-1 code of the content language.")
    kind: SourceKind
    homepage: HttpUrl
    capabilities: Capabilities
    available: bool = Field(description="False when the source needs configuration it lacks.")
    sections: str = Field(description="What to pass as `section`, with examples.")
    notes: str | None = None


class Headline(OutputModel):
    source: SourceId
    id: str | None = Field(
        default=None, description="Pass to get_article (Guardian only); None for RSS items."
    )
    title: Text
    summary: str | None = Field(default=None, description="Plain-text teaser, HTML removed.")
    url: HttpUrl
    published_at: AwareDatetime
    section: str | None = None
    byline: str | None = None
    paywalled: bool | None = Field(
        default=None, description="True if the article is for subscribers; None if unknown."
    )


class Article(Headline):
    body_text: str
    word_count: int | None = None


class SearchResults(OutputModel):
    query: str
    total: int = Field(description="Total matches upstream, not just this page.")
    page: int
    pages: int
    items: list[Headline]


class SearchQuery(OutputModel):
    """Validated search arguments, as passed to an adapter."""

    query: Text
    from_date: date | None = None
    to_date: date | None = None
    section: str | None = None
    page_size: Annotated[int, Field(ge=1, le=50)] = 10


class HeadlineList(OutputModel):
    source: SourceId
    section: str | None
    items: list[Headline]


class SourceList(OutputModel):
    sources: list[SourceInfo]
