# Changelog

## 0.5.1 — 2026-12-04
- The "check a company before reaching out" next step now links Saroi's "Check a company is real" job
  (check-company-real) instead of company-traction, which answers whether it is growing.

## 0.5.0 — 2026-12-04
- Several people per company: `decider_role` (who signs), `champion_role` (who feels the problem and pushes for
  it) and `user_role` (who uses it). Lists that still have `contact_role` load as the decider.
- A buying `signal` per company ("hiring: Head of Growth job post (2026-10)", or "none seen"), sorted into kinds
  (funding, hiring, new leader, launch, public post, tool change, ads, review, growth, deadline, news).
- `current_solution`: what the company uses today for this job.
- Optional company details: country, founded, stage. No revenue: public pages rarely show it.
- Size can be an estimate: `size_evidence` starts with "stated:" or "estimate:" and says what it rests on
  (team page count, open jobs, locations, LinkedIn or Better Business Bureau profile).
- Claude Code searches by default; a Deep Research brief for ChatGPT, Gemini or Claude.ai is the option.
- New `enrich` step: for the groups the founder picks, a second look at up to 30 companies for people,
  signal and what they use today (`enrich --segments`, then `enrich --merge`). The first pass stays wide and fast.
- `check` reports how many fits name two or more people, have a signal and say what they use today, and flags each
  when low. Groups show who decides, who pushes for it, signals and what they use today.
- The hand-over leads with who to contact first: the fits with a recent signal.

## 0.4.2 — 2026-12-03
- Found in a stranger-style test run before going public.
- The brief now tells deep research how to return the CSV: as a file, or in parts of 50 with the header repeated, commas quoted, never cut short.
- SKILL.md has a sample follow-up message for when `check` refuses a list.
- `label` keeps the original list as `companies.before-label.csv` before writing segments into it.
- `spotcheck --name` only accepts the companies `--pick` chose; `--pick` without `--list` gives a clear error instead of a traceback.
- The run record now times the spot check (`stage --name spotchecked`) and the hand-off (`done`).
- A segment splits by size only when at most 25% of sizes are unknown (was 40%), so "unknown" no longer becomes its own group.
- `summary` prints whole numbers as whole numbers.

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
- `check` flags fits that use the homepage as evidence and rows that say they rest on a snippet (found on the first real list).
- The run is timed from before the first message.

## 0.2.0 — 2026-11-15
- Found in the first real run: grouping by industry / niche / size gave 0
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
