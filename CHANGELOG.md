# Changelog

## 0.1.0 — 2026-11-15
- First version. Deep research finds 200+ companies from a brief the skill writes; the skill checks the
  list, spot-checks 10 fits, groups by industry / niche / size, and hands the groups to buyer-panel.
- Two modes, recorded in `run.json`: `deep_research` (the founder runs the brief) and `self_search`
  (sub-agents search with web search).
- Run record per run: version, mode, stage times, list quality, spot-check result, founder rating.
  `summary` compares runs by version and mode.
