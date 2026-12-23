"""Configuration: settings from the environment, and the upstreams' fixed details."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    ValidationError,
    field_validator,
)

from news_mcp import __version__
from news_mcp.errors import ConfigError
from news_mcp.models import SourceId

# Where `news-mcp setup` puts the Guardian key in the operating system's credential store.
KEYRING_SERVICE = "news-mcp"
KEYRING_USERNAME = "guardian-api-key"

USER_AGENT = f"news-mcp/{__version__} (+https://github.com/orfeoterkuci/news-mcp)"
HTTP_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


@dataclass(frozen=True, slots=True)
class FeedConfig:
    id: SourceId
    name: str
    publisher: str
    homepage: str
    url: str
    sections: str
    language: str = "nl"
    section_key: str | None = None
    """feedparser key holding the section; ``None`` means the first ``<category>``."""


# Checked on 15 Dec 2026. The Mediahuis per-section feeds (/rss/section/<id>)
# now need a login, so each source uses its main feed and filters locally.
DEFAULT_FEEDS: tuple[FeedConfig, ...] = (
    FeedConfig(
        id="vrt",
        name="VRT NWS",
        publisher="VRT",
        homepage="https://www.vrt.be/vrtnws/nl/",
        url="https://www.vrt.be/vrtnws/nl.rss.articles.xml",
        section_key="vrtns_nstag",
        sections=(
            "VRT NWS categories in Dutch, e.g. Binnenland, Buitenland, Politiek, Economie, "
            "Justitie, Samenleving, Sport."
        ),
    ),
    FeedConfig(
        id="standaard",
        name="De Standaard",
        publisher="Mediahuis",
        homepage="https://www.standaard.be/",
        url="https://www.standaard.be/rss/",
        sections=(
            "Categories in Dutch, e.g. Binnenland, Buitenland, Politiek, Economie en beurs, "
            "Cultuur en media, Opinie en columns, Sport, Voetbal."
        ),
    ),
    FeedConfig(
        id="nieuwsblad",
        name="Het Nieuwsblad",
        publisher="Mediahuis",
        homepage="https://www.nieuwsblad.be/",
        url="https://www.nieuwsblad.be/rss/",
        sections=(
            "Categories in Dutch, e.g. Binnenland, Buitenland, Politiek, Sport, Voetbal, "
            "Wielrennen, plus town names for regional news (Gent, Aalst, Hasselt...)."
        ),
    ),
    FeedConfig(
        id="gva",
        name="Gazet van Antwerpen",
        publisher="Mediahuis",
        homepage="https://www.gva.be/",
        url="https://www.gva.be/rss/",
        sections=(
            "Categories in Dutch, e.g. Binnenland, Buitenland, Antwerpen, Economie, "
            "Bedrijven, Sport, Voetbal, plus town names for regional news."
        ),
    ),
)


class Settings(BaseModel):
    """What a deployment can change, read from environment variables.

    Defaults match the Guardian developer key: 1 call per second, 500 per day.
    """

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    guardian_api_key: SecretStr | None = Field(default=None, alias="GUARDIAN_API_KEY")
    guardian_rate_per_sec: PositiveFloat = Field(default=1.0, alias="GUARDIAN_RATE_PER_SEC")
    guardian_daily_limit: PositiveInt = Field(default=500, alias="GUARDIAN_DAILY_LIMIT")
    rss_ttl: NonNegativeFloat = Field(default=120.0, alias="NEWS_MCP_RSS_TTL")
    search_ttl: NonNegativeFloat = Field(default=300.0, alias="NEWS_MCP_SEARCH_TTL")
    article_ttl: NonNegativeFloat = Field(default=3600.0, alias="NEWS_MCP_ARTICLE_TTL")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", alias="LOG_LEVEL"
    )
    feeds: tuple[FeedConfig, ...] = Field(default=DEFAULT_FEEDS, exclude=True)
    """Not read from the environment; tests and embedders can pass their own."""

    @field_validator("guardian_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        env_names = {f.alias for f in cls.model_fields.values() if f.alias is not None}
        try:
            return cls.model_validate({k: v for k, v in env.items() if k in env_names})
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in exc.errors()
            )
            raise ConfigError(f"Invalid configuration: {problems}") from exc


GUARDIAN_BASE_URL = "https://content.guardianapis.com"
GUARDIAN_KEY_URL = "https://open-platform.theguardian.com/access/"
GUARDIAN_KEY_HELP = (
    "run `news-mcp setup` in a terminal, or set GUARDIAN_API_KEY in the MCP server's environment"
)
GUARDIAN_HOMEPAGE = "https://www.theguardian.com/"
GUARDIAN_SECTIONS = (
    "Guardian section ids, lowercase, e.g. world, uk-news, us-news, politics, business, "
    "technology, environment, science, sport, football, culture, commentisfree."
)
GUARDIAN_HOSTS = frozenset({"www.theguardian.com", "theguardian.com"})
GUARDIAN_SEARCH_FIELDS = "trailText,byline"
GUARDIAN_ARTICLE_FIELDS = "headline,trailText,byline,bodyText,wordcount"

# Content ids are lowercase slugs joined by slashes, e.g. "world/2026/dec/15/some-headline".
# Checking this before a request also stops an id like "search" reaching another endpoint.
GUARDIAN_ARTICLE_ID = re.compile(r"[a-z0-9-]+(/[a-z0-9-]+)+")
