#!/usr/bin/env python3
"""buyer-list: turn a deep-research company list into checked buyer groups. Standard library only.

    python3 buyerlist.py brief    --offer "..." --buyer "..." --decision "..." [--seeds "a, b"] [--min 200] [--dir buyer-list]
    python3 buyerlist.py check    --list companies.csv [--min 200] [--dir buyer-list]
    python3 buyerlist.py label    --list companies.csv --labels segments.json [--dir buyer-list]
    python3 buyerlist.py clusters --list companies.csv [--cluster-min 3] [--dir buyer-list]
    python3 buyerlist.py spotcheck --pick --list companies.csv [--dir buyer-list]   # 10 fits + 5 spares
    python3 buyerlist.py spotcheck --name "Acme Dental" --ok yes|no|unknown [--note "..."] [--dir buyer-list]
    python3 buyerlist.py stage    --name first_look [--dir buyer-list]
    python3 buyerlist.py rate     --score 1-5 [--note "..."] [--dir buyer-list]
    python3 buyerlist.py enrich   --list companies.csv --segments "A;B" [--top 30] [--dir buyer-list]
    python3 buyerlist.py enrich   --list companies.csv --merge filled.csv [--dir buyer-list]
    python3 buyerlist.py handoff  [--dir buyer-list]
    python3 buyerlist.py summary  DIR [DIR ...]          # compare runs, grouped by skill version and mode

Claude Code's own sub-agents, or deep research in ChatGPT, Claude or Gemini, do the searching. This script writes the brief they follow, checks
what comes back, groups the fits, and keeps a local quality record of every run (run.json, never sent
anywhere) so versions of the skill can be compared.
"""

import argparse
import csv
import json
import os
import random
import re
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = "buyer-list"
# Columns every list must have. decider_role may come as contact_role (lists made before 0.5.0).
COMPANY_FIELDS = ("name", "website", "industry", "niche", "size_band", "size_evidence", "decider_role", "source",
                  "fit", "fit_reason", "evidence_url")
# Asked for in the brief. A list without them still loads; `check` says what is missing.
WANTED_FIELDS = ("champion_role", "user_role", "signal", "current_solution", "evidence_date",
                 "country", "founded", "stage")
OPTIONAL_FIELDS = WANTED_FIELDS + ("segment",)  # segment is added after the list comes back (see `label`)
BRIEF_COLUMNS = ("name", "website", "industry", "niche", "size_band", "size_evidence", "decider_role", "champion_role",
                 "user_role", "signal", "current_solution", "country", "founded", "stage", "source",
                 "fit", "fit_reason", "evidence_url", "evidence_date")
# Kinds of buying signal: something visible now that makes this company likelier to buy soon. First match wins.
SIGNAL_KINDS = (
    ("funding", ("funding", "raised", "series", "seed", "investment", "acquired", "acquisition")),
    ("hiring", ("hiring", "job post", "is recruiting", "open role", "careers")),
    ("new leader", ("new ceo", "new cmo", "new head", "new vp", "appointed", "joined as", "new leader", "promoted")),
    ("launch", ("launch", "released", "new product", "rebrand")),
    ("public post", ("post", "tweet", "thread", "complain", "asked", "linkedin", "reddit", "forum", "podcast")),
    ("tool change", ("switched", "adopted", "dropped", "migrat", "moved to", "replaced", "started using")),
    ("ads", (" ads", "ads ", "advertis", "campaign", "sponsor")),
    ("review", ("review", "g2", "capterra", "trustpilot")),
    ("growth", ("expan", "new office", "new location", "opened", "headcount", "grew", "growth")),
    ("deadline", ("deadline", "regulation", "compliance", "renewal", "event", "conference", "audit")),
    ("news", ("news", "press", "announced", "article")),
)
NO_SIGNAL = ("", "none", "none seen", "no signal", "unknown", "n/a", "-")
STALE_MONTHS = 12               # evidence older than this is flagged
# Kinds of source, so "4+ kinds" counts kinds, not free-text labels. First match wins.
SOURCE_KINDS = (
    ("customer page", ("customer", "case study", "case-study", "testimonial", "client stor")),
    ("review site", ("review", "g2", "capterra", "trustpilot", "trustradius")),
    ("directory", ("directory", "maps", "association", "marketplace", "clutch", "goodfirms", "yc ", "y combinator",
                   "accelerator", "portfolio", "member list", "listing")),
    ("job post", ("job", "careers", "hiring", "greenhouse", "lever", "ashby", "workatastartup")),
    ("forum or community", ("forum", "reddit", "product hunt", "hacker news", "indie hackers", "community", "thread",
                            "discussion", "podcast", "comment")),
    ("funding news", ("funding", "raised", "investor", "series a", "series b", "seed round", "press")),
    ("tool users", ("uses ", "tech stack", "built with", "integration")),
    ("own site", ("own site", "homepage", "service page", "comparison", "blog", "company page", "site")),
)
SPLIT_SIZE_MAX_UNKNOWN = 0.25   # split a segment by size only when sizes are mostly known
SIZE_BANDS = ("solo", "2-10", "11-50", "51-200", "201-1000", "1000+", "unknown")
FITS = ("fit", "maybe", "no")
LIST_MIN = 200
CLUSTER_MIN = 3
SPOTCHECK_N = 10


class ListError(Exception):
    pass


def version():
    try:
        with open(os.path.join(HERE, "..", "VERSION"), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return "unknown"


# ── files and the run record ────────────────────────────────────────────────────
def _write(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


def _write_text(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def run_record(d):
    p = os.path.join(d, "run.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    return {"skill": SKILL, "version": version(), "mode": None, "stages": {}, "metrics": {}, "spotcheck": [],
            "rating": None}


def save_record(d, rec):
    _write(os.path.join(d, "run.json"), rec)


def stage(d, name, now=None):
    rec = run_record(d)
    rec["stages"].setdefault(name, int(now if now is not None else time.time()))
    save_record(d, rec)
    return rec


# ── the deep-research brief ─────────────────────────────────────────────────────
BRIEF = """Find companies that could buy this, and judge each one. Use deep research.

What is being sold: {offer}
Who it is probably for: {buyer}
What the founder will decide with this: {decision}
{seeds}
WHAT I NEED
- At least {min} real, named companies that could plausibly buy this. Go wide before judging: include
  industries next to the obvious one, every size from solo to large, and companies that buy for others
  (agencies, consultants, resellers).
- Find them in at least four kinds of places: rivals' customer, case-study and testimonial pages; review
  sites (the reviewer's company type and size); directories and maps (Google Maps categories, industry
  associations, marketplaces); job posts for the role this replaces or helps; people describing the problem
  in forums and groups; companies that use a tool these buyers already pay for.
- Judge each company from its own website and what you found: fit, maybe or no, with a reason that names a
  fact ("hiring for X", "posts about Y", "already has an in-house team", "too small to pay"), never a feeling.
- For each one, the people involved in buying it, as roles or job titles (not personal names). A sale
  usually takes more than one person: who decides and signs, who feels the problem and would push for it,
  and who would use it day to day. One person can hold two of these at a small company; say so.
- For each one, the most recent signal that it may buy soon: new funding, hiring for the role this helps,
  a new leader, a launch, a public post about the problem, a tool adopted or dropped, ads started, a review
  of a rival, an expansion, a deadline. Write "none seen" if there is none; never invent one.
- For each one, what it uses today for this job (a rival's product, an agency, a spreadsheet, a person in
  house, nothing). Write "unknown" if you could not tell.
- Open each company's own pages and read them. Never judge from a search-result snippet or a page title
  alone; if that is all you could see, mark it "maybe" and say so in the reason.
- Never pad the list. If you cannot verify something, say so in the reason. A site you could not read is
  "maybe", never "no". If the market has fewer than {min} companies, stop and say why.

RETURN A CSV with exactly these columns, one company per row, then a short note on what you could not find:
{columns}

- industry: reuse the same few words across rows (e.g. "Vertical AI agents", "Dev tools", "Fintech"); niche
  is free text.
- size_band is one of: {bands}. size_evidence starts with "stated:" when a page gives the number, or
  "estimate:" when you worked it out, and says from what. Places that state size without a login: the team,
  about or careers page, a Y Combinator or accelerator page, a job post ("join our 40-person team"), a
  funding announcement, a LinkedIn company page, a Better Business Bureau or state business registry profile.
  To estimate, count the people on the team page, the open jobs, the locations or the staff named, e.g.
  "estimate: 14 people on team page, 3 open roles". Write "unknown" only when there is no clue at all.
- source is where you found it, as "kind: detail", with kind one of: customer page, review site, directory,
  job post, forum or community, funding news, tool users, own site. E.g. "directory: Google Maps dentists Austin".
- decider_role: who decides and signs. champion_role: who feels the problem and would push for it.
  user_role: who uses it day to day (may repeat a role above). Roles, not names. If no page shows the
  title and you are going by what companies like this usually have, add " (guess)".
- signal is "kind: what and where (YYYY-MM)", e.g. "hiring: Head of Growth job post (2026-10)", or "none seen".
  A company's own "X vs Y" or "best tools" marketing pages are not a signal; an undated page is not either.
- current_solution is what they use now for this job, e.g. "agency: Acme Media", "in house", "spreadsheet",
  "rival: Ahrefs", or "unknown".
- country, founded (year) and stage (bootstrapped, seed, series A, later, public, or unknown): fill in what
  the pages show; leave blank rather than guess.
- evidence_url is the page that shows the fit (required for fit and maybe).
- evidence_date is the date on that page as YYYY-MM (posted, updated or last comment), or "undated".

FORMAT
- Give the CSV as a downloadable file. If you can't attach files, paste it in a code block in parts of 50
  rows, repeating the header line at the top of each part, until every company is listed.
- Put any field that contains a comma in double quotes. One row per company website; no blank rows.
- Never cut the list short to save space. If you stop early, say how many rows are left and continue when asked.
"""


def brief(offer, buyer, decision, seeds="", minimum=LIST_MIN):
    seed_txt = ("Companies the founder says are real customers or close to it (find more like these): %s\n" % seeds
                if seeds.strip() else "")
    return BRIEF.format(offer=offer.strip(), buyer=buyer.strip(), decision=decision.strip(), seeds=seed_txt,
                        min=minimum, columns=",".join(BRIEF_COLUMNS), bands=", ".join(SIZE_BANDS))


# ── checking the list that came back ────────────────────────────────────────────
def _domain(url):
    u = re.sub(r"^[a-z]+://", "", str(url or "").strip().lower())
    return u.split("/")[0].removeprefix("www.")


def load_companies(path, minimum=LIST_MIN):
    try:
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
    except FileNotFoundError:
        raise ListError("no such file: %s" % path)
    if not rows:
        raise ListError("the list is empty")
    cols = set(k.strip() for k in rows[0] if k)
    legacy = "decider_role" not in cols and "contact_role" in cols
    missing = set(COMPANY_FIELDS) - cols - ({"decider_role"} if legacy else set())
    if missing:
        raise ListError("columns missing: %s" % ", ".join(sorted(missing)))
    out, problems, seen = [], [], {}
    for i, raw in enumerate(rows, 2):
        r = {k: (raw.get(k) or "").strip() for k in COMPANY_FIELDS + OPTIONAL_FIELDS}
        if not r["decider_role"]:  # lists made before 0.5.0 call it contact_role
            r["decider_role"] = (raw.get("contact_role") or "").strip()
        r["size_band"] = r["size_band"].lower()
        r["fit"] = r["fit"].lower()
        tag = "row %d (%s)" % (i, r["name"] or "?")
        for f in ("name", "website", "industry", "source", "fit_reason"):
            if not r[f]:
                problems.append("%s: no %s" % (tag, f))
        if r["size_band"] not in SIZE_BANDS:
            problems.append("%s: size_band must be one of %s" % (tag, ", ".join(SIZE_BANDS)))
        if r["fit"] not in FITS:
            problems.append("%s: fit must be fit, maybe or no" % tag)
        if r["fit"] in ("fit", "maybe") and not r["evidence_url"]:
            problems.append("%s: a fit or maybe needs evidence_url" % tag)
        dom = _domain(r["website"])
        if dom and dom in seen:
            problems.append("%s: same website as row %d" % (tag, seen[dom]))
        seen.setdefault(dom, i)
        out.append(r)
    if problems:
        raise ListError("%d problems in the list:\n  " % len(problems) + "\n  ".join(problems[:25]) +
                        ("\n  ..." if len(problems) > 25 else ""))
    if len(out) < minimum:
        raise ListError("the list has %d companies; it needs at least %d. Ask deep research for more, or pass "
                        "--min with the reason the market is smaller" % (len(out), minimum))
    return out


SHORTCUT_WORDS = ("snippet", "search result", "title only", "only a title", "from search")


def _homepage_only(r):
    ev = r["evidence_url"].strip().lower().rstrip("/")
    return bool(ev) and _domain(ev) == _domain(r["website"]) and "/" not in re.sub(r"^[a-z]+://", "", ev)


def source_kind(src):
    s = " " + str(src or "").lower() + " "
    head = s.split(":")[0]
    for kind, words in SOURCE_KINDS:
        if head.strip() == kind or any(w in head for w in words):
            return kind
    for kind, words in SOURCE_KINDS:
        if any(w in s for w in words):
            return kind
    return "other"


def _months_old(date, today=None):
    m = re.match(r"^(\d{4})-(\d{1,2})", str(date or "").strip())
    if not m:
        return None
    t = time.localtime(today) if today else time.localtime()
    return (t.tm_year - int(m.group(1))) * 12 + (t.tm_mon - int(m.group(2)))


def _pct(rows, test):
    return round(100 * sum(bool(test(r)) for r in rows) / max(1, len(rows)))


def roles_of(r):
    """The distinct buying roles named for one company (decider, champion, user)."""
    seen = []
    for f in ("decider_role", "champion_role", "user_role"):
        v = r.get(f, "").strip()
        if v and v.lower() not in [s.lower() for s in seen]:
            seen.append(v)
    return seen


def solution_kind(text):
    """Short label for what a company uses today: in house, agency, spreadsheet, or the tool's name."""
    t = str(text or "").strip()
    low = t.lower()
    if low in NO_SIGNAL or low.startswith("unknown"):
        return ""
    for word, kind in (("in house", "in house"), ("in-house", "in house"), ("agency", "an agency"),
                       ("spreadsheet", "spreadsheet"), ("nothing", "nothing")):
        if low.startswith(word):
            return kind
    words = re.sub(r"^(rival|tool|uses)\s*:\s*", "", t, flags=re.I).split("(")[0].replace(",", " ").split()
    name = []
    for w in words:  # tool names have a capital somewhere (Klue, eAssist, DataForSEO); stop at plain words
        if any(c.isupper() for c in w) or (name and w in ("and", "&")):
            name.append(w)
        else:
            break
    while name and name[-1] in ("and", "&"):
        name.pop()
    return " ".join(name) or t.split("(")[0].strip()[:30]


def has_signal(r):
    return r.get("signal", "").strip().lower() not in NO_SIGNAL


def signal_kind(sig):
    s = str(sig or "").strip().lower()
    if s in NO_SIGNAL:
        return ""
    head = s.split(":")[0].strip()
    for kind, words in SIGNAL_KINDS:
        if head == kind:
            return kind
    for kind, words in SIGNAL_KINDS:
        if any(w in s for w in words):
            return kind
    return "other"


def list_metrics(rows, today=None):
    c = Counter(r["fit"] for r in rows)
    keep = [r for r in rows if r["fit"] in ("fit", "maybe")]
    fits = [r for r in rows if r["fit"] == "fit"]
    return {"companies": len(rows), "fit": c["fit"], "maybe": c["maybe"], "no": c["no"],
            "source_types": len({source_kind(r["source"]) for r in rows} - {"other"}),
            "industries": len({r["industry"].lower() for r in rows}),
            "size_unknown_pct": round(100 * sum(r["size_band"] == "unknown" for r in rows) / len(rows)),
            "decider_role_pct": _pct(keep, lambda r: r.get("decider_role")),
            "two_roles_pct": _pct(keep, lambda r: len(roles_of(r)) >= 2),
            "signal_pct": _pct(keep, has_signal),
            "current_solution_pct": _pct(keep, lambda r: solution_kind(r.get("current_solution"))),
            "details_pct": _pct(keep, lambda r: sum(bool(r.get(f)) for f in ("country", "founded", "stage")) >= 2),
            "homepage_evidence_pct": round(100 * sum(_homepage_only(r) for r in fits) / max(1, len(fits))),
            "shortcut_rows": sum(any(w in r["fit_reason"].lower() for w in SHORTCUT_WORDS) for r in keep),
            "stale_evidence": sum((_months_old(r.get("evidence_date"), today) or 0) > STALE_MONTHS for r in keep),
            "undated_evidence_pct": round(100 * sum(_months_old(r.get("evidence_date"), today) is None for r in keep)
                                          / max(1, len(keep)))}


def check_md(rows):
    m = list_metrics(rows)
    by = Counter((r["industry"], r["fit"]) for r in rows)
    inds = sorted({r["industry"] for r in rows}, key=lambda x: -sum(by[(x, f)] for f in FITS))
    body = [[ind, by[(ind, "fit")], by[(ind, "maybe")], by[(ind, "no")]] for ind in inds]
    src = Counter(source_kind(r["source"]) for r in rows)
    flags = []
    if m["source_types"] < 4:
        flags.append("only %d kinds of source (the brief asks for 4+)" % m["source_types"])
    if m["size_unknown_pct"] > 30:
        flags.append("size unknown for %d%% of companies, so groups won't split by size (ask deep research to read "
                     "team, careers, YC or job pages for size)" % m["size_unknown_pct"])
    if m["homepage_evidence_pct"] > 30:
        flags.append("%d%% of fits use the homepage as evidence, not the page that shows the fit" % m["homepage_evidence_pct"])
    if m["shortcut_rows"]:
        flags.append("%d fits or maybes say they rest on a search snippet or page title; re-check or mark maybe" % m["shortcut_rows"])
    if m["stale_evidence"]:
        flags.append("%d fits or maybes rest on evidence older than %d months; re-check them" % (m["stale_evidence"], STALE_MONTHS))
    if m["undated_evidence_pct"] > 50:
        flags.append("%d%% of fits and maybes have no evidence_date" % m["undated_evidence_pct"])
    if m["decider_role_pct"] < 80:
        flags.append("who decides is missing on %d%% of fits and maybes" % (100 - m["decider_role_pct"]))
    if m["two_roles_pct"] < 60:
        flags.append("only %d%% of fits and maybes name two or more people involved (decider, champion, user); "
                     "fill these for the groups the founder picks with `enrich`" % m["two_roles_pct"])
    if m["signal_pct"] < 30:
        flags.append("only %d%% of fits and maybes have a recent buying signal (funding, hiring, new leaders, "
                     "public posts); fill these for the groups the founder picks with `enrich`" % m["signal_pct"])
    if m["current_solution_pct"] < 50:
        flags.append("what they use today is unknown for %d%% of fits and maybes" % (100 - m["current_solution_pct"]))
    keep = [r for r in rows if r["fit"] != "no"]
    sig = Counter(signal_kind(r.get("signal")) for r in keep if has_signal(r))
    people = ("Fits and maybes: %d%% name who decides, %d%% name two or more people, %d%% have a buying signal, "
              "%d%% say what they use today." % (m["decider_role_pct"], m["two_roles_pct"], m["signal_pct"],
                                                  m["current_solution_pct"]))
    if sig:
        people += " Signals: " + ", ".join("%s %d" % kv for kv in sig.most_common(6)) + "."
    return ("## Long list: %d companies, %d fit, %d maybe, %d no\n\n%s\n\nSources: %s\n\n%s%s" % (
        m["companies"], m["fit"], m["maybe"], m["no"], _table(["industry", "fit", "maybe", "no"], body),
        ", ".join("%s %d" % kv for kv in src.most_common(8)), people,
        ("\n\nWeak spots: " + "; ".join(flags)) if flags else ""))


def _table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(str(x) for x in r) + " |" for r in rows])


# ── grouping ────────────────────────────────────────────────────────────────────
def clusters(rows, minimum=CLUSTER_MIN):
    """Group fits and maybes by buyer segment (or industry when no segment is set), split by size only where
    most sizes are known. Free-text niches are shown as examples, never used to split: they are unique per row."""
    keep = [r for r in rows if r["fit"] != "no"]
    by_seg = {}
    for r in keep:
        by_seg.setdefault(r.get("segment") or r["industry"], []).append(r)
    groups = []
    for seg, rs in by_seg.items():
        unknown = sum(r["size_band"] == "unknown" for r in rs) / len(rs)
        if unknown <= SPLIT_SIZE_MAX_UNKNOWN:
            parts = {}
            for r in rs:
                parts.setdefault(r["size_band"], []).append(r)
            groups += [(seg, size, sub) for size, sub in parts.items()]
        else:
            groups.append((seg, "sizes mostly unknown", rs))
    out = []
    for seg, size, rs in groups:
        top = lambda f: _top(r.get(f, "") for r in rs)
        sizes = Counter(r["size_band"] for r in rs)
        sigs = Counter(signal_kind(r.get("signal")) for r in rs if has_signal(r))
        now = Counter(solution_kind(r.get("current_solution")) for r in rs if solution_kind(r.get("current_solution")))
        out.append({"cluster": "%s / %s" % (seg, size), "segment": seg, "size_band": size, "companies": len(rs),
                    "fit": sum(r["fit"] == "fit" for r in rs), "maybe": sum(r["fit"] == "maybe" for r in rs),
                    "sizes": ", ".join("%s %d" % kv for kv in sizes.most_common()),
                    "decider_role": top("decider_role"), "champion_role": top("champion_role"),
                    "user_role": top("user_role"),
                    "contact_role": top("decider_role"),  # kept for readers of handoff.json made before 0.5.0
                    "with_signal": sum(has_signal(r) for r in rs),
                    "signals": ", ".join("%s %d" % kv for kv in sigs.most_common(3)),
                    "signal_examples": ["%s: %s" % (r["name"], r["signal"]) for r in rs if has_signal(r)][:3],
                    "current_solutions": ["%s %d" % kv for kv in now.most_common(3)],
                    "niches": [r["niche"] for r in rs[:3] if r["niche"]],
                    "examples": [r["name"] for r in rs[:4]]})
    out.sort(key=lambda g: (-g["fit"], -g["companies"], g["cluster"]))
    return [g for g in out if g["companies"] >= minimum], [g for g in out if g["companies"] < minimum]


def _top(values):
    c = Counter(v.strip() for v in values if v and v.strip())
    return c.most_common(1)[0][0] if c else ""


def label(path, labels_path, out_path=None):
    """Write each company's buyer segment into the list, from {"Company name": "segment"}."""
    with open(labels_path, encoding="utf-8") as fh:
        labels = {k.lower(): v for k, v in json.load(fh).items()}
    rows = load_companies(path, 0)
    missing = [r["name"] for r in rows if r["fit"] != "no" and r["name"].lower() not in labels]
    if missing:
        raise ListError("%d fits/maybes have no segment: %s" % (len(missing), ", ".join(missing[:15])))
    if not out_path:  # writing over the list: keep the list as deep research returned it
        root, ext = os.path.splitext(path)
        backup = root + ".before-label" + ext
        if not os.path.exists(backup):
            with open(path, encoding="utf-8") as src, open(backup, "w", encoding="utf-8") as dst:
                dst.write(src.read())
    for r in rows:
        r["segment"] = labels.get(r["name"].lower(), "")
    segs = Counter(r["segment"] for r in rows if r["segment"])
    if len(segs) > 25:
        raise ListError("%d segments; merge them to 25 or fewer so groups can form" % len(segs))
    with open(out_path or path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(BRIEF_COLUMNS) + ["segment"])
        w.writeheader()
        w.writerows(rows)
    return segs


def clusters_md(big, small, minimum=CLUSTER_MIN):
    head = ["group (segment / size)", "companies", "fit", "maybe", "sizes seen", "who decides", "who pushes for it",
            "with a signal", "uses today", "examples"]
    md = "## Groups with %d+ companies: %d\n\n%s" % (minimum, len(big), _table(head, [
        [g["cluster"], g["companies"], g["fit"], g["maybe"], g["sizes"], g["decider_role"] or "-",
         g["champion_role"] or "-", ("%d (%s)" % (g["with_signal"], g["signals"])) if g["with_signal"] else "0",
         "; ".join(g["current_solutions"]) or "-", ", ".join(g["examples"])]
        for g in big]))
    if small:
        md += "\n\nSmaller groups (merge into a neighbour or leave out, and say which): " + "; ".join(
            "%s (%d)" % (g["cluster"], g["companies"]) for g in small)
    return md


# ── spot check, rating, handoff, summary ────────────────────────────────────────
def spotcheck_pick(rows, n=SPOTCHECK_N + 5, seed=7):
    fits = sorted((r for r in rows if r["fit"] == "fit"), key=lambda r: r["name"].lower())
    return random.Random(seed).sample(fits, min(n, len(fits)))


def spotcheck(d, name, ok, note=""):
    if ok not in ("yes", "no", "unknown"):
        raise ListError("--ok must be yes, no or unknown (could not read the page)")
    rec = run_record(d)
    picked = {n.lower(): n for n in rec.get("spotcheck_picked") or []}
    if not picked:
        raise ListError("run spotcheck --pick --list <companies.csv> first; only the picked companies count")
    if name.lower() not in picked:
        raise ListError("%r was not picked; check one of: %s" % (name, ", ".join(picked.values())))
    name = picked[name.lower()]
    rec["spotcheck"] = [s for s in rec["spotcheck"] if s["name"] != name] + [{"name": name, "ok": ok, "note": note}]
    save_record(d, rec)
    return rec


def rate(d, score, note=""):
    if score not in (1, 2, 3, 4, 5):
        raise ListError("--score must be 1 to 5")
    rec = run_record(d)
    rec["rating"] = {"score": score, "note": note}
    save_record(d, rec)
    return rec


def handoff(d):
    """What buyer-panel picks up: the groups, the list path and the run record."""
    p = os.path.join(d, "clusters.json")
    if not os.path.exists(p):
        raise ListError("run clusters first")
    with open(p, encoding="utf-8") as fh:
        groups = json.load(fh)
    out = {"source": "buyer-list skill", "version": version(), "groups": groups["groups"], "small": groups["small"],
           "companies_csv": os.path.abspath(groups["list"]), "run": stage(d, "done")}
    _write(os.path.join(d, "handoff.json"), out)
    return out


ENRICH_FIELDS = ("decider_role", "champion_role", "user_role", "signal", "current_solution", "country", "founded",
                 "stage", "size_band", "size_evidence")
ENRICH_TOP = 30


def enrich_pick(rows, segments, top=ENRICH_TOP):
    """The fits (then maybes) in the chosen segments that still lack a second person, a signal or what they use
    today. These get the slower second look: who is involved, why now, and what they use."""
    want = {s.strip().lower() for s in segments if s.strip()}
    seg = lambda r: (r.get("segment") or r["industry"]).lower()
    unknown = [s for s in want if s not in {seg(r) for r in rows}]
    if unknown:
        raise ListError("no such segment: %s. Segments: %s" % (", ".join(unknown), ", ".join(
            sorted({r.get("segment") or r["industry"] for r in rows if r["fit"] != "no"}))))
    gaps = lambda r: (len(roles_of(r)) < 2) + (not has_signal(r) and r.get("signal", "").lower() != "none seen") + \
        (r.get("current_solution", "").strip() == "")
    pool = [r for r in rows if r["fit"] != "no" and seg(r) in want and gaps(r)]
    pool.sort(key=lambda r: (r["fit"] != "fit", -gaps(r), r["name"].lower()))
    return pool[:top]


def enrich_merge(path, filled_path):
    """Write the filled columns from a small CSV (one row per company, matched by website) into the list.
    Only blank cells and the columns the second look owns are replaced; fit and reasons stay as they were."""
    rows = load_companies(path, 0)
    with open(filled_path, encoding="utf-8-sig", newline="") as fh:
        filled = {_domain(r.get("website")): r for r in csv.DictReader(fh) if r.get("website")}
    n = 0
    for r in rows:
        f = filled.get(_domain(r["website"]))
        if not f:
            continue
        for k in ENRICH_FIELDS:
            v = (f.get(k) or "").strip()
            if v and (k not in ("size_band", "size_evidence") or r["size_band"] == "unknown"):
                r[k] = v.lower() if k == "size_band" else v
        n += 1
    bad = [r["name"] for r in rows if r["size_band"] not in SIZE_BANDS]
    if bad:
        raise ListError("size_band must be one of %s: %s" % (", ".join(SIZE_BANDS), ", ".join(bad[:10])))
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(BRIEF_COLUMNS) + ["segment"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return n, len(filled) - n


def summary(dirs):
    runs = []
    for dd in dirs:
        p = os.path.join(dd, "run.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                runs.append(json.load(fh))
    groups = {}
    for r in runs:
        groups.setdefault((r.get("version"), r.get("mode")), []).append(r)
    rows = []
    for (v, mode), rs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        def avg(f):
            xs = [f(r) for r in rs if f(r) is not None]
            if not xs:
                return "-"
            m = round(sum(xs) / len(xs), 1)
            return int(m) if m == int(m) else m
        rows.append([v, mode or "-", len(rs), avg(lambda r: r["metrics"].get("companies")),
                     avg(lambda r: r["metrics"].get("source_types")),
                     avg(lambda r: _pct_ok(r["spotcheck"])), avg(lambda r: _minutes(r["stages"])),
                     avg(lambda r: (r.get("rating") or {}).get("score"))])
    return _table(["version", "mode", "runs", "companies", "source kinds", "spot check ok %", "minutes", "rating"], rows)


def _pct_ok(sc):
    read = [s for s in sc if s["ok"] != "unknown"]
    return round(100 * sum(s["ok"] == "yes" for s in read) / len(read)) if read else None


def spotcheck_line(sc):
    read = [s for s in sc if s["ok"] != "unknown"]
    unk = len(sc) - len(read)
    return "spot check: %d of %d confirmed%s" % (sum(s["ok"] == "yes" for s in read), len(read),
                                                  ("; %d could not be read (unknown, not failed)" % unk) if unk else "")


def _minutes(stages):
    return round((max(stages.values()) - min(stages.values())) / 60) if len(stages) >= 2 else None


# ── CLI ─────────────────────────────────────────────────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default="buyer-list")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("brief"); p.add_argument("--offer", required=True); p.add_argument("--buyer", required=True)
    p.add_argument("--decision", required=True); p.add_argument("--seeds", default=""); p.add_argument("--min", type=int, default=LIST_MIN)
    p.add_argument("--mode", choices=("deep_research", "self_search"), default="deep_research")
    p = sub.add_parser("check"); p.add_argument("--list", required=True); p.add_argument("--min", type=int, default=LIST_MIN)
    p = sub.add_parser("label"); p.add_argument("--list", required=True); p.add_argument("--labels", required=True)
    p = sub.add_parser("clusters"); p.add_argument("--list", required=True); p.add_argument("--cluster-min", type=int, default=CLUSTER_MIN)
    p = sub.add_parser("spotcheck"); p.add_argument("--name"); p.add_argument("--ok"); p.add_argument("--note", default="")
    p.add_argument("--pick", action="store_true"); p.add_argument("--list")
    p = sub.add_parser("stage"); p.add_argument("--name", required=True)
    p = sub.add_parser("rate"); p.add_argument("--score", type=int, required=True); p.add_argument("--note", default="")
    p = sub.add_parser("enrich"); p.add_argument("--list", required=True); p.add_argument("--segments", default="")
    p.add_argument("--top", type=int, default=ENRICH_TOP); p.add_argument("--merge")
    sub.add_parser("handoff")
    p = sub.add_parser("summary"); p.add_argument("dirs", nargs="+")
    a = ap.parse_args(argv)
    d = a.dir
    try:
        if a.cmd == "brief":
            text = brief(a.offer, a.buyer, a.decision, a.seeds, a.min)
            _write_text(os.path.join(d, "brief.md"), text)
            rec = stage(d, "brief")
            rec["mode"] = a.mode
            save_record(d, rec)
            print(text)
        elif a.cmd == "check":
            rows = load_companies(a.list, a.min)
            md = check_md(rows)
            rec = stage(d, "list_checked")
            rec["metrics"].update(list_metrics(rows))
            save_record(d, rec)
            _write_text(os.path.join(d, "check.md"), md)
            print(md)
        elif a.cmd == "label":
            segs = label(a.list, a.labels)
            rec = stage(d, "labelled")
            rec["metrics"]["segments"] = len(segs)
            save_record(d, rec)
            print("%d segments: %s" % (len(segs), ", ".join("%s %d" % kv for kv in segs.most_common())))
        elif a.cmd == "clusters":
            rows = load_companies(a.list, 0)
            big, small = clusters(rows, a.cluster_min)
            _write(os.path.join(d, "clusters.json"), {"list": a.list, "groups": big, "small": small})
            md = clusters_md(big, small, a.cluster_min)
            _write_text(os.path.join(d, "clusters.md"), md)
            rec = stage(d, "grouped")
            rec["metrics"]["groups"] = len(big)
            save_record(d, rec)
            print(md)
        elif a.cmd == "spotcheck":
            if a.pick:
                if not a.list:
                    raise ListError("--pick needs --list <companies.csv>")
                picked = spotcheck_pick(load_companies(a.list, 0))  # 10 to check + 5 spares for unreadable pages
                rec = run_record(d)
                rec["spotcheck_picked"] = [r["name"] for r in picked]
                save_record(d, rec)
                for i, r in enumerate(picked):
                    print("%s%s\t%s\t%s" % ("spare: " if i >= SPOTCHECK_N else "", r["name"], r["evidence_url"] or r["website"], r["fit_reason"]))
            else:
                if not a.name or not a.ok:
                    raise ListError("give --name and --ok (or --pick --list <companies.csv>)")
                rec = spotcheck(d, a.name, a.ok, a.note)
                print(spotcheck_line(rec["spotcheck"]))
        elif a.cmd == "stage":
            stage(d, a.name)
            rec = run_record(d); st = rec["stages"]; print("noted %s (%d min since start)" % (a.name, (max(st.values()) - min(st.values())) // 60))
        elif a.cmd == "rate":
            rate(d, a.score, a.note)
            print("rated %d" % a.score)
        elif a.cmd == "enrich":
            if a.merge:
                n, unmatched = enrich_merge(a.list, a.merge)
                rec = stage(d, "enriched")
                rec["metrics"].update({k: v for k, v in list_metrics(load_companies(a.list, 0)).items()
                                       if k in ("two_roles_pct", "signal_pct", "current_solution_pct")})
                save_record(d, rec)
                print("filled %d companies%s" % (n, ("; %d rows matched no website in the list" % unmatched) if unmatched else ""))
            else:
                picked = enrich_pick(load_companies(a.list, 0), a.segments.split(";"), a.top)
                rec = run_record(d)
                rec["enrich_picked"] = [r["name"] for r in picked]
                save_record(d, rec)
                print("name\twebsite\tfit\tsegment\twhat is missing")
                for r in picked:
                    miss = [x for x, gap in (("people", len(roles_of(r)) < 2), ("signal", not r.get("signal")),
                                              ("uses today", not r.get("current_solution"))) if gap]
                    print("%s\t%s\t%s\t%s\t%s" % (r["name"], r["website"], r["fit"], r.get("segment") or r["industry"],
                                                ", ".join(miss)))
        elif a.cmd == "handoff":
            handoff(d)
            print("wrote %s" % os.path.join(d, "handoff.json"))
        elif a.cmd == "summary":
            print(summary(a.dirs))
    except ListError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
