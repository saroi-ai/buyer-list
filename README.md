# buyer-list

A free Claude Code skill that finds who could buy your idea, product or service, and who to contact first.

**Start:** install it, open a new Claude Code session, type `/buyer-list`, and describe your idea.

## How it works

1. **You describe your idea** in a sentence or two: what it is, who you think it's for, and what you want to
   decide (for example, who to email first).
2. **It looks at your competitors** and what they charge. About 5 minutes.
3. **It finds about 200 companies** that could buy it, searching rivals' customer pages, job posts,
   directories and forums.
4. **It judges each company** fit, maybe or no, with a reason and a link to the page that shows it.
5. **It double-checks 10 at random** by opening their websites, so the list isn't made up.
6. **It sorts them into groups**, like "marketing agencies" or "software companies", with size.
7. **You pick the groups you can reach.**
8. **It digs deeper on the best companies in those groups:** who decides, who would push for it, whether
   something happened recently that makes them likely to buy (new funding, a new hire, a launch), and what
   they use today.
9. **It tells you who to email first and why.** You keep the full list as a CSV.

Step 3 runs on your own Claude. If you'd rather use ChatGPT, Gemini or Claude.ai Deep Research, it writes
the search instructions for you to paste there instead.

## What you get

- In the chat: each step as it happens, then the answer and who to email first.
- `buyer-list/companies.csv`: the lead list. One row per company: fit, reason, link, size, who decides, who
  pushes for it, who uses it, the latest buying signal with its date, and what they use today.
- `buyer-list/check.md` and `buyer-list/clusters.md`: the list check and the groups, as text tables.

## Example

Our own test: who would buy a one-off competitor report. It found 223 companies (129 good fits) in 14 groups.
Two of them:

| buyer group | companies | good fits | who decides |
|---|---|---|---|
| Sales, GTM and marketing software | 27 | 21 | Head of Growth |
| B2B paid-media and growth agencies | 19 | 12 | Founder |

Its answer: email growth agencies and newly funded software companies first. 12 of 13 agencies checked do
competitor research for every new client, mostly by hand. Skip companies that already pay for a tracking tool
like Crayon or Klue.

## Next steps on Saroi Jobs

The list tells you which companies to contact and which job titles to look for. When you're ready for the
next step, [Saroi Jobs](https://www.saroi.ai/jobs?from=buyer-list) can do it for you. You see the price
before anything runs.

- [Find the work email of the person to contact](https://www.saroi.ai/jobs/find-work-email?from=buyer-list)
- [See if a company is real and growing](https://www.saroi.ai/jobs/company-traction?from=buyer-list)
- [See how a competitor gets customers](https://www.saroi.ai/jobs/competitor-report?from=buyer-list)

## Install

```bash
npx skills add saroi-ai/buyer-list
```

Or without npm: `git clone https://github.com/saroi-ai/buyer-list ~/.claude/skills/buyer-list`

Needs Python 3.9+. Searching on your own Claude is heavy: about 1 million tokens for 200 companies, plus about
400K for the deeper look at 30. Fine on a Max plan. On Pro it offers a 100-company list, or Deep Research
instructions for ChatGPT, Gemini or Claude.ai, which cost your Claude Code session almost nothing.

## Quality across versions

Each run writes `buyer-list/run.json` on your machine: skill version, timing, list quality, spot-check result
and your rating. Nothing is sent anywhere. From the skill's folder, `python3 scripts/buyerlist.py summary <run
folders>` compares runs.

## Tests

```bash
python3 tests/test_buyerlist.py
```

Made by [Saroi](https://www.saroi.ai?from=buyer-list). MIT license.
