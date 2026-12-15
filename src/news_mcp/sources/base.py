"""The interface every news source implements."""

from typing import Protocol

from news_mcp.models import Article, Headline, SearchQuery, SearchResults, SourceInfo


class NewsSource(Protocol):
    """A news upstream behind one uniform interface.

    The server routes tool calls by ``info.id`` and never needs to know whether
    it is talking to an API or a feed. Operations a source cannot do raise
    ``UnsupportedOperationError``; ``info.capabilities`` says which those are.
    """

    @property
    def info(self) -> SourceInfo: ...

    async def latest(self, section: str | None, limit: int) -> list[Headline]: ...

    async def search(self, query: SearchQuery) -> SearchResults: ...

    async def get_article(self, article_id: str) -> Article: ...

    async def aclose(self) -> None: ...
