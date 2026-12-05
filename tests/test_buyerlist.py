import csv
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import buyerlist as bl  # noqa: E402


def company(i, industry="Dental", niche="ortho", size="2-10", fit="fit", source="Google Maps: dentists", **over):
    r = {"name": "Co %d" % i, "website": "https://co%d.com" % i, "industry": industry, "niche": niche,
         "size_band": size, "size_evidence": "team page", "decider_role": "office manager", "source": source,
         "fit": fit, "fit_reason": "hiring for this", "evidence_url": "https://co%d.com/jobs" % i}
    r.update(over)
    return r


def write_list(path, rows):
    with open(path, "w", newline="") as fh:
        fields = list(bl.COMPANY_FIELDS) + sorted({k for r in rows for k in r} - set(bl.COMPANY_FIELDS))
        w = csv.DictWriter(fh, fieldnames=fields, restval="")
        w.writeheader()
        w.writerows(rows)


class Brief(unittest.TestCase):
    def test_brief_carries_the_bar_and_columns(self):
        t = bl.brief("dental bookkeeping", "dental practices", "which size to start with", "Acme Dental", 150)
        self.assertIn("At least 150 real", t)
        self.assertIn(",".join(bl.BRIEF_COLUMNS), t)
        self.assertIn("Acme Dental", t)
        self.assertIn("who decides and signs", t)
        self.assertIn("none seen", t)
        self.assertNotIn("customers or close to it", bl.brief("a", "b", "c"))


class Check(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "companies.csv")

    def test_refuses_short_list_unless_told(self):
        write_list(self.path, [company(i) for i in range(20)])
        with self.assertRaises(bl.ListError):
            bl.load_companies(self.path)
        self.assertEqual(len(bl.load_companies(self.path, 20)), 20)

    def test_refuses_missing_evidence_duplicates_and_bad_bands(self):
        write_list(self.path, [company(1, evidence_url=""), company(2), company(3, website="www.co2.com/x"),
                               company(4, size="medium")])
        with self.assertRaises(bl.ListError) as e:
            bl.load_companies(self.path, 0)
        msg = str(e.exception)
        for part in ("evidence_url", "same website", "size_band"):
            self.assertIn(part, msg)

    def test_a_no_needs_no_link(self):
        write_list(self.path, [company(1, fit="no", evidence_url="")])
        self.assertEqual(len(bl.load_companies(self.path, 0)), 1)

    def test_metrics_and_weak_spots(self):
        write_list(self.path, [company(i) for i in range(10)] + [company(20 + i, fit="no") for i in range(5)])
        rows = bl.load_companies(self.path, 0)
        m = bl.list_metrics(rows)
        self.assertEqual((m["companies"], m["fit"], m["no"], m["source_types"]), (15, 10, 5, 1))
        self.assertIn("only 1 kinds of source", bl.check_md(rows))

    def test_shortcuts_are_flagged(self):
        rows = [company(i, evidence_url="https://co%d.com" % i) for i in range(5)] + \
               [company(9, fit_reason="funding date from a search snippet")]
        write_list(self.path, rows)
        loaded = bl.load_companies(self.path, 0)
        m = bl.list_metrics(loaded)
        self.assertEqual((m["homepage_evidence_pct"], m["shortcut_rows"]), (83, 1))
        md = bl.check_md(loaded)
        self.assertIn("homepage as evidence", md)
        self.assertIn("search snippet", md)
        self.assertIn("never judge from a search-result snippet", bl.brief("a", "b", "c").lower().replace("never judge from a search-result snippet or a page title", "never judge from a search-result snippet"))


class V040(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "companies.csv")

    def test_source_kinds_count_kinds_not_labels(self):
        for src, kind in [("Clay customer story", "customer page"), ("Case study: Klue", "customer page"),
                          ("Job post: Ashby", "job post"), ("YC directory", "directory"),
                          ("Product Hunt discussion", "forum or community"), ("Funding announcement", "funding news"),
                          ("Own site", "own site"), ("directory: Google Maps dentists", "directory"), ("zzz", "other")]:
            self.assertEqual(bl.source_kind(src), kind, src)
        rows = [company(i, source=s) for i, s in enumerate(["Clay customer story", "Unify customer story",
                                                             "Case study", "Job post: x", "YC directory"])]
        self.assertEqual(bl.list_metrics(rows)["source_types"], 3)

    def test_stale_and_undated_evidence_flagged(self):
        now = time.mktime((2026, 12, 3, 0, 0, 0, 0, 0, -1))
        rows = [company(1, evidence_date="2024-10"), company(2, evidence_date="2026-11"), company(3, evidence_date="undated")]
        m = bl.list_metrics(rows, today=now)
        self.assertEqual((m["stale_evidence"], m["undated_evidence_pct"]), (1, 33))

    def test_evidence_date_column_is_optional_and_kept(self):
        rows = [company(i) for i in range(3)]
        rows[0]["evidence_date"] = "2026-01"
        with open(self.path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=bl.COMPANY_FIELDS + ("evidence_date",), restval="")
            w.writeheader(); w.writerows(rows)
        loaded = bl.load_companies(self.path, 0)
        self.assertEqual(loaded[0]["evidence_date"], "2026-01")
        self.assertIn("evidence_date", bl.brief("a", "b", "c"))

    def test_unreadable_spotcheck_is_unknown_not_failed(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(bl.ListError):  # nothing picked yet
            bl.spotcheck(d, "A", "yes")
        rec = bl.run_record(d); rec["spotcheck_picked"] = ['A', 'B', 'C']; bl.save_record(d, rec)
        bl.spotcheck(d, "a", "yes"); bl.spotcheck(d, "B", "unknown", "needs a browser")
        rec = bl.run_record(d)
        self.assertEqual(bl._pct_ok(rec["spotcheck"]), 100)
        self.assertEqual(bl.spotcheck_line(rec["spotcheck"]), "spot check: 1 of 1 confirmed; 1 could not be read (unknown, not failed)")
        with self.assertRaises(bl.ListError):
            bl.spotcheck(d, "C", "maybe")
        with self.assertRaises(bl.ListError):  # not one of the picked companies
            bl.spotcheck(d, "Not A Company", "yes")


class Groups(unittest.TestCase):
    def test_groups_by_industry_niche_size_and_skip_noes(self):
        rows = [company(i) for i in range(4)] + [company(10 + i, size="51-200") for i in range(2)] + \
               [company(20 + i, fit="no") for i in range(5)]
        big, small = bl.clusters(rows)
        self.assertEqual([(g["cluster"], g["companies"], g["contact_role"]) for g in big],
                         [("Dental / 2-10", 4, "office manager")])
        self.assertEqual(big[0]["decider_role"], "office manager")
        self.assertEqual([g["companies"] for g in small], [2])

    def test_unique_niches_and_unknown_sizes_still_group(self):
        rows = [company(i, niche="niche %d" % i, size="unknown") for i in range(5)] + [company(9, size="2-10")]
        big, _ = bl.clusters(rows)
        self.assertEqual([(g["cluster"], g["companies"]) for g in big], [("Dental / sizes mostly unknown", 6)])

    def test_label_writes_segments_and_groups_by_them(self):
        d = tempfile.mkdtemp()
        path, lab = os.path.join(d, "c.csv"), os.path.join(d, "s.json")
        write_list(path, [company(i, industry="Ind %d" % i) for i in range(4)] + [company(9, fit="no")])
        with open(lab, "w") as fh:
            json.dump({"Co %d" % i: "Local-services AI agents" for i in range(4)}, fh)
        segs = bl.label(path, lab)
        self.assertEqual(dict(segs), {"Local-services AI agents": 4})
        self.assertTrue(os.path.exists(os.path.join(d, "c.before-label.csv")))  # original kept
        big, _ = bl.clusters(bl.load_companies(path, 0))
        self.assertEqual(big[0]["segment"], "Local-services AI agents")
        with open(lab, "w") as fh:
            json.dump({"Co 0": "x"}, fh)
        with self.assertRaises(bl.ListError):
            bl.label(path, lab)


class V050(unittest.TestCase):
    """Several people per company, a buying signal, what they use today, and optional company details."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "companies.csv")

    def test_old_lists_with_contact_role_still_load(self):
        rows = [company(i) for i in range(3)]
        for r in rows:
            r["contact_role"] = r.pop("decider_role")
        write_list(self.path, rows)
        loaded = bl.load_companies(self.path, 0)
        self.assertEqual(loaded[0]["decider_role"], "office manager")
        self.assertIn("only 0% of fits and maybes name two or more people", bl.check_md(loaded))

    def test_roles_signals_and_current_solution_are_measured(self):
        rows = [company(i, champion_role="dentist owner", user_role="office manager",
                        signal="hiring: office manager job post (2026-10)", current_solution="in house")
                for i in range(6)] + [company(10 + i, signal="none seen", current_solution="unknown") for i in range(4)]
        write_list(self.path, rows)
        loaded = bl.load_companies(self.path, 0)
        m = bl.list_metrics(loaded)
        self.assertEqual((m["decider_role_pct"], m["two_roles_pct"], m["signal_pct"], m["current_solution_pct"]),
                         (100, 60, 60, 60))
        self.assertEqual(bl.roles_of(loaded[0]), ["office manager", "dentist owner"])  # repeat counted once
        md = bl.check_md(loaded)
        self.assertIn("60% have a buying signal", md)
        self.assertIn("Signals: hiring 6", md)

    def test_signal_kinds(self):
        for sig, kind in [("funding: raised $4M seed (2026-09)", "funding"), ("Hiring a Head of Growth", "hiring"),
                          ("new CMO appointed in October", "new leader"), ("posted on LinkedIn about churn", "public post"),
                          ("switched from Ahrefs to Semrush", "tool change"), ("started Meta ads in Nov", "ads"),
                          ("opened a third location", "growth"), ("none seen", ""), ("", ""), ("something else", "other")]:
            self.assertEqual(bl.signal_kind(sig), kind, sig)

    def test_groups_show_people_signals_and_tools(self):
        rows = [company(i, champion_role="dentist owner", signal="hiring: front desk (2026-11)",
                        current_solution="spreadsheet" if i < 3 else "rival: eAssist") for i in range(4)]
        big, _ = bl.clusters(rows)
        g = big[0]
        self.assertEqual((g["decider_role"], g["champion_role"], g["with_signal"], g["signals"]),
                         ("office manager", "dentist owner", 4, "hiring 4"))
        self.assertEqual(g["current_solutions"], ["spreadsheet 3", "eAssist 1"])
        for text, kind in [("in house: own platform", "in house"), ("rival: Klue (since 2022)", "Klue"),
                           ("Crayon (own blog)", "Crayon"), ("unknown (no tool seen)", ""),
                           ("Semrush and DataForSEO listed", "Semrush and DataForSEO"), ("agency: Acme", "an agency")]:
            self.assertEqual(bl.solution_kind(text), kind, text)
        self.assertEqual(g["contact_role"], "office manager")  # older readers of handoff.json
        self.assertIn("who pushes for it", bl.clusters_md(big, []))

    def test_details_are_optional_and_kept_through_label(self):
        rows = [company(i, country="US", founded="2015", stage="bootstrapped") for i in range(3)]
        write_list(self.path, rows)
        lab = os.path.join(self.dir, "s.json")
        with open(lab, "w") as fh:
            json.dump({"Co %d" % i: "Dental groups" for i in range(3)}, fh)
        bl.label(self.path, lab)
        loaded = bl.load_companies(self.path, 0)
        self.assertEqual((loaded[0]["country"], loaded[0]["stage"], loaded[0]["segment"]),
                         ("US", "bootstrapped", "Dental groups"))
        self.assertEqual(bl.list_metrics(loaded)["details_pct"], 100)


class Enrich(unittest.TestCase):
    """The second look: people, signal and what they use today, for the groups the founder picks."""
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "companies.csv")
        rows = [company(i, segment="Dental groups") for i in range(5)] + \
               [company(10, segment="Dental groups", fit="maybe")] + \
               [company(11, segment="Dental groups", champion_role="owner", signal="none seen", current_solution="in house")] + \
               [company(20 + i, segment="Vets") for i in range(3)] + [company(30, segment="Dental groups", fit="no")]
        write_list(self.path, rows)

    def test_pick_only_chosen_groups_with_gaps_fits_first(self):
        rows = bl.load_companies(self.path, 0)
        picked = bl.enrich_pick(rows, ["dental groups"], top=4)
        self.assertEqual([r["name"] for r in picked], ["Co 0", "Co 1", "Co 2", "Co 3"])
        names = [r["name"] for r in bl.enrich_pick(rows, ["Dental groups"])]
        self.assertNotIn("Co 11", names)  # already looked at: nothing missing
        self.assertNotIn("Co 30", names)  # a no
        self.assertEqual(names[-1], "Co 10")  # maybes after fits
        with self.assertRaises(bl.ListError):
            bl.enrich_pick(rows, ["Dentists"])

    def test_merge_fills_people_and_signal_and_keeps_verdicts(self):
        filled = os.path.join(self.dir, "filled.csv")
        with open(filled, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["name", "website", "champion_role", "signal", "current_solution",
                                               "size_band", "size_evidence", "fit"])
            w.writeheader()
            w.writerow({"name": "Co 0", "website": "co0.com", "champion_role": "dentist owner",
                        "signal": "hiring: office manager (2026-11)", "current_solution": "spreadsheet",
                        "size_band": "51-200", "size_evidence": "estimate: 3 locations", "fit": "no"})
            w.writerow({"name": "Elsewhere", "website": "nothere.com"})
        self.assertEqual(bl.enrich_merge(self.path, filled), (1, 1))
        r = bl.load_companies(self.path, 0)[0]
        self.assertEqual((r["champion_role"], r["signal"], r["current_solution"], r["fit"], r["segment"]),
                         ("dentist owner", "hiring: office manager (2026-11)", "spreadsheet", "fit", "Dental groups"))
        self.assertEqual(r["size_band"], "2-10")  # a known size is kept; only unknown sizes are filled
        self.assertEqual(bl.main(["--dir", self.dir, "enrich", "--list", self.path, "--merge", filled]), 0)

    def test_brief_allows_size_estimates_and_drops_revenue(self):
        t = bl.brief("a", "b", "c")
        self.assertIn('"estimate:"', t)
        self.assertIn("Better Business Bureau", t)
        self.assertNotIn("revenue", t.lower())


class RunRecord(unittest.TestCase):
    def test_stages_spotcheck_rating_and_summary(self):
        d = tempfile.mkdtemp()
        bl.stage(d, "start", now=1000)
        bl.stage(d, "grouped", now=1000 + 60 * 42)
        rec = bl.run_record(d); rec["spotcheck_picked"] = ['Co 1', 'Co 2']; bl.save_record(d, rec)
        bl.spotcheck(d, "Co 1", "yes")
        bl.spotcheck(d, "Co 2", "no", "closed")
        bl.spotcheck(d, "Co 2", "yes")  # re-checked: replaces, never double counts
        bl.rate(d, 4, "useful")
        rec = bl.run_record(d)
        rec["mode"] = "deep_research"
        rec["metrics"]["companies"] = 210
        bl.save_record(d, rec)
        self.assertEqual(rec["version"], bl.version())
        out = bl.summary([d])
        self.assertIn("| %s | deep_research | 1 | 210 |" % bl.version(), out)
        self.assertIn("| 100 | 42 | 4 |", out)
        with self.assertRaises(bl.ListError):
            bl.rate(d, 9)

    def test_spotcheck_pick_only_fits_and_handoff(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "companies.csv")
        write_list(path, [company(i) for i in range(15)] + [company(50 + i, fit="maybe") for i in range(5)])
        rows = bl.load_companies(path, 0)
        picked = bl.spotcheck_pick(rows, seed=1)
        self.assertEqual(picked, bl.spotcheck_pick(rows, seed=1))
        self.assertEqual(len(picked), 15)  # 10 to check + 5 spares
        self.assertTrue(all(r["fit"] == "fit" for r in picked))
        self.assertEqual(bl.main(["--dir", d, "clusters", "--list", path]), 0)
        h = bl.handoff(d)
        self.assertEqual(h["groups"][0]["companies"], 20)
        self.assertTrue(os.path.exists(os.path.join(d, "handoff.json")))


if __name__ == "__main__":
    unittest.main()
