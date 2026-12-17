# Contributing

Thanks for taking a look. This is a small project maintained in spare time, so replies can take a
few days.

## Before you start

For anything larger than a small fix, open an issue first and describe what you want to change.
That saves you from writing a pull request that doesn't fit the project.

## Setup

You need [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.

```sh
git clone https://github.com/orfeoterkuci/news-mcp
cd news-mcp
uv sync
```

## Checks

CI runs these on every pull request. Run them locally before you push:

```sh
uv run pytest
uv run ruff check
uv run ruff format --check
uv run ty check --error-on-warning
```

The tests never call the network. Every HTTP request is mocked with respx and served from the
files in `tests/fixtures/`.

## Fixtures

The fixtures are recorded from the live upstreams with `scripts/record_fixtures.py`:

```sh
uv run python scripts/record_fixtures.py rss
uv run python scripts/record_fixtures.py guardian   # needs GUARDIAN_API_KEY
```

The script keeps the API key out of the files it writes. Check the diff before you commit anyway.
**Never commit an API key**, in a fixture, a config file, a test or a commit message. Pass it
through the `GUARDIAN_API_KEY` environment variable only.

## Pull requests

- Keep each pull request to one change, with tests where the behaviour changes.
- Write commit messages as a short imperative subject (`Add …`, `Fix …`), with a body explaining
  why when it isn't obvious.
- Pull requests are squash-merged once CI passes.
