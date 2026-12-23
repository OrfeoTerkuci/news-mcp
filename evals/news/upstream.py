"""Synthetic upstream responses: every headline and article here is made up.

Dates count back from now, because "the latest headlines" from a week ago would look broken to
the model. None of the titles describe real events or name real people.
"""

import re
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from html import escape

from httpx import Response

from news_mcp.models import SourceId

GUARDIAN_MATCHES = 240

COMMON = {
    "Binnenland": [
        "Spoorstaking NMBS: één op de drie treinen rijdt niet",
        "Meer fietsers op gewestwegen dan vorig jaar",
    ],
    "Buitenland": [
        "Europese ministers praten over energieprijzen",
        "Overstromingen treffen kustregio in Zuid-Europa",
    ],
    "Politiek": [
        "Kamercommissie bespreekt begroting voor volgend jaar",
        "Partijen verdeeld over hervorming van de pensioenen",
    ],
    "Sport": ["Vol programma in het wintercircuit", "Volleybalploeg plaatst zich voor de finale"],
}
VOETBAL = {"Voetbal": ["Late gelijkmaker houdt titelstrijd open", "Bekerduels geloot"]}

SECTIONS: dict[SourceId, dict[str, list[str]]] = {
    "vrt": COMMON
    | {
        "Economie": ["Inflatie daalt licht", "Bouwsector verwacht voorzichtig herstel"],
        "Justitie": ["Rechtbank doet uitspraak in fraudezaak"],
        "Samenleving": ["Scholen zoeken extra leerkrachten"],
    },
    "standaard": COMMON
    | VOETBAL
    | {
        "Economie en beurs": ["Bel20 sluit hoger", "Chemiebedrijf investeert in nieuwe fabriek"],
        "Cultuur en media": ["Museum heropent na renovatie"],
        "Opinie en columns": ["Waarom traag nieuws goed nieuws is"],
    },
    "nieuwsblad": COMMON
    | VOETBAL
    | {
        "Wielrennen": ["Veldrit in de modder beslist in slotronde"],
        "Gent": ["Stad Gent vernieuwt drie pleinen", "Tramlijn in Gent tijdelijk ingekort"],
        "Aalst": ["Aalst bereidt zich voor op carnaval"],
        "Hasselt": ["Nieuw zwembad in Hasselt opent in het voorjaar"],
    },
    "gva": COMMON
    | VOETBAL
    | {
        "Antwerpen": ["Werken aan de Leien duren langer", "Haven van Antwerpen test stille kade"],
        "Economie": ["Winkelstraten rekenen op drukke solden"],
        "Bedrijven": ["Familiebedrijf uit de Kempen breidt uit"],
        "Mechelen": ["Mechelen opent nieuwe fietstunnel"],
    },
}


def feed(source: SourceId) -> bytes:
    """An RSS feed with every section interleaved, or an Atom feed for VRT, as in reality."""
    sections = SECTIONS[source]
    items = [
        (section, titles[rank])
        for rank in range(max(map(len, sections.values())))
        for section, titles in sections.items()
        if rank < len(titles)
    ]
    now = datetime.now(UTC)
    entries = [
        _entry(source, number, section, title, now - timedelta(minutes=20 * (number + 1)))
        for number, (section, title) in enumerate(items)
    ]
    if source == "vrt":
        return (
            '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:vrtns="http://base.vrt.be">'
            f"<title>VRT NWS</title>{''.join(entries)}</feed>"
        ).encode()
    return f'<rss version="2.0"><channel>{"".join(entries)}</channel></rss>'.encode()


def _entry(source: SourceId, number: int, section: str, title: str, when: datetime) -> str:
    title, section = escape(title), escape(section)
    if source == "vrt":
        return (
            f"<entry><title>{title}</title><published>{when.isoformat()}</published>"
            f"<summary>{title}.</summary><vrtns:nstag>{section}</vrtns:nstag>"
            f'<link rel="alternate" href="https://vrtnws.be/p.synthetic{number}"/></entry>'
        )
    host = {"standaard": "standaard", "nieuwsblad": "nieuwsblad", "gva": "gva"}[source]
    return (
        f"<item><title>{title}</title><category>{section}</category>"
        f"<pubDate>{format_datetime(when)}</pubDate><description>{title}.</description>"
        f"<link>https://www.{host}.be/synthetic/{number}</link></item>"
    )


def guardian(path: str, params: dict[str, str]) -> Response:
    if path == "/search":
        return _guardian_search(params)
    return _guardian_article(path.strip("/"))


def _guardian_search(params: dict[str, str]) -> Response:
    """Every query matches, with one article a day, inside the requested dates."""
    topic = " ".join(re.findall(r"\w+", re.sub(r"\b(AND|OR|NOT)\b", " ", params.get("q", "news"))))
    section = params.get("section", "world")
    size, page = int(params.get("page-size", 10)), int(params.get("page", 1))
    newest = min(_date(params.get("to-date")) or date.max, datetime.now(UTC).date())
    oldest = _date(params.get("from-date")) or date.min
    total = max(0, min(GUARDIAN_MATCHES, (newest - oldest).days + 1))
    first = (page - 1) * size
    results = [
        _content(
            f"{section}/{newest - timedelta(days=n):%Y/%b/%d}".lower() + f"/{_slug(topic)}-{n + 1}",
            f"{topic.capitalize()}: what we know so far, part {n + 1}",
            newest - timedelta(days=n),
        )
        for n in range(first, min(first + size, total))
    ]
    return _ok(total=total, currentPage=page, pages=max(1, -(-total // size)), results=results)


def _guardian_article(content_id: str) -> Response:
    title = content_id.rsplit("/", 1)[-1].replace("-", " ").capitalize()
    content = _content(content_id, title, _date_in(content_id))
    body = "\n".join(
        f"Paragraph {n} of a made-up article about: {title}. It stands in for the real text."
        for n in range(1, 41)
    )
    text = {"headline": title, "bodyText": body, "wordcount": len(body.split())}
    content["fields"] = {"trailText": f"{title}.", "byline": "Staff writer", **text}
    return _ok(content=content)


def _content(content_id: str, title: str, day: date) -> dict[str, object]:
    section = content_id.split("/")[0]
    return {
        "id": content_id,
        "type": "article",
        "sectionId": section,
        "sectionName": section.capitalize(),
        "webPublicationDate": f"{day}T06:00:00Z",
        "webTitle": title,
        "webUrl": f"https://www.theguardian.com/{content_id}",
        "fields": {"trailText": f"{title}.", "byline": "Staff writer"},
    }


def _ok(**response: object) -> Response:
    return Response(200, json={"response": {"status": "ok", **response}})


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value is not None else None


def _date_in(content_id: str) -> date:
    """The date in an id such as ``world/2026/dec/03/some-headline``, or today."""
    try:
        return datetime.strptime("/".join(content_id.split("/")[1:4]), "%Y/%b/%d").date()  # noqa: DTZ007
    except ValueError:
        return datetime.now(UTC).date()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "news"
