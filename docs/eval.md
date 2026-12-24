# Tool-use eval

The tests show that the tools work. The eval in [`evals/`](../evals/) measures whether
Claude uses them well: does it pick the right tool, with the right arguments? It has 30 questions
in Dutch and English ([`questions.toml`](../evals/news/questions.toml)), each with the tool calls
a correct run makes.

- **Running:** each question goes through `claude -p` three times, with only this checkout's
  server and no other tools, settings, memory or `CLAUDE.md`. Claude Code still adds the date, the
  operating system and the account's email address.
- **Data:** the server runs its real code on made-up upstream responses. Runs are repeatable, and
  they use no Guardian quota.
- **Grading:** plain code compares tool names and arguments. No model judges the answers.
- **Known gaps:** five questions need something the server can't do yet, such as asking for page
  two. They can't pass until it can, so they are scored separately.

## First score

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

Every run is in the [full results](../evals/news/results/2026-12-23-claude-sonnet-5-6-012ee3d.md).

## Corrected questions

The rule for opening articles is now the same for every question about what the Guardian wrote on a
topic: **after the right search, Claude may open up to 5 articles**. Results only have a teaser, so
reading a few helps to answer. Five is half a default page of results; more than that is opening
whatever the search returned.

The saved calls of the first run, graded again with this rule, pass **66 of 75 (88%)** instead of
57. Claude was not run again ([regraded
results](../evals/news/results/2026-12-23-claude-sonnet-5-6-012ee3d-regraded.md)).

- `search-plain`, `search-month-nl` and `headlines-and-search` now pass: Claude opened one to three
  articles.
- `search-dates` still fails: it opened all 15.
- The other 6 failures stay. Searching the Guardian doesn't answer a question about De Standaard's
  archive or full text, and fetching 50 headlines to find Gent ignores the section made for it.

## What it doesn't tell you

- **Whether the answer is right.** Only the calls are graded. For the "not possible" questions,
  that means it checks that Claude avoided tools that can't help, not that it honestly said so.
- **Whether a fix for a gap has the right shape.** The argument names in the gap questions, such as
  `page` and `order_by`, are guesses. They may need updating once the feature exists.
- **How it does on real news.** Every made-up search result matches the query, so there are no
  passing mentions to filter out. Claude also noticed in some answers that the data was made up.
- **Small differences.** With three runs per question, a change of a few points can be chance.

## Running it

You need [Claude Code](https://code.claude.com/docs), signed in. It uses your plan's limits: this
run took about 14% of a Pro plan's five-hour limit. It never runs in CI or as part of `pytest`.

```powershell
uv run python -m evals news --only vrt-latest --runs 1   # try one question
uv run python -m evals news --save                       # all of them, results in evals/news/results/
```

Timeouts, login problems and usage limits are reported as errors, not as wrong answers. To repeat
only those runs, add `--resume` with the path of the results' JSON file.
