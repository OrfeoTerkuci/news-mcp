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
- **New features:** five questions need something the first version of the server couldn't do, such
  as asking for page two. They are shown apart, so the other 25 can be compared between runs.

## Scores

All runs use `claude-sonnet-5-6` at medium effort, Claude Code 2.1.357, three runs per question. No
run ended in an error.

| | First run | First run, regraded | Second run |
|---|---|---|---|
| Date | 23 December 2026 | same calls | 24 December 2026 |
| Server | `012ee3d` | `012ee3d` | `96902cb` |
| Questions | original | corrected | corrected |
| The 25 original questions | 57/75 (76%) | 66/75 (88%) | **65/75 (87%)** |
| The 5 for new features | 0/15 | 0/15 | **15/15 (100%)** |
| All | 57/90 (63%) | 66/90 (73%) | **80/90 (89%)** |
| Every run | [results](../evals/news/results/2026-12-23-claude-sonnet-5-6-012ee3d.md) | [results](../evals/news/results/2026-12-23-claude-sonnet-5-6-012ee3d-regraded.md) | [results](../evals/news/results/2026-12-24-claude-sonnet-5-6-96902cb.md) |

Compare the second run with the regraded column: those two use the same rules. The rise from 57 to
66 comes from correcting the questions, not from a better server. The new features work, and the
other questions stayed about the same: one run fewer passed, which can be chance.

## Second run

What changed on the original questions, compared with the regraded first run:

- **`nieuwsblad-gent` got worse, from 1 of 3 to 0 of 3.** Claude now searches Het Nieuwsblad for
  "Gent" instead of asking for its Gent section. That found the right items here, but in a real
  feed it misses Gent news without "Gent" in the text. One run did both.
- **`guardian-technology` went from 3 to 2.** One run also opened three articles, for a question
  that only asks for the latest stories.
- **`impossible-full-text` went from 2 to 3.**
- **`search-dates` still fails all three runs**: Claude opened all 15 results each time.
- **`impossible-archive` still fails all three runs**, now with more calls: 4.0 per run instead of
  1.7. Claude first searches De Standaard's current headlines, which is fine, and then the Guardian.

The new arguments also save calls. Comparing two sources takes one call instead of two, and all
four Belgian sources one instead of four. The question about Belgium and Albania doesn't get
shorter: 4.3 calls per run, against 4.0. In two of its three runs Claude did use `headline_only`.

## First run

What failed, outside the five questions for new features:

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
- **How it does on real news.** Every made-up search result matches the query, so there are no
  passing mentions to filter out. The made-up Guardian also ignores `headline_only` and sorting by
  relevance, so the eval shows that Claude uses them, not that they find better articles. Claude also noticed in some answers that the data was made up.
- **Small differences.** With three runs per question, a change of a few points can be chance.

## Running it

You need [Claude Code](https://code.claude.com/docs), signed in. It uses your plan's limits: the
first run took about 14% of a Pro plan's five-hour limit. It never runs in CI or as part of `pytest`.

```powershell
uv run python -m evals news --only vrt-latest --runs 1   # try one question
uv run python -m evals news --save                       # all of them, results in evals/news/results/
```

After a change to the questions, `--regrade` with the path of a JSON file grades its saved calls
again, without running Claude.

Timeouts, login problems and usage limits are reported as errors, not as wrong answers. To repeat
only those runs, add `--resume` with the path of the results' JSON file.
