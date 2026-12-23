# news-mcp

[![CI](https://github.com/OrfeoTerkuci/news-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/OrfeoTerkuci/news-mcp/actions/workflows/ci.yml)

An [MCP](https://modelcontextprotocol.io) server that gives an AI assistant access to news from
The Guardian and four Belgian news sites.

- **The Guardian** (English), through the [Open Platform](https://open-platform.theguardian.com/)
  API: search, latest articles per section, and full article text.
- **VRT NWS, De Standaard, Het Nieuwsblad and Gazet van Antwerpen** (Dutch), through their public
  RSS feeds: headlines, teasers, links and dates. The server does not fetch or scrape the
  articles themselves. Paywalled items are marked as such.

I built it to practise integration work against real upstreams: one adapter interface over a
rate-limited JSON API and plain RSS/Atom feeds, with retries, client-side rate limiting, caching,
clear errors and tests that never touch the network. See [Design notes](#design-notes).

## Quick start

You need [uv](https://docs.astral.sh/uv/). uvx downloads the server and runs it, with no clone
and no virtual environment to manage, and installs Python 3.13 if necessary:

```powershell
uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp
```

The server talks MCP over stdin and stdout, so on its own it just waits for a client. Register
it with your MCP client as shown below.

**No key needed to start.** Without a Guardian key, the server still runs, with the four
Belgian sources:
- `list_sources` shows the Guardian as unavailable and says why.
- `search_news` and `get_article` return an error that explains how to set the key.
- The server logs one warning at startup.

### Guardian API key

To enable the Guardian tools, get a free developer key:

1. Register at <https://open-platform.theguardian.com/access/> and choose **Developer**.
2. Store the key:

   ```powershell
   uvx --from git+https://github.com/orfeoterkuci/news-mcp news-mcp setup
   ```

   This asks for the key with hidden input, tests it with one Guardian call, and saves it only if
   that works. The key goes into the credential store of your operating system: Windows Credential
   Manager, macOS Keychain or the Linux Secret Service.
3. Restart your MCP client.

`setup --show` says whether a key is set and where it comes from, without showing it.
`setup --reset` removes the stored key.

The credential store keeps the key out of plain text config files. It doesn't hide the key from
other programs: anything that runs under your user account can still read it.

**Alternative: an environment variable.** Set `GUARDIAN_API_KEY` in the MCP server's environment,
for example on a machine without a credential store. If both are set, the stored key is used and
the variable is ignored. After `setup --reset`, the variable applies again.

A developer key allows up to 1 call per second and 500 calls per day, and is for non-commercial
use only. The Guardian lists some AI uses under its commercial terms, so check
[its terms](https://www.theguardian.com/open-platform/terms-and-conditions) for your use.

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
| `search_news` | `query`, `from_date`, `to_date` (YYYY-MM-DD), `section`, `page_size` (1–50, default 10) | Guardian articles matching the query, newest first, with the total number of matches. Only the Guardian can be searched. |
| `get_article` | `id`: a Guardian article id or URL | The full article text, with headline, byline, date and word count. Guardian only. |
| `latest_headlines` | `source` (`guardian`, `vrt`, `standaard`, `nieuwsblad`, `gva`), `section`, `limit` (1–50, default 10) | The newest items from one source, optionally from one section. |
| `list_sources` | none | Each source with its language, capabilities, availability, and the section names it uses. |

Section names differ per source:
- Guardian sections are lowercase ids such as `world`, `politics` or `technology`.
- The Belgian feeds use their own Dutch categories, such as `Binnenland`, `Economie en beurs` or
  a town name.

If a section isn't in the current feed, the error lists the sections that are, so the model can
try again.

All tools are read-only and return structured output. The resource `news://sources` holds the
same data as `list_sources`, as JSON.

## Example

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

**One adapter interface.** Every source implements `NewsSource` (`sources/base.py`), which
provides `latest`, `search`, `get_article` and an `info` description of what it supports. The
server routes by source id and doesn't know whether a source is an API or a feed. Adding a
source means writing one adapter and adding a config entry.

**Validation at the boundary.** Each adapter parses what its upstream sends into lenient
Pydantic wire models. These ignore unknown fields, so additions upstream don't break anything.
The adapter then converts them to strict output models: frozen, no extra fields, timezone-aware
dates, real URLs.
- A Guardian response that is missing a field becomes an "unexpected response shape" error
  rather than a `KeyError`.
- A feed item without a title, link or date is skipped and logged. The rest of the feed is still
  returned.

**Retries.** `UpstreamClient` (`upstream/client.py`) handles failed requests like this:
- It retries 429, 500, 502, 503 and 504 responses, and connection errors and timeouts. It makes
  up to three attempts with exponential backoff and full jitter: a random wait between 0 and
  `min(8 s, 0.5 s × 2ⁿ)`. The jitter keeps clients that failed together from retrying together.
- It follows a `Retry-After` header. If that asks for longer than the backoff cap, as a quota
  reset would, the client reports the wait time instead of holding the tool call open.
- It doesn't retry other 4xx responses, because a retry wouldn't change the outcome.
- The timeout is 10 s per request, with 5 s to connect.

**Rate limiting.** The Guardian client goes through a `RateLimiter` (`upstream/ratelimit.py`)
that matches the developer key:
- **Per second:** calls are spaced at least one second apart. Callers queue rather than fail.
- **Per day:** a budget of 500 calls per UTC day. When it runs out, calls fail at once with a
  clear message, because waiting would mean hours.
- **Retries:** every attempt, retries included, goes through the limiter, so a burst of
  failures can't push the client over the limit.
- **Restarts:** the count is kept in memory and restarts with the process. It's a safety net,
  not a copy of the Guardian's own counter.

**Caching.** `LoadingCache` (`upstream/cache.py`) gets TTL expiry and LRU eviction from
`cachetools`. It adds single flight: concurrent requests for the same missing key share one
upstream call. That matters when the upstream allows one call per second.
- Failed loads are not cached.
- The Belgian publishers no longer offer per-section feeds without a login, so each RSS source
  fetches its main feed once per TTL and filters by category locally.

**Errors.** Expected failures raise a `NewsError` subclass, such as a missing key, an unknown
section, a rate limit or an unavailable upstream. The server turns these into MCP tool errors
whose messages say what to do next, so the model can correct itself. Anything unexpected is
reported as a failed tool call and logged with its traceback, so a bad call never stops the
server.

**API key.** The credential store is read first and `GUARDIAN_API_KEY` second, so a new key from
`setup` takes effect even if an old one is still in a client's config. If the store is missing or
fails, the server falls back to the variable. The key is never logged or put in an error message.

**Logging.** Under stdio, stdout carries the protocol. The server therefore logs JSON lines to
stderr only, and Ruff's `T20` rule bans `print` outside the `setup` and `check` commands.
- Each upstream request is logged with its source, path, status, attempt and duration.
- Query strings are never logged, because they carry the API key. For the same reason, httpx's
  own request logging is turned down to warnings.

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

## Tool-use eval

The tests show that the tools work. The eval in `evals/` measures whether Claude uses them well:
does it pick the right tool, with the right arguments? It has 30 questions in Dutch and English
([`questions.toml`](evals/news/questions.toml)), each with the tool calls a correct run makes.

- **Running:** each question goes through `claude -p` three times, with only this checkout's
  server and no other tools, settings, memory or `CLAUDE.md`. Claude Code still adds the date, the
  operating system and the account's email address.
- **Data:** the server runs its real code on made-up upstream responses. Runs are repeatable, and
  they use no Guardian quota.
- **Grading:** plain code compares tool names and arguments. No model judges the answers.
- **Known gaps:** five questions need something the server can't do yet, such as asking for page
  two. They can't pass until it can, so they are scored separately.

### First score

23 December 2026, `claude-sonnet-5-6` at medium effort, Claude Code 2.1.357, server at `012ee3d`:

| Questions | Passed |
|---|---|
| Without the known gaps | **57 of 75 runs (76%)** |
| Known gaps | 0 of 15 |

No run ended in an error. What failed, outside the known gaps:

- **12 runs opened articles after a search that was enough by my expected calls**: all runs of
  `search-plain`, `search-dates`, `search-month-nl` and `headlines-and-search`. The searches
  themselves were right. My expectation is debatable here, because "what did the Guardian write
  about…" can be a reason to read. The made-up teasers, which only repeat the title, may also
  encourage it. In `search-dates`, Claude opened all 15 results each time.
- **4 runs searched the Guardian for something only De Standaard has**: all of `impossible-archive`
  and one of `impossible-full-text`. The answers did say that De Standaard's archive or full text
  isn't available.
- **2 runs of `nieuwsblad-gent`** fetched 50 headlines and picked out Gent, instead of asking for
  that section.

Every run is in the [full results](evals/news/results/2026-12-23-claude-sonnet-5-6-012ee3d.md).

### What it doesn't tell you

- **Whether the answer is right.** Only the calls are graded. For the "not possible" questions,
  that means it checks that Claude avoided tools that can't help, not that it honestly said so.
- **Whether a fix for a gap has the right shape.** The argument names in the gap questions, such as
  `page` and `order_by`, are guesses. They may need updating once the feature exists.
- **How it does on real news.** Every made-up search result matches the query, so there are no
  passing mentions to filter out. Claude also noticed in some answers that the data was made up.
- **Small differences.** With three runs per question, a change of a few points can be chance.

### Running it

You need [Claude Code](https://code.claude.com/docs), signed in. It uses your plan's limits: this
run took about 14% of a Pro plan's five-hour limit. It never runs in CI or as part of `pytest`.

```powershell
uv run python -m evals news --only vrt-latest --runs 1   # try one question
uv run python -m evals news --save                       # all of them, results in evals/news/results/
```

Timeouts, login problems and usage limits are reported as errors, not as wrong answers. To repeat
only those runs, add `--resume` with the path of the results' JSON file.

## Roadmap

These are not in the first version:
- Publishing to PyPI, so `uvx news-mcp` works without the git URL.
- A "brief me on topic X" prompt that combines search and headlines.
- Streamable HTTP transport, so the server can run remotely.
- Topic tracking: remember topics and report what's new since last time.
- More sources, such as French-language Belgian media (Le Soir, RTBF) and Belga.
- Conditional requests (`ETag` / `If-Modified-Since`) for feeds that support them.
- Searching across the cached RSS items.
- A persistent cache that survives restarts.

## Contributing

Maintained in my spare time; issues and PRs welcome, responses best-effort.
See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and checks, and [SECURITY.md](SECURITY.md) to
report a vulnerability.

## Licence

MIT. See [LICENSE](LICENSE). News content belongs to its publishers. This server only passes on
what their public API and feeds provide, with links back to the original articles.
