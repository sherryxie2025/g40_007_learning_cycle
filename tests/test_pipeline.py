"""Run with:  python3 -m unittest discover -s tests -v   (from the repository root)."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import fetch  # noqa: E402
from src.build_log import build  # noqa: E402
from src.compare import compare  # noqa: E402
from src.dates import parse_date  # noqa: E402
from src.extract import Extraction, extract_all, load_config  # noqa: E402
from src.indicators import load_queries, run_all, run_query  # noqa: E402


class TestDates(unittest.TestCase):
    def test_month_precision_bounds(self):
        d = parse_date("2016-08")
        self.assertEqual((d.lo.isoformat(), d.hi.isoformat(), d.precision),
                         ("2016-08-01", "2016-08-31", "month"))

    def test_text_dates(self):
        self.assertEqual(parse_date("Dec 13, 2016").lo.isoformat(), "2016-12-13")
        self.assertEqual(parse_date("July 8, 2016").lo.isoformat(), "2016-07-08")


def synthetic_log(tmp: Path):
    """A second, made-up cycle to check the queries have no G40_007-specific logic."""
    ex = Extraction()
    src_p = {"source_id": "SYN_P", "kind": "paper"}
    src_r = {"source_id": "SYN_R", "kind": "registry"}
    ex.obj("EVAL_SYN", "SYN_1", "evaluation", "synthetic trial", None, design_tier="RCT", role="primary")
    for etype, src, date, basis in [
        ("develop_validate", src_p, "2019-01-01", "publication date of development/validation paper"),
        ("review", src_p, "2019-06-01", "IRB approval date stated in paper"),
        ("deploy_start", src_p, "2020-01-01", "trial period start stated in paper"),
        ("deploy_start", src_r, "2020-01", "registry actual study start date"),
        ("evaluation_end", src_p, "2020-12-31", "trial period end stated in paper"),
        ("disseminate", src_p, "2021-06-30", "journal e-publication date"),
        ("register", src_r, "2019-12-01", "registry first submitted date"),
    ]:
        ex.event("SYN_1", etype, src, "D", parse_date(date), basis, "synthetic")
    return ex


class TestQueries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        ex = extract_all()
        syn = synthetic_log(Path(cls.tmp.name))
        ex.events += syn.events
        ex.objects.update(syn.objects)
        cls.con = build(ex, Path(cls.tmp.name) / "log.sqlite")
        cls.res = {k: {r["cycle_id"]: r for r in v} for k, v in run_all(cls.con).items()}

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    def test_every_indicator_runs_for_every_cycle(self):
        for name in ("T1", "T2", "T3", "T4", "C1", "S1", "OBS"):
            self.assertIn("G40_007", self.res[name], name)
            self.assertIn("SYN_1", self.res[name], name)

    def test_t2_is_eval_start_to_eval_end(self):
        self.assertEqual(self.res["T2"]["G40_007"]["value"], 364)  # 2016-12-13 -> 2017-12-12
        self.assertNotEqual(self.res["T2"]["G40_007"]["value"], 158)  # old approval -> start
        self.assertEqual(self.res["T2"]["SYN_1"]["value"], 365)

    def test_interval_null_when_an_end_is_undated(self):
        t1 = self.res["T1"]["G40_007"]
        self.assertIsNone(t1["value"])
        self.assertEqual(t1["end_status"], "u/D")
        self.assertEqual(self.res["T1"]["SYN_1"]["value"], 365)

    def test_t3(self):
        self.assertEqual(self.res["T3"]["G40_007"]["value"], 1329)

    def test_t4_sign_and_registry_anchor(self):
        # registry start 2020-01 (month) minus registration 2019-12-01 -> positive (prospective)
        t4 = self.res["T4"]["SYN_1"]
        self.assertEqual((t4["precision_lo"], t4["precision_hi"]), (31, 61))
        self.assertGreater(self.res["T4"]["G40_007"]["value"], 0)

    def test_precision_interval_contains_point(self):
        for name in ("T2", "T3", "T4"):
            r = self.res[name]["G40_007"]
            self.assertLessEqual(r["precision_lo"], r["value"])
            self.assertLessEqual(r["value"], r["precision_hi"])
            self.assertLessEqual(r["envelope_lo"], r["precision_lo"])
            self.assertGreaterEqual(r["envelope_hi"], r["precision_hi"])

    def test_c1_s1(self):
        self.assertEqual(self.res["C1"]["G40_007"]["value"], "yes")
        self.assertEqual(self.res["S1"]["G40_007"]["value"], "yes")
        self.assertEqual(self.res["S1"]["SYN_1"]["value"], "unknown")

    def test_event_object_links_resolve(self):
        n = self.con.execute("SELECT COUNT(*) FROM event_object eo LEFT JOIN object o "
                             "USING (object_id) WHERE o.object_id IS NULL").fetchone()[0]
        self.assertEqual(n, 0)


class TestComparison(unittest.TestCase):
    def test_classes(self):
        with tempfile.TemporaryDirectory() as d:
            con = build(extract_all(), Path(d) / "log.sqlite")
            rows = {r["item"]: r for r in compare(con, run_all(con), "G40_007")}
            con.close()
        self.assertEqual(rows["T2"]["pipeline_vs_reference"], "agree")
        self.assertEqual(rows["T2"]["first_pass_vs_reference"], "definition")
        self.assertEqual(rows["T4"]["pipeline_vs_reference"], "definition")
        self.assertEqual(rows["T1"]["first_pass_vs_reference"], "observability")
        self.assertEqual(rows["S1"]["pipeline_vs_reference"], "more_evidence")
        self.assertEqual(rows["develop_validate"]["pipeline_vs_reference"], "agree")


class TestProvenance(unittest.TestCase):
    def test_raw_snapshot_matches_manifest(self):
        self.assertEqual(fetch.verify_manifest(), [])

    def test_every_source_has_extractor(self):
        from src.extract import EXTRACTORS
        self.assertEqual({s["source_id"] for s in load_config()["sources"]}, set(EXTRACTORS))


if __name__ == "__main__":
    unittest.main()
