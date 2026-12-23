"""Errors a tool can report back to the model.

Every adapter raises one of these instead of leaking httpx or parser exceptions.
The server turns them into MCP tool errors, so the message should tell the model
what went wrong and, where possible, what to do about it.
"""


class NewsError(Exception):
    """Base class for expected, reportable failures."""


class ConfigError(NewsError):
    """The server is missing configuration a tool needs, such as an API key."""


class CredentialStoreError(NewsError):
    """The operating system's credential store is missing or failed."""


class InvalidInputError(NewsError):
    """The tool arguments are valid on their own but not together, or not for this source."""


class NotFoundError(NewsError):
    pass


class UnsupportedOperationError(NewsError):
    pass


class RateLimitedError(NewsError):
    """The upstream kept answering 429 after the allowed retries."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class QuotaExhaustedError(NewsError):
    """The local daily request budget for a source is used up."""


class UpstreamUnavailableError(NewsError):
    """The upstream timed out, refused the connection or kept failing with 5xx."""


class UpstreamError(NewsError):
    """The upstream answered, but with something we cannot use."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status
