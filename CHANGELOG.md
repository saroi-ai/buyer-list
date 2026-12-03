# Changelog

## 0.4.1 — 2026-12-03
- Next step points to Saroi Jobs (work email, company check, competitor report) instead of Saroi Demand.

## 0.4.0 — 2026-12-03
From a full self-search run (Saroi's competitor report, 223 companies, 10 of 10 spot-checked):
- Deep research is the clear default. Self-search now states its cost first (about 1M tokens with 8 searchers)
  and offers 4 searchers for a smaller list.
- Source kinds are counted from a fixed set (customer page, review site, directory, job post, forum or
  community, funding news, tool users, own site). Free-text labels had inflated the count to 37 kinds; it was 6.
- New optional `evidence_date` column. `check` flags evidence older than 12 months and lists that are mostly undated.
- The brief names size sources that need no login (team, careers, YC, job pages). Groups whose sizes are mostly
  unknown now say so instead of "mixed".
- Spot check takes `--ok unknown` for pages that couldn't be read (an unknown never counts as a failure) and picks
  5 spares, so 10 pages are actually read.

## 0.3.0 — 2026-11-15
- The brief and the self-search helpers must read each page; no title-only checks, no facts from search snippets.
- `check` flags fits that use the homepage as evidence and rows that say they rest on a snippet (the first real list: 52% homepage evidence, 5 snippet rows).
- The run is timed from before the first message.

## 0.2.0 — 2026-11-15
- Found in the first real run (Saroi Demand, 244 companies): grouping by industry / niche / size gave 0
  groups, because every niche was unique and 62% of sizes were unknown.
- Now: Claude labels each fit with one of 8-20 buyer segments (`label`), groups are by segment, and a
  segment is split by size only when most sizes are known.
- The spot-check pick is fixed per list and saved in run.json (it was random on every call).
- The brief asks deep research to reuse the same industry words.

## 0.1.0 — 2026-11-15
- First version. Deep research finds 200+ companies from a brief the skill writes; the skill checks the
  list, spot-checks 10 fits, groups by industry / niche / size, and hands the groups to buyer-panel.
- Two modes, recorded in `run.json`: `deep_research` (the founder runs the brief) and `self_search`
  (sub-agents search with web search).
- Run record per run: version, mode, stage times, list quality, spot-check result, founder rating.
  `summary` compares runs by version and mode.
