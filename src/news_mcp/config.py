"""Configuration: the upstreams' fixed details.

Everything a deployment might change comes from the environment; see Settings.
"""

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
