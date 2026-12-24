# news-mcp

[![CI](https://github.com/OrfeoTerkuci/news-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/OrfeoTerkuci/news-mcp/actions/workflows/ci.yml)

An [MCP](https://modelcontextprotocol.io) server that gives an AI assistant access to news from
The Guardian and four Belgian news sites.

- **The Guardian** (English), through the [Open Platform](https://open-platform.theguardian.com/)
  API: search, latest articles per section, and full article text.
- **VRT NWS, De Standaard, Het Nieuwsblad and Gazet van Antwerpen** (Dutch), through their public
  RSS feeds: current headlines, teasers, links and dates, which can be searched too. The server does not fetch or scrape the
  articles themselves. Paywalled items are marked as such.

I built it to practise integration work against real upstreams: one adapter interface over a
rate-limited JSON API and plain RSS/Atom feeds, with retries, client-side rate limiting, caching,
clear errors and tests that never touch the network. See the [design notes](docs/design-notes.md).

Whether Claude picks the right tool with the right arguments is measured. In the latest
[tool-use eval](#tool-use-eval), 80 of 90 runs passed (89%).

## Example questions

| You ask | Claude calls |
|---|---|
| "Wat is het laatste nieuws van VRT NWS?" | `latest_headlines(source="vrt")` |
| "Geef me de 5 nieuwste koppen van Het Nieuwsblad." | `latest_headlines(source="nieuwsblad", limit=5)` |
| "Vergelijk de laatste koppen van VRT NWS en De Standaard." | `latest_headlines(source=["vrt", "standaard"])` |
| "Zoek in de Belgische nieuwsbronnen naar koppen over de spoorstaking." | `search_news(query="staking OR spoorstaking OR …", source=["vrt", "standaard", "nieuwsblad", "gva"])` |
| "Search the Guardian for the exact phrase 'right to repair'." | `search_news(query='"right to repair"')` |
| "Search the Guardian for 'wind energy' and show me the second page of results, with 10 results per page." | `search_news(query='"wind energy"', page=2, page_size=10)` |
| "Find the most recent Guardian article about coral reefs, read it in full and summarise it." | `search_news`, then `get_article` |
| "Show me only the first 100 words of https://www.theguardian.com/…" | `get_article(id="https://www.theguardian.com/…", max_words=100)` |
| "Which sections can I ask for, for each of your news sources?" | `list_sources()` |

These come from the eval, and Claude chose these tools in all three runs of each. It sometimes adds
optional arguments, such as `page_size`, or searches a second time with other words.

## Quick start

You need [uv](https://docs.astral.sh/uv/). uvx downloads the server and runs it, with no clone
and no virtual environment to manage, and installs Python 3.13 if necessary:

```powershell
uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp
```

The server talks MCP over stdin and stdout, so on its own it just waits for a client. Register
it with your MCP client as shown below.

**No key needed to start.** Without a Guardian key, the server still runs, with the four Belgian
sources. The Guardian tools then return an error that explains how to set the key.

### Guardian API key

To enable the Guardian tools, get a free developer key:

1. Register at <https://open-platform.theguardian.com/access/> and choose **Developer**.
2. Store the key:

   ```powershell
   uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp setup
   ```

   This asks for the key with hidden input, tests it with one Guardian call, and saves it only if
   that works. The key goes into the credential store of your operating system. That keeps it out
   of plain text config files, but any program that runs under your user account can still read it.
3. Restart your MCP client.

A developer key allows up to 1 call per second and 500 calls per day, and is for non-commercial
use only. The Guardian lists some AI uses under its commercial terms, so check
[its terms](https://www.theguardian.com/open-platform/terms-and-conditions) for your use.

[More about the key](docs/guardian-key.md): showing or removing it, and using an environment
variable instead.

### Check that it works

```powershell
uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp check
```

This sends one live request to each source and prints one line per source. The exit code is 1 if a
source fails. A missing Guardian key is reported as "not configured" and doesn't count as a
failure.

## Using it from an MCP client

### Claude Desktop

Claude Desktop starts the server itself, as configured in `claude_desktop_config.json`. To
open that file, go to **Settings → Developer → Edit Config**. On Windows it is
`%APPDATA%\Claude\claude_desktop_config.json`. The Microsoft Store version keeps it under
`%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Roaming\Claude\`.

```json
{
  "mcpServers": {
    "news": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/orfeoterkuci/news-mcp", "news-mcp"]
    }
  }
}
```

Restart Claude Desktop afterwards. The server finds the key that `setup` stored. To use the
environment variable instead, add this next to `args`:

```json
"env": { "GUARDIAN_API_KEY": "your-key" }
```

If the server doesn't show up, Claude Desktop may not find `uvx` on its `PATH`. In that case,
use the full path as `command`; `where.exe uvx` prints it. The server's log is under
**Settings → Developer**.

### Claude Code

Register the server with one command:

```powershell
claude mcp add news -- uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp
```

To use the environment variable instead, add `-e GUARDIAN_API_KEY=your-key` before the `--`.

### From a local checkout

To run your own working copy instead, for development, point the client at it with `uv run`.
The rest of the configuration stays the same:

```json
"command": "uv",
"args": ["--directory", "C:\\path\\to\\news-mcp", "run", "news-mcp"]
```

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `search_news` | `query`, `source` (one or a list, default `guardian`), `from_date`, `to_date` (YYYY-MM-DD), `section`, `headline_only`, `order_by` (`newest` or `relevance`), `page`, `page_size` (1–50, default 10) | Matching Guardian articles, or matching items in the current Belgian feeds, with the total number of matches and pages. |
| `get_article` | `id` (a Guardian article id or URL), `max_words`, `start_word` | The article text, with headline, byline, date and word count. The full text by default; a cut text says how to get the rest. Guardian only. |
| `latest_headlines` | `source` (one or a list), `section`, `limit` (1–50, default 10) | The newest items from the sources, optionally from one section. |
| `list_sources` | none | Each source with its language, capabilities, availability, and the section names it uses. |

The source ids are `guardian`, `vrt`, `standaard`, `nieuwsblad` and `gva`. With several sources,
`limit` and `page_size` count per source. If one of them fails, the others' results still come back,
and `failed` says what went wrong.

Section names differ per source:
- Guardian sections are lowercase ids such as `world`, `politics` or `technology`.
- The Belgian feeds use their own Dutch categories, such as `Binnenland`, `Economie en beurs` or
  a town name.

If a section isn't in the current feed, the error lists the sections that are, so the model can
try again.

All tools are read-only and return structured output. The resource `news://sources` holds the
same data as `list_sources`, as JSON.

### Example

An illustrative, abridged exchange in Claude Desktop, using headlines from 15 December 2026:

> **You:** What's on the Belgian news this evening, and does the Guardian have anything on Belgium?
>
> *Claude calls `latest_headlines(source="vrt", limit=5)`, `latest_headlines(source="standaard",
> section="Binnenland", limit=5)` and `search_news(query="belgium", page_size=5)`.*
>
> **Claude:** VRT NWS leads with local news: Anzegem is moving all municipal services into one
> building, and Grimbergen has launched a campaign against aggression towards council staff.
> De Standaard's Binnenland section has the verdict in the Flor Bressers trial (subscriber
> article). In the Guardian, the most recent Belgium story is … *(with links to each article)*

## Tool-use eval

The tests show that the tools work. The eval measures whether Claude uses them well: does it pick
the right tool, with the right arguments? It asks 30 questions in Dutch and English, three times
each. The server runs its real code on made-up news, and plain code compares the tool calls with
the expected ones.

### Scores

Both runs use `claude-sonnet-5-6` at medium effort and Claude Code 2.1.357:

| Questions | 23 December 2026, regraded | 24 December 2026 |
|---|---|---|
| The 25 original ones | 66/75 (88%) | **65/75 (87%)** |
| 5 that need the new features | 0/15 | **15/15 (100%)** |

Between the runs, the server got paging, several sources per call, search in the Belgian headlines,
sorting by relevance and a length limit for articles. That fixed the five questions that needed
them. The others stayed about the same.

The first run originally scored 57 of 75 (76%). Some questions counted opening any article after a
search as wrong. They now allow up to five, and the same calls were graded again.

The 10 failures in the latest run: opening all 15 search results (3), searching the Guardian for De
Standaard's archive (3), searching for "Gent" instead of using the Gent section (3), and opening
articles when only the latest stories were asked for (1).

### What it doesn't tell you

- Whether the answer is right: only the tool calls are graded.
- How it does on real news: every made-up search result matches the query.
- Small differences: with three runs per question, a change of a few points can be chance.

[More about the eval](docs/eval.md): every kind of failure, all the limits and how to run it. Every
run is in the [full results](evals/news/results/2026-12-24-claude-sonnet-5-6-96902cb.md).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `GUARDIAN_API_KEY` | unset | Guardian Open Platform key. Ignored if `news-mcp setup` has stored a key. Without either, the Guardian tools are disabled. |
| `GUARDIAN_RATE_PER_SEC` | `1` | Client-side limit on Guardian calls per second. |
| `GUARDIAN_DAILY_LIMIT` | `500` | Guardian calls per UTC day before the server stops calling. |
| `NEWS_MCP_RSS_TTL` | `120` | Seconds to cache a fetched RSS feed. |
| `NEWS_MCP_SEARCH_TTL` | `300` | Seconds to cache Guardian search and latest results. |
| `NEWS_MCP_ARTICLE_TTL` | `3600` | Seconds to cache a Guardian article. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |

The server checks these at startup. An invalid value stops it with a message naming the
variable.

## Design notes

[Design notes](docs/design-notes.md) covers the adapter interface, calls to several sources,
searching the Belgian headlines, validation, retries, rate limiting, caching, errors, API key
handling and logging.

## Development

```powershell
git clone https://github.com/orfeoterkuci/news-mcp
cd news-mcp
uv sync
uv run pytest
uv run ruff check
uv run ruff format --check
uv run ty check --error-on-warning
```

The tests never call the network or open the real credential store. respx mocks every HTTP request,
and any request without a mock fails the test. The fixtures are real responses:
- **RSS fixtures** (`tests/fixtures/rss/`) are the feeds as of 15 December 2026, trimmed to five
  items each.
- **Guardian fixtures** (`tests/fixtures/guardian/`) were recorded on 17 December 2026: a search,
  an article with its body text shortened, and a not-found error. `empty_search.json` is the one
  hand-written file, since a search with no results is hard to record on purpose.

To record either kind again from the live upstreams:

```powershell
uv run python scripts/record_fixtures.py rss
uv run python scripts/record_fixtures.py guardian   # needs GUARDIAN_API_KEY
```

CI (GitHub Actions) runs the same checks on Ubuntu and Windows with Python 3.13, and on Ubuntu
with Python 3.14.

## Roadmap

These are not in the first version:
- Publishing to PyPI, so `uvx news-mcp` works without the git URL.
- A "brief me on topic X" prompt that combines search and headlines.
- Streamable HTTP transport, so the server can run remotely.
- Topic tracking: remember topics and report what's new since last time.
- More sources, such as French-language Belgian media (Le Soir, RTBF) and Belga.
- Conditional requests (`ETag` / `If-Modified-Since`) for feeds that support them.
- A persistent cache that survives restarts.

## Contributing

Maintained in my spare time; issues and PRs welcome, responses best-effort.
See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and checks, and [SECURITY.md](SECURITY.md) to
report a vulnerability.

## Licence

MIT. See [LICENSE](LICENSE). News content belongs to its publishers. This server only passes on
what their public API and feeds provide, with links back to the original articles.
