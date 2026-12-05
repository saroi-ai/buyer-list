# buyer-list

A Claude Code skill that finds who could buy your idea, product or service.

**Start:** install it, open a new Claude Code session, type `/buyer-list`, and give it your idea.

- **First look in about 5 minutes:** rivals and what they charge, where buyers talk, one finding worth
  knowing now.
- **It searches with your own Claude.** Sub-agents find 200+ real companies from at least four kinds of
  sources, each judged fit / maybe / no with a reason, a link and its size (stated or estimated, with what
  the estimate rests on). If you'd rather spend a ChatGPT, Gemini or Claude.ai account, it writes a Deep
  Research brief to paste there instead.
- **For the groups you pick, a second look:** who decides, who pushes for it and who uses it; the latest
  buying signal (hiring, funding, a new leader, a public post) with a date; and what they use today.
- **It checks what comes back.** It refuses a short or padded list, duplicates, or a fit with no link,
  then opens 10 random fits itself to confirm them.
- **It groups the fits** by industry, niche and size, and answers the decision you named, with the reason.
- **It says who to contact first**: the fits showing a buying signal right now.
- **You keep the lead list** as a CSV.

Then [`/buyer-panel`](https://github.com/saroi-ai/buyer-panel) tests your offer on simulated buyers from those groups, and
[Saroi Jobs](https://www.saroi.ai/jobs?from=buyer-list) takes the next step per company: the buyer's work
email, whether a company is real and growing, or how a rival gets customers.

## Example

Our own test: who would buy a one-off competitor report. Deep research returned 223 companies (129 fit), the
spot check confirmed the fits it could read, and the list grouped into 16 buyer groups. The top four:

| buyer group | companies | fit | who decides |
|---|---|---|---|
| Sales, GTM and marketing software | 27 | 21 | Head of Product Marketing or Growth |
| Dev tools and AI infrastructure | 29 | 20 | Head of Growth or VP Marketing |
| Fintech for businesses | 22 | 13 | Head of Marketing |
| B2B paid-media and growth agencies | 19 | 12 | Head of Paid Media |

## Install

```bash
npx skills add saroi-ai/buyer-list
```

Or without npm: `git clone https://github.com/saroi-ai/buyer-list ~/.claude/skills/buyer-list`

Needs Python 3.9+. Searching itself is heavy: about 1 million tokens for a 200-company list, plus about
400K for the second look at 30 companies. That's fine on a Max plan; on Pro it offers a 100-company list, or
a Deep Research brief for ChatGPT, Gemini or Claude.ai that costs your Claude Code session almost nothing.

## Quality across versions

Each run writes `buyer-list/run.json` on your machine: skill version, mode, timing, list quality,
spot-check result and your rating. Nothing is sent anywhere. From the skill's folder, `python3 scripts/buyerlist.py summary <run
folders>` compares runs by version.

## Tests

```bash
python3 tests/test_buyerlist.py
```
