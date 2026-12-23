"""The news server of this checkout, answering from synthetic data.

The tools, descriptions, parsing and errors are the real ones; only HTTP is replaced. respx
rejects any request without a mock, so nothing reaches the publishers. ``create_server`` is
called directly, which skips the credential store: no Guardian key is read.
"""

import sys

import respx
from httpx import Request, Response

from evals.news import upstream
from news_mcp.config import DEFAULT_FEEDS, GUARDIAN_BASE_URL, Settings
from news_mcp.log import configure_logging
from news_mcp.server import create_server


def mock_upstreams(router: respx.MockRouter) -> None:
    for feed in DEFAULT_FEEDS:
        router.get(feed.url).respond(200, content=upstream.feed(feed.id))

    def guardian(request: Request) -> Response:
        return upstream.guardian(request.url.path, dict(request.url.params))

    router.get(url__startswith=GUARDIAN_BASE_URL).mock(side_effect=guardian)


def main() -> None:
    configure_logging("WARNING")
    settings = Settings(guardian_api_key="synthetic", guardian_rate_per_sec=1000)
    with respx.mock(assert_all_called=False) as router:
        mock_upstreams(router)
        create_server(settings).run()


if __name__ == "__main__":
    sys.exit(main())
