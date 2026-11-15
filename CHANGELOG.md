# Changelog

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
