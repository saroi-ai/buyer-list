# buyer-list

A Claude Code skill that finds who could buy your idea, product or service.

**Start:** install it, open a new Claude Code session, type `/buyer-list`, and give it your idea.

- **First look in about 5 minutes:** rivals and what they charge, where buyers talk, one finding worth
  knowing now.
- **Deep research does the searching.** The skill writes a brief for Deep Research in ChatGPT, Claude or
  Gemini: 200+ real companies from at least four kinds of sources, each judged fit / maybe / no with a
  reason, a link, its size and who at the company buys.
- **It checks what comes back.** It refuses a short or padded list, duplicates, or a fit with no link,
  then opens 10 random fits itself to confirm them.
- **It groups the fits** by industry, niche and size, and answers the decision you named.
- **You keep the lead list** as a CSV.

Then `/buyer-panel` tests your offer on simulated buyers from those groups, and
[Saroi Jobs](https://www.saroi.ai/jobs?from=buyer-list) takes the next step per company: the buyer's work
email, whether a company is real and growing, or how a rival gets customers.

## Install

```bash
npx skills add saroi-ai/buyer-list
```

Needs Python 3.9+. Deep research needs a ChatGPT, Claude or Gemini account. Without one, the skill can search
itself, but that's heavy (about 1 million tokens for a 200-company list), so it asks you first.

## Quality across versions

Each run writes `buyer-list/run.json` on your machine: skill version, mode, timing, list quality,
spot-check result and your rating. Nothing is sent anywhere. `python3 scripts/buyerlist.py summary <run
folders>` compares runs by version.

## Tests

```bash
python3 tests/test_buyerlist.py
```
