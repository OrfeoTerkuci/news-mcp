"""Record test fixtures from the live upstreams.

    uv run python scripts/record_fixtures.py rss
    uv run python scripts/record_fixtures.py guardian   # needs GUARDIAN_API_KEY

RSS feeds are trimmed to the first few items, to keep the repository small and
to copy as little of the publishers' content as possible. Guardian responses are
trimmed the same way and article bodies are cut short. The API key is sent as a
query parameter only and never written to disk.
"""

import json
import os
import re
import sys
from pathlib import Path

import httpx

from news_mcp.config import DEFAULT_FEEDS

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
KEEP_ITEMS = 5
BODY_CHARS = 600
GUARDIAN = "https://content.guardianapis.com"
HEADERS = {"User-Agent": "news-mcp fixture recorder"}


def trim_feed(xml: str, keep: int) -> str:
    """Keep the feed header and the first ``keep`` items or entries."""
    tag = "entry" if "<entry" in xml else "item"
    items = list(re.finditer(rf"<{tag}[\s>].*?</{tag}>", xml, flags=re.DOTALL))
    if len(items) <= keep:
        return xml
    head = xml[: items[0].start()]
    tail = xml[items[-1].end() :]
    body = "\n".join(m.group(0) for m in items[:keep])
    return f"{head}{body}{tail}"


def record_rss(client: httpx.Client) -> None:
    out = FIXTURES / "rss"
    out.mkdir(parents=True, exist_ok=True)
    for feed in DEFAULT_FEEDS:
        response = client.get(feed.url)
        response.raise_for_status()
        path = out / f"{feed.id}.xml"
        path.write_text(trim_feed(response.text, KEEP_ITEMS), encoding="utf-8", newline="\n")
        print(f"wrote {path.relative_to(FIXTURES.parent.parent)}")


def record_guardian(client: httpx.Client, api_key: str) -> None:
    out = FIXTURES / "guardian"
    out.mkdir(parents=True, exist_ok=True)

    def get(path: str, **params: str | int) -> httpx.Response:
        return client.get(f"{GUARDIAN}/{path}", params={**params, "api-key": api_key})

    search = get(
        "search", q="belgium", **{"page-size": 3, "show-fields": "trailText,byline"}
    ).json()
    write_json(out / "search.json", search)

    first_id = search["response"]["results"][0]["id"]
    item = get(first_id, **{"show-fields": "headline,trailText,byline,bodyText,wordcount"}).json()
    fields = item["response"]["content"]["fields"]
    fields["bodyText"] = fields["bodyText"][:BODY_CHARS]
    write_json(out / "item.json", item)

    missing = get("world/2001/jan/01/no-such-article-news-mcp")
    write_json(out / "not_found.json", missing.json())


def write_json(path: Path, data: object) -> None:
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {path.relative_to(FIXTURES.parent.parent)}")


def main(argv: list[str]) -> int:
    which = argv[1] if len(argv) > 1 else ""
    with httpx.Client(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        if which == "rss":
            record_rss(client)
        elif which == "guardian":
            api_key = os.environ.get("GUARDIAN_API_KEY", "")
            if not api_key:
                print("Set GUARDIAN_API_KEY first.", file=sys.stderr)
                return 2
            record_guardian(client, api_key)
        else:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
