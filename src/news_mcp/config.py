"""Configuration: the upstreams' fixed details.

Everything a deployment might change comes from the environment; see Settings.
"""

import re
from dataclasses import dataclass

from news_mcp.models import SourceId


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
FEEDS: tuple[FeedConfig, ...] = (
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


GUARDIAN_BASE_URL = "https://content.guardianapis.com"
GUARDIAN_KEY_URL = "https://open-platform.theguardian.com/access/"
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
