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
         "size_band": size, "size_evidence": "team page", "contact_role": "office manager", "source": source,
         "fit": fit, "fit_reason": "hiring for this", "evidence_url": "https://co%d.com/jobs" % i}
    r.update(over)
    return r


def write_list(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=bl.COMPANY_FIELDS)
        w.writeheader()
        w.writerows(rows)


class Brief(unittest.TestCase):
    def test_brief_carries_the_bar_and_columns(self):
        t = bl.brief("dental bookkeeping", "dental practices", "which size to start with", "Acme Dental", 150)
        self.assertIn("At least 150 real", t)
        self.assertIn(",".join(bl.COMPANY_FIELDS), t)
        self.assertIn("Acme Dental", t)
        self.assertIn("who at that company would buy", t)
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
        bl.spotcheck(d, "A", "yes"); bl.spotcheck(d, "B", "unknown", "needs a browser")
        rec = bl.run_record(d)
        self.assertEqual(bl._pct_ok(rec["spotcheck"]), 100)
        self.assertEqual(bl.spotcheck_line(rec["spotcheck"]), "spot check: 1 of 1 confirmed; 1 could not be read (unknown, not failed)")
        with self.assertRaises(bl.ListError):
            bl.spotcheck(d, "C", "maybe")


class Groups(unittest.TestCase):
    def test_groups_by_industry_niche_size_and_skip_noes(self):
        rows = [company(i) for i in range(4)] + [company(10 + i, size="51-200") for i in range(2)] + \
               [company(20 + i, fit="no") for i in range(5)]
        big, small = bl.clusters(rows)
        self.assertEqual([(g["cluster"], g["companies"], g["contact_role"]) for g in big],
                         [("Dental / 2-10", 4, "office manager")])
        self.assertEqual([g["companies"] for g in small], [2])

    def test_unique_niches_and_unknown_sizes_still_group(self):
        rows = [company(i, niche="niche %d" % i, size="unknown") for i in range(5)] + [company(9, size="2-10")]
        big, _ = bl.clusters(rows)
        self.assertEqual([(g["cluster"], g["companies"]) for g in big], [("Dental / sizes mostly unknown", 6)])

    def test_label_writes_segments_and_groups_by_them(self):
        d = tempfile.mkdtemp()
        path, lab = os.path.join(d, "c.csv"), os.path.join(d, "s.json")
        write_list(path, [company(i, industry="Ind %d" % i) for i in range(4)] + [company(9, fit="no")])
        json.dump({"Co %d" % i: "Local-services AI agents" for i in range(4)}, open(lab, "w"))
        segs = bl.label(path, lab)
        self.assertEqual(dict(segs), {"Local-services AI agents": 4})
        big, _ = bl.clusters(bl.load_companies(path, 0))
        self.assertEqual(big[0]["segment"], "Local-services AI agents")
        json.dump({"Co 0": "x"}, open(lab, "w"))
        with self.assertRaises(bl.ListError):
            bl.label(path, lab)


class RunRecord(unittest.TestCase):
    def test_stages_spotcheck_rating_and_summary(self):
        d = tempfile.mkdtemp()
        bl.stage(d, "start", now=1000)
        bl.stage(d, "grouped", now=1000 + 60 * 42)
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
        self.assertIn("| %s | deep_research | 1 | 210.0 |" % bl.version(), out)
        self.assertIn("| 100.0 | 42.0 | 4.0 |", out)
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
