# Design notes

How the server is built, and why. Paths are relative to `src/news_mcp/`.

**One adapter interface.** Every source implements `NewsSource` (`sources/base.py`), which
provides `latest`, `search`, `get_article` and an `info` description of what it supports. The
server routes by source id and doesn't know whether a source is an API or a feed. Adding a
source means writing one adapter and adding a config entry.

**Several sources in one call.** `search_news` and `latest_headlines` take one source id or a list.
The server asks the sources at the same time.
- A source that fails is listed under `failed`, next to the others' results. The call is only an
  error if every source failed.
- `limit`, `page` and `page_size` count per source, so a busy source can't push out a quiet one.
- Newest-first results are merged. Relevance can't be compared between sources, so results sorted
  that way stay grouped by source.

**Searching the Belgian headlines.** The publishers offer no search, so `matching.py` searches the
headlines and teasers of the current feed, which is cached. There is no archive and no scraping.
- It reads the same syntax as the Guardian's search: `AND`, `OR`, `NOT`, brackets and phrases.
- Dutch joins words, so "staking" also finds "spoorstaking". Words of up to four letters only match
  whole words, or "Gent" would find "intelligentie".
- Sorted by relevance, a match in the headline counts double.

**Headline-only search.** The Guardian's search also matches passing mentions in the text.
`headline_only` avoids those, through the API's `query-fields` parameter.

**Long articles.** `get_article` returns the full text unless `max_words` is given, so nothing is
cut without asking. A cut text says which words it holds and which `start_word` gets the rest. The
cache keeps the full article, so the next part takes no Guardian call.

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
