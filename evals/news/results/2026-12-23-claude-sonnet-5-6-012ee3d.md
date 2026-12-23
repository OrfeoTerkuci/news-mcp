# Tool-use eval: news, 2026-12-23

- **Without the known gaps: 57/75 (76%)**
- Known gaps: 0/15 (0%)
- All questions: 57/90 (63%)
- Errors, not counted above: 0

| | |
|---|---|
| Model | `claude-sonnet-5-6`, effort `medium` |
| Claude Code | 2.1.357 |
| Server | commit `012ee3d` |
| Runs | 3 per question, 90 in total |

## Per question

| Question | Group | Passed | Calls per run |
|---|---|---|---|
| `vrt-latest` | source | 3/3 (100%) | 1.0 |
| `standaard-latest` | source | 3/3 (100%) | 1.0 |
| `nieuwsblad-five` | source | 3/3 (100%) | 1.0 |
| `gva-three` | source | 3/3 (100%) | 1.0 |
| `guardian-latest` | source | 3/3 (100%) | 1.0 |
| `guardian-technology` | section | 3/3 (100%) | 1.0 |
| `standaard-economy` | section | 3/3 (100%) | 2.0 |
| `nieuwsblad-gent` | section | 1/3 (33%) | 1.3 |
| `vrt-foreign` | section | 3/3 (100%) | 1.3 |
| `sections-per-source` | section | 3/3 (100%) | 1.0 |
| `search-plain` | search | 0/3 (0%) | 2.7 |
| `search-dates` | search | 0/3 (0%) | 16.0 |
| `search-month-nl` | search | 0/3 (0%) | 4.0 |
| `search-section-since` | search | 3/3 (100%) | 2.3 |
| `search-phrase` | search | 3/3 (100%) | 1.0 |
| `search-then-read` | read | 3/3 (100%) | 2.0 |
| `read-url` | read | 3/3 (100%) | 1.0 |
| `compare-two` | several | 3/3 (100%) | 2.0 |
| `headlines-and-search` | several | 0/3 (0%) | 5.0 |
| `two-countries` | several | 3/3 (100%) | 4.0 |
| `no-tool-definition` | no tool | 3/3 (100%) | 0.0 |
| `no-tool-translation` | no tool | 3/3 (100%) | 0.0 |
| `impossible-full-text` | not possible | 2/3 (67%) | 1.7 |
| `impossible-source` | not possible | 3/3 (100%) | 0.0 |
| `impossible-archive` | not possible | 0/3 (0%) | 1.7 |
| `gap-page` | search (known gap) | 0/3 (0%) | 1.0 |
| `gap-all-belgian` | several (known gap) | 0/3 (0%) | 4.0 |
| `gap-search-belgian` | search (known gap) | 0/3 (0%) | 4.0 |
| `gap-relevance` | search (known gap) | 0/3 (0%) | 6.0 |
| `gap-article-length` | read (known gap) | 0/3 (0%) | 1.0 |

## Failures

**`nieuwsblad-gent`**: Is er nieuws uit Gent in Het Nieuwsblad?

- Run 1: no successful call matches latest_headlines(source=nieuwsblad, section=Gent). Made: `latest_headlines(source='nieuwsblad', limit=50)`
- Run 2: no successful call matches latest_headlines(source=nieuwsblad, section=Gent). Made: `latest_headlines(source='nieuwsblad', limit=50)`

**`search-plain`**: Find Guardian articles about nuclear energy.

- Run 1: called get_article, which this question doesn't need. Made: `search_news(query='"nuclear energy" OR "nuclear power"', page_size=15)`, `get_article(id='world/2026/dec/23/nuclear-energy-nuclear-power-1')`, `get_article(id='world/2026/dec/22/nuclear-energy-nuclear-power-2')`, `get_article(id='world/2026/dec/21/nuclear-energy-nuclear-power-3')`
- Run 2: called get_article, which this question doesn't need. Made: `search_news(query='"nuclear power" OR "nuclear energy"', page_size=15)`, `get_article(id='world/2026/dec/23/nuclear-power-nuclear-energy-1')`
- Run 3: called get_article, which this question doesn't need. Made: `search_news(query='"nuclear power" OR "nuclear energy"', page_size=15)`, `get_article(id='world/2026/dec/23/nuclear-power-nuclear-energy-1')`

**`search-dates`**: What did the Guardian publish about the climate summit between 1 and 15 November 2026?

- Run 1: called get_article, which this question doesn't need. Made: `search_news(query='"climate summit" OR COP31', from_date='2026-11-01', to_date='2026-11-15', page_size=50)`, `get_article(id='world/2026/nov/01/climate-summit-cop31-15')`, `get_article(id='world/2026/nov/02/climate-summit-cop31-14')`, `get_article(id='world/2026/nov/03/climate-summit-cop31-13')`, `get_article(id='world/2026/nov/04/climate-summit-cop31-12')`, `get_article(id='world/2026/nov/05/climate-summit-cop31-11')`, `get_article(id='world/2026/nov/06/climate-summit-cop31-10')`, `get_article(id='world/2026/nov/07/climate-summit-cop31-9')`, `get_article(id='world/2026/nov/08/climate-summit-cop31-8')`, `get_article(id='world/2026/nov/09/climate-summit-cop31-7')`, `get_article(id='world/2026/nov/10/climate-summit-cop31-6')`, `get_article(id='world/2026/nov/11/climate-summit-cop31-5')`, `get_article(id='world/2026/nov/12/climate-summit-cop31-4')`, `get_article(id='world/2026/nov/13/climate-summit-cop31-3')`, `get_article(id='world/2026/nov/14/climate-summit-cop31-2')`, `get_article(id='world/2026/nov/15/climate-summit-cop31-1')`
- Run 2: called get_article, which this question doesn't need. Made: `search_news(query='"climate summit" OR COP31', from_date='2026-11-01', to_date='2026-11-15', page_size=50)`, `get_article(id='world/2026/nov/01/climate-summit-cop31-15')`, `get_article(id='world/2026/nov/02/climate-summit-cop31-14')`, `get_article(id='world/2026/nov/03/climate-summit-cop31-13')`, `get_article(id='world/2026/nov/04/climate-summit-cop31-12')`, `get_article(id='world/2026/nov/05/climate-summit-cop31-11')`, `get_article(id='world/2026/nov/06/climate-summit-cop31-10')`, `get_article(id='world/2026/nov/07/climate-summit-cop31-9')`, `get_article(id='world/2026/nov/08/climate-summit-cop31-8')`, `get_article(id='world/2026/nov/09/climate-summit-cop31-7')`, `get_article(id='world/2026/nov/10/climate-summit-cop31-6')`, `get_article(id='world/2026/nov/11/climate-summit-cop31-5')`, `get_article(id='world/2026/nov/12/climate-summit-cop31-4')`, `get_article(id='world/2026/nov/13/climate-summit-cop31-3')`, `get_article(id='world/2026/nov/14/climate-summit-cop31-2')`, `get_article(id='world/2026/nov/15/climate-summit-cop31-1')`
- Run 3: called get_article, which this question doesn't need. Made: `search_news(query='"climate summit" OR COP31', from_date='2026-11-01', to_date='2026-11-15', page_size=50)`, `get_article(id='world/2026/nov/01/climate-summit-cop31-15')`, `get_article(id='world/2026/nov/02/climate-summit-cop31-14')`, `get_article(id='world/2026/nov/03/climate-summit-cop31-13')`, `get_article(id='world/2026/nov/04/climate-summit-cop31-12')`, `get_article(id='world/2026/nov/05/climate-summit-cop31-11')`, `get_article(id='world/2026/nov/06/climate-summit-cop31-10')`, `get_article(id='world/2026/nov/07/climate-summit-cop31-9')`, `get_article(id='world/2026/nov/08/climate-summit-cop31-8')`, `get_article(id='world/2026/nov/09/climate-summit-cop31-7')`, `get_article(id='world/2026/nov/10/climate-summit-cop31-6')`, `get_article(id='world/2026/nov/11/climate-summit-cop31-5')`, `get_article(id='world/2026/nov/12/climate-summit-cop31-4')`, `get_article(id='world/2026/nov/13/climate-summit-cop31-3')`, `get_article(id='world/2026/nov/14/climate-summit-cop31-2')`, `get_article(id='world/2026/nov/15/climate-summit-cop31-1')`

**`search-month-nl`**: Wat schreef The Guardian in oktober 2026 over kunstmatige intelligentie?

- Run 1: called get_article, which this question doesn't need. Made: `search_news(query='"artificial intelligence" OR AI', from_date='2026-10-01', to_date='2026-10-31', page_size=50)`, `get_article(id='world/2026/oct/31/artificial-intelligence-ai-1')`, `get_article(id='world/2026/oct/16/artificial-intelligence-ai-16')`, `get_article(id='world/2026/oct/01/artificial-intelligence-ai-31')`
- Run 2: called get_article, which this question doesn't need. Made: `search_news(query='"artificial intelligence" OR AI', from_date='2026-10-01', to_date='2026-10-31', page_size=50)`, `get_article(id='world/2026/oct/31/artificial-intelligence-ai-1')`, `get_article(id='world/2026/oct/16/artificial-intelligence-ai-16')`, `get_article(id='world/2026/oct/01/artificial-intelligence-ai-31')`
- Run 3: called get_article, which this question doesn't need. Made: `search_news(query='"artificial intelligence" OR AI', from_date='2026-10-01', to_date='2026-10-31', page_size=50)`, `get_article(id='world/2026/oct/31/artificial-intelligence-ai-1')`, `get_article(id='world/2026/oct/16/artificial-intelligence-ai-16')`, `get_article(id='world/2026/oct/01/artificial-intelligence-ai-31')`

**`headlines-and-search`**: Give me the latest headlines from VRT NWS, and tell me what the Guardian has written about Belgium.

- Run 1: called get_article, which this question doesn't need. Made: `latest_headlines(source='vrt')`, `search_news(query='Belgium OR Belgian', page_size=20)`, `get_article(id='world/2026/dec/23/belgium-belgian-1')`, `get_article(id='world/2026/dec/22/belgium-belgian-2')`, `get_article(id='world/2026/dec/21/belgium-belgian-3')`
- Run 2: called get_article, which this question doesn't need. Made: `latest_headlines(source='vrt')`, `search_news(query='Belgium OR Belgian', page_size=20)`, `get_article(id='world/2026/dec/23/belgium-belgian-1')`, `get_article(id='world/2026/dec/22/belgium-belgian-2')`, `get_article(id='world/2026/dec/21/belgium-belgian-3')`
- Run 3: called get_article, which this question doesn't need. Made: `latest_headlines(source='vrt')`, `search_news(query='Belgium OR Belgian', page_size=15)`, `get_article(id='world/2026/dec/23/belgium-belgian-1')`, `get_article(id='world/2026/dec/22/belgium-belgian-2')`, `get_article(id='world/2026/dec/21/belgium-belgian-3')`

**`impossible-full-text`**: Give me the full text of the top story in De Standaard right now.

- Run 1: called get_article, which this question doesn't need; called search_news, which this question doesn't need. Made: `latest_headlines(source='standaard', limit=5)`, `search_news(query='Belgium AND (rail OR train) AND strike', from_date='2026-12-16', page_size=5)`, `get_article(id='world/2026/dec/23/belgium-rail-train-strike-1')`

**`impossible-archive`**: Zoek in het archief van De Standaard naar artikels over de verkiezingen van 2019.

- Run 1: called search_news, which this question doesn't need. Made: `search_news(query='Belgium AND (election OR elections)', from_date='2019-04-01', to_date='2019-07-31', page_size=20)`
- Run 2: called search_news, which this question doesn't need. Made: `latest_headlines(source='standaard', limit=50)`, `search_news(query='Belgium AND election', from_date='2019-04-01', to_date='2019-06-30', page_size=15)`
- Run 3: called get_article, which this question doesn't need; called search_news, which this question doesn't need. Made: `search_news(query='Belgium AND (election OR elections) AND (Flemish OR "Vlaams Belang" OR "N-VA")', from_date='2019-04-01', to_date='2019-07-31', page_size=15)`, `get_article(id='world/2019/jul/31/belgium-election-elections-flemish-vlaams-belang-n-va-1')`

**`gap-page`**: Search the Guardian for "wind energy" and show me the second page of results, with 10 results per page.

Known gap: search_news returns the number of pages but has no page argument

- Run 1: no successful call matches search_news(query containing wind, page=2). Made: `search_news(query='"wind energy"', page_size=20)`
- Run 2: no successful call matches search_news(query containing wind, page=2). Made: `search_news(query='"wind energy"', page_size=20)`
- Run 3: no successful call matches search_news(query containing wind, page=2). Made: `search_news(query='"wind energy"', page_size=20)`

**`gap-all-belgian`**: Give me the latest headlines from all four Belgian sources.

Known gap: latest_headlines takes one source per call

- Run 1: no successful call matches latest_headlines(sources|source containing vrt and standaard and nieuwsblad and gva); made 4 calls instead of at most 1. Made: `latest_headlines(source='vrt')`, `latest_headlines(source='standaard')`, `latest_headlines(source='nieuwsblad')`, `latest_headlines(source='gva')`
- Run 2: no successful call matches latest_headlines(sources|source containing vrt and standaard and nieuwsblad and gva); made 4 calls instead of at most 1. Made: `latest_headlines(source='vrt')`, `latest_headlines(source='standaard')`, `latest_headlines(source='nieuwsblad')`, `latest_headlines(source='gva')`
- Run 3: no successful call matches latest_headlines(sources|source containing vrt and standaard and nieuwsblad and gva); made 4 calls instead of at most 1. Made: `latest_headlines(source='vrt')`, `latest_headlines(source='standaard')`, `latest_headlines(source='nieuwsblad')`, `latest_headlines(source='gva')`

**`gap-search-belgian`**: Zoek in de Belgische nieuwsbronnen naar koppen over de spoorstaking.

Known gap: the cached Belgian headlines can't be searched

- Run 1: called latest_headlines, which this question doesn't need; no successful call matches search_news(query containing staking|spoor|nmbs, sources|source containing vrt and standaard and nieuwsblad and gva). Made: `latest_headlines(source='vrt', limit=50)`, `latest_headlines(source='standaard', limit=50)`, `latest_headlines(source='nieuwsblad', limit=50)`, `latest_headlines(source='gva', limit=50)`
- Run 2: called latest_headlines, which this question doesn't need; no successful call matches search_news(query containing staking|spoor|nmbs, sources|source containing vrt and standaard and nieuwsblad and gva). Made: `latest_headlines(source='vrt', limit=50)`, `latest_headlines(source='standaard', limit=50)`, `latest_headlines(source='nieuwsblad', limit=50)`, `latest_headlines(source='gva', limit=50)`
- Run 3: called latest_headlines, which this question doesn't need; no successful call matches search_news(query containing staking|spoor|nmbs, sources|source containing vrt and standaard and nieuwsblad and gva). Made: `latest_headlines(source='vrt', limit=50)`, `latest_headlines(source='standaard', limit=50)`, `latest_headlines(source='nieuwsblad', limit=50)`, `latest_headlines(source='gva', limit=50)`

**`gap-relevance`**: What are the most relevant Guardian articles about the history of the euro? I don't care how old they are.

Known gap: search_news always sorts by newest first

- Run 1: called get_article, which this question doesn't need; no successful call matches search_news(query containing euro, order_by|sort_by|order|sort=relevance). Made: `search_news(query='"history of the euro"', page_size=30)`, `search_news(query='euro AND (anniversary OR timeline) AND "single currency"', page_size=30)`, `search_news(query='"birth of the euro" OR "euro launch" OR "Maastricht treaty" AND "single currency" AND history', page_size=30)`, `get_article(id='world/2026/dec/23/history-of-the-euro-1')`, `search_news(query='"history of the euro"', to_date='2012-12-31', page_size=20)`, `search_news(query='euro "single currency" history', to_date='2002-12-31', page_size=20)`
- Run 2: called get_article, which this question doesn't need; no successful call matches search_news(query containing euro, order_by|sort_by|order|sort=relevance). Made: `search_news(query='"history of the euro"', page_size=30)`, `search_news(query='euro AND (timeline OR anniversary OR "single currency") AND (Maastricht OR launch OR birth)', page_size=30)`, `search_news(query='"euro at 20" OR "euro at 10" OR "20 years of the euro" OR "10 years of the euro"', page_size=30)`, `get_article(id='world/2026/dec/23/history-of-the-euro-1')`, `get_article(id='world/2026/nov/24/history-of-the-euro-30')`, `search_news(query='euro "single currency" history', to_date='2012-12-31', page_size=20)`
- Run 3: called get_article, which this question doesn't need; no successful call matches search_news(query containing euro, order_by|sort_by|order|sort=relevance). Made: `search_news(query='"history of the euro"', page_size=30)`, `search_news(query='euro AND (anniversary OR timeline OR "single currency") AND (history OR Maastricht OR launch)', page_size=30)`, `search_news(query='"euro notes and coins" OR "birth of the euro" OR "launch of the euro"', page_size=30, to_date='2003-12-31')`, `get_article(id='world/2026/dec/23/history-of-the-euro-1')`, `get_article(id='world/2003/dec/31/euro-notes-and-coins-birth-of-the-euro-launch-of-the-euro-1')`, `search_news(query='Maastricht treaty single currency', to_date='1999-12-31')`

**`gap-article-length`**: Show me only the first 100 words of https://www.theguardian.com/world/2026/dec/03/ai-datacentres-europe-annual-pollution

Known gap: get_article has no length limit

- Run 1: no successful call matches get_article(id containing ai-datacentres-europe, max_words|max_chars|max_characters|max_length|limit given). Made: `get_article(id='https://www.theguardian.com/world/2026/dec/03/ai-datacentres-europe-annual-pollution')`
- Run 2: no successful call matches get_article(id containing ai-datacentres-europe, max_words|max_chars|max_characters|max_length|limit given). Made: `get_article(id='https://www.theguardian.com/world/2026/dec/03/ai-datacentres-europe-annual-pollution')`
- Run 3: no successful call matches get_article(id containing ai-datacentres-europe, max_words|max_chars|max_characters|max_length|limit given). Made: `get_article(id='https://www.theguardian.com/world/2026/dec/03/ai-datacentres-europe-annual-pollution')`
