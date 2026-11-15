#!/usr/bin/env python3
"""buyer-list: turn a deep-research company list into checked buyer groups. Standard library only.

    python3 buyerlist.py brief    --offer "..." --buyer "..." --decision "..." [--seeds "a, b"] [--min 200] [--dir buyer-list]
    python3 buyerlist.py check    --list companies.csv [--min 200] [--dir buyer-list]
    python3 buyerlist.py label    --list companies.csv --labels segments.json [--dir buyer-list]
    python3 buyerlist.py clusters --list companies.csv [--cluster-min 3] [--dir buyer-list]
    python3 buyerlist.py spotcheck --name "Acme Dental" --ok yes|no [--note "..."] [--dir buyer-list]
    python3 buyerlist.py stage    --name first_look [--dir buyer-list]
    python3 buyerlist.py rate     --score 1-5 [--note "..."] [--dir buyer-list]
    python3 buyerlist.py handoff  [--dir buyer-list]
    python3 buyerlist.py summary  DIR [DIR ...]          # compare runs, grouped by skill version and mode

Deep research (ChatGPT, Claude, Gemini) does the searching. This script writes the brief it follows, checks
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
COMPANY_FIELDS = ("name", "website", "industry", "niche", "size_band", "size_evidence", "contact_role", "source",
                  "fit", "fit_reason", "evidence_url")
OPTIONAL_FIELDS = ("segment",)  # the buyer group, added after the list comes back (see `label`)
SPLIT_SIZE_MAX_UNKNOWN = 0.4    # split a segment by size only when sizes are mostly known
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
- For each one, who at that company would buy this: the role or job title.
- Open each company's own pages and read them. Never judge from a search-result snippet or a page title
  alone; if that is all you could see, mark it "maybe" and say so in the reason.
- Never pad the list. If you cannot verify something, say so in the reason. A site you could not read is
  "maybe", never "no". If the market has fewer than {min} companies, stop and say why.

RETURN A CSV with exactly these columns, one company per row, then a short note on what you could not find:
{columns}

- industry: reuse the same few words across rows (e.g. "Vertical AI agents", "Dev tools", "Fintech"); niche
  is free text.
- size_band is one of: {bands}. size_evidence says how you know (team page, LinkedIn count, locations).
- source is where you found it, as "type: detail", e.g. "Google Maps: dentists Austin".
- evidence_url is the page that shows the fit (required for fit and maybe).
"""


def brief(offer, buyer, decision, seeds="", minimum=LIST_MIN):
    seed_txt = ("Companies the founder says are real customers or close to it (find more like these): %s\n" % seeds
                if seeds.strip() else "")
    return BRIEF.format(offer=offer.strip(), buyer=buyer.strip(), decision=decision.strip(), seeds=seed_txt,
                        min=minimum, columns=",".join(COMPANY_FIELDS), bands=", ".join(SIZE_BANDS))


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
    missing = set(COMPANY_FIELDS) - set(k.strip() for k in rows[0] if k)
    if missing:
        raise ListError("columns missing: %s" % ", ".join(sorted(missing)))
    out, problems, seen = [], [], {}
    for i, raw in enumerate(rows, 2):
        r = {k: (raw.get(k) or "").strip() for k in COMPANY_FIELDS + OPTIONAL_FIELDS}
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


def list_metrics(rows):
    c = Counter(r["fit"] for r in rows)
    keep = [r for r in rows if r["fit"] in ("fit", "maybe")]
    fits = [r for r in rows if r["fit"] == "fit"]
    return {"companies": len(rows), "fit": c["fit"], "maybe": c["maybe"], "no": c["no"],
            "source_types": len({r["source"].split(":")[0].strip().lower() for r in rows}),
            "industries": len({r["industry"].lower() for r in rows}),
            "size_unknown_pct": round(100 * sum(r["size_band"] == "unknown" for r in rows) / len(rows)),
            "contact_role_pct": round(100 * sum(bool(r["contact_role"]) for r in keep) / max(1, len(keep))),
            "homepage_evidence_pct": round(100 * sum(_homepage_only(r) for r in fits) / max(1, len(fits))),
            "shortcut_rows": sum(any(w in r["fit_reason"].lower() for w in SHORTCUT_WORDS) for r in keep)}


def check_md(rows):
    m = list_metrics(rows)
    by = Counter((r["industry"], r["fit"]) for r in rows)
    inds = sorted({r["industry"] for r in rows}, key=lambda x: -sum(by[(x, f)] for f in FITS))
    body = [[ind, by[(ind, "fit")], by[(ind, "maybe")], by[(ind, "no")]] for ind in inds]
    src = Counter(r["source"].split(":")[0].strip() for r in rows)
    flags = []
    if m["source_types"] < 4:
        flags.append("only %d kinds of source (the brief asks for 4+)" % m["source_types"])
    if m["size_unknown_pct"] > 30:
        flags.append("size unknown for %d%% of companies" % m["size_unknown_pct"])
    if m["homepage_evidence_pct"] > 30:
        flags.append("%d%% of fits use the homepage as evidence, not the page that shows the fit" % m["homepage_evidence_pct"])
    if m["shortcut_rows"]:
        flags.append("%d fits or maybes say they rest on a search snippet or page title; re-check or mark maybe" % m["shortcut_rows"])
    if m["contact_role_pct"] < 80:
        flags.append("buyer role missing on %d%% of fits" % (100 - m["contact_role_pct"]))
    return ("## Long list: %d companies, %d fit, %d maybe, %d no\n\n%s\n\nSources: %s%s" % (
        m["companies"], m["fit"], m["maybe"], m["no"], _table(["industry", "fit", "maybe", "no"], body),
        ", ".join("%s %d" % kv for kv in src.most_common(8)),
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
            groups.append((seg, "mixed", rs))
    out = []
    for seg, size, rs in groups:
        roles = Counter(r["contact_role"] for r in rs if r["contact_role"])
        sizes = Counter(r["size_band"] for r in rs)
        out.append({"cluster": "%s / %s" % (seg, size), "segment": seg, "size_band": size, "companies": len(rs),
                    "fit": sum(r["fit"] == "fit" for r in rs), "maybe": sum(r["fit"] == "maybe" for r in rs),
                    "sizes": ", ".join("%s %d" % kv for kv in sizes.most_common()),
                    "contact_role": roles.most_common(1)[0][0] if roles else "",
                    "niches": [r["niche"] for r in rs[:3] if r["niche"]],
                    "examples": [r["name"] for r in rs[:4]]})
    out.sort(key=lambda g: (-g["fit"], -g["companies"], g["cluster"]))
    return [g for g in out if g["companies"] >= minimum], [g for g in out if g["companies"] < minimum]


def label(path, labels_path, out_path=None):
    """Write each company's buyer segment into the list, from {"Company name": "segment"}."""
    with open(labels_path, encoding="utf-8") as fh:
        labels = {k.lower(): v for k, v in json.load(fh).items()}
    rows = load_companies(path, 0)
    missing = [r["name"] for r in rows if r["fit"] != "no" and r["name"].lower() not in labels]
    if missing:
        raise ListError("%d fits/maybes have no segment: %s" % (len(missing), ", ".join(missing[:15])))
    for r in rows:
        r["segment"] = labels.get(r["name"].lower(), "")
    segs = Counter(r["segment"] for r in rows if r["segment"])
    if len(segs) > 25:
        raise ListError("%d segments; merge them to 25 or fewer so groups can form" % len(segs))
    with open(out_path or path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(COMPANY_FIELDS) + ["segment"])
        w.writeheader()
        w.writerows(rows)
    return segs


def clusters_md(big, small, minimum=CLUSTER_MIN):
    head = ["group (segment / size)", "companies", "fit", "maybe", "sizes seen", "who buys", "examples"]
    md = "## Groups with %d+ companies: %d\n\n%s" % (minimum, len(big), _table(head, [
        [g["cluster"], g["companies"], g["fit"], g["maybe"], g["sizes"], g["contact_role"], ", ".join(g["examples"])]
        for g in big]))
    if small:
        md += "\n\nSmaller groups (merge into a neighbour or leave out, and say which): " + "; ".join(
            "%s (%d)" % (g["cluster"], g["companies"]) for g in small)
    return md


# ── spot check, rating, handoff, summary ────────────────────────────────────────
def spotcheck_pick(rows, n=SPOTCHECK_N, seed=7):
    fits = sorted((r for r in rows if r["fit"] == "fit"), key=lambda r: r["name"].lower())
    return random.Random(seed).sample(fits, min(n, len(fits)))


def spotcheck(d, name, ok, note=""):
    if ok not in ("yes", "no"):
        raise ListError("--ok must be yes or no")
    rec = run_record(d)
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
    """What buyer-panel (or Saroi Demand) picks up: the groups, the list path and the run record."""
    p = os.path.join(d, "clusters.json")
    if not os.path.exists(p):
        raise ListError("run clusters first")
    with open(p, encoding="utf-8") as fh:
        groups = json.load(fh)
    out = {"source": "buyer-list skill", "version": version(), "groups": groups["groups"], "small": groups["small"],
           "companies_csv": os.path.abspath(groups["list"]), "run": run_record(d)}
    _write(os.path.join(d, "handoff.json"), out)
    return out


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
            return round(sum(xs) / len(xs), 1) if xs else "-"
        rows.append([v, mode or "-", len(rs), avg(lambda r: r["metrics"].get("companies")),
                     avg(lambda r: r["metrics"].get("source_types")),
                     avg(lambda r: _pct_ok(r["spotcheck"])), avg(lambda r: _minutes(r["stages"])),
                     avg(lambda r: (r.get("rating") or {}).get("score"))])
    return _table(["version", "mode", "runs", "companies", "source kinds", "spot check ok %", "minutes", "rating"], rows)


def _pct_ok(sc):
    return round(100 * sum(s["ok"] == "yes" for s in sc) / len(sc)) if sc else None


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
                picked = spotcheck_pick(load_companies(a.list, 0))
                rec = run_record(d)
                rec["spotcheck_picked"] = [r["name"] for r in picked]
                save_record(d, rec)
                for r in picked:
                    print("%s\t%s\t%s" % (r["name"], r["evidence_url"] or r["website"], r["fit_reason"]))
            else:
                rec = spotcheck(d, a.name, a.ok, a.note)
                print("spot check: %d of %d confirmed" % (sum(s["ok"] == "yes" for s in rec["spotcheck"]), len(rec["spotcheck"])))
        elif a.cmd == "stage":
            stage(d, a.name)
            rec = run_record(d); st = rec["stages"]; print("noted %s (%d min since start)" % (a.name, (max(st.values()) - min(st.values())) // 60))
        elif a.cmd == "rate":
            rate(d, a.score, a.note)
            print("rated %d" % a.score)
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
