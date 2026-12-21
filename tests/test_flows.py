from base import Local, ROOT
import csv
import gzip
import json
import sys
import subprocess
from unittest.mock import patch

from batch import run, job_seed
from common import Problem, strictly_json, save
from engine import outcome, verify_report
from evidence import events
from paper import decision, check_after
from report import html_report
from sample import files, example_window, sample_plan
from sources import get_reference, get_chart, get_news
from tape import capsule
from universe import screen


class Interface(Local):
    def invoke(self, *args, fail=False):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "replay.py"), *map(str, args)],
            cwd=self.d,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 2 if fail else 0, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_demo_runs_in_empty_directory(self):
        r = self.invoke("demo", "--paths", "500", "--validation", "0", "--tape", "--out", "here")
        x = strictly_json(self.d / "here/report.json")
        self.assertEqual(json.loads(r.stdout)["id"], verify_report(x)["id"])
        self.assertIn("Données fictives", (self.d / "here/report.html").read_text(encoding="utf-8"))
        self.assertTrue(strictly_json(self.d / "here/bars.json")["synthetic"])

    def test_demo_equivalent_to_csv(self):
        self.invoke("sample", "--out", ".")
        self.invoke("demo", "--paths", "260", "--out", "a")
        self.invoke("test", "--plan", "plan.json", "--bars", "bars.csv", "--paths", "260", "--out", "b")
        a, b = [strictly_json(self.d / dir / "report.json") for dir in ("a", "b")]
        for k in ("window_hash", "levels", "curve", "sim", "history"):
            self.assertEqual(a[k], b[k])

    def test_wrong_seed_or_unknown_plan_fail_cleanly(self):
        self.invoke("demo", "--seed", "-1", "--out", "a", fail=True)
        s = sample_plan()
        s["account_token"] = "not-a-real-token"
        save(self.d / "plan.json", s)
        self.invoke("test", "--plan", "plan.json", "--bars", "none.csv", "--out", "a", fail=True)
        self.assertFalse((self.d / "a/report.json").exists())

    def test_strict_json(self):
        for s in ('{"date":"1","date":"2"}', '{"x":NaN}'):
            (self.d / "invalid").write_text(s)
            with self.assertRaises(Problem):
                strictly_json(self.d / "invalid")

    def test_cli_failure_when_file_missing(self):
        self.invoke("reference", "--chart", "missing.gz", "--out", "none", fail=True)

    def test_html_escapes_issuer_and_headlines(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=0)
        doc["evidence"]["items"] = [
            {
                "title": "<script>alert(1)</script>",
                "source": "https://example.org",
                "published": "2024-01-17 10:00",
            }
        ]
        html = html_report(doc)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)

    def test_no_balances_in_tape(self):
        w, p = example_window()
        raw = json.dumps(capsule(w, p))
        for key in ["cash", "quantity", "limits", "reserve", "max_investment", "daily_remaining"]:
            self.assertNotIn('"' + key + '"', raw)


class Paper(Local):
    def setUp(self):
        super().setUp()
        w, p = example_window()
        self.doc = outcome(w, p, paths=200, validation=0, synthetic=True)
        self.path = self.d / "case.json"
        save(self.path, self.doc)

    def test_identifier_check(self):
        with self.assertRaises(Problem):
            decision(self.path, "other", "reject", self.d)
        self.doc["levels"]["stop"] = 1000.0
        save(self.path, self.doc)
        with self.assertRaises(Problem):
            decision(self.path, self.doc["id"], "reject", self.d)

    def test_blocked_accept_and_duplicate_reject(self):
        with self.assertRaises(Problem):
            decision(self.path, self.doc["id"], "accept", self.d)
        out = decision(self.path, self.doc["id"], "reject", self.d)
        self.assertTrue(out["paper_only"])
        with self.assertRaises(Problem):
            decision(self.path, self.doc["id"], "reject", self.d)

    def test_observe_only_after_cut(self):
        f = self.d / "b.csv"
        header = "symbol,date,time,open,high,low,close\n"
        f.write_text(header + "FICT,2025-03-03,10:10,1,1,1,1\n")
        self.assertEqual(check_after(self.doc, f)["status"], "waiting")
        f.write_text(header + "FICT,2025-03-03,10:20,1,1,1,1\n")
        with self.assertRaises(Problem):
            check_after(self.doc, f)
        f.write_text(header + "FICT,2025-03-03,10:15,92,95,90,94\n")
        result = check_after(self.doc, f)
        self.assertEqual((result["status"], result["price"]), ("stop", 92))


class Coverage(Local):
    def setUp(self):
        super().setUp()
        self.world = self.d / "data.csv"
        self.header = "Symbol,Name,country,price (USD),marketcap,kind\n"
        self.world.write_text(
            self.header + "AA,First,US,10,101,stock\n0234.HK,=danger,CN,35,10200,equity\n"
            "BB,Second,US,20,1200,etf\nCC,Third,US,0,500,common\n"
        )

    def test_directory_conservation_and_formula_neutralization(self):
        s, r = screen(self.world, "2025-05-01", self.d, watch=["aa", "DD"])
        self.assertEqual(s["symbols"], 4)
        self.assertEqual(s["usable"], 2)
        self.assertEqual(s["excluded"], 2)
        self.assertEqual(s["declared_equities"], 2)
        self.assertEqual(s["watch_missing"], ["DD"])
        self.assertIn("'=danger", (self.d / "universe.csv").read_text(encoding="utf-8-sig"))
        self.assertEqual(r[1]["symbol"], "0234.HK")
        self.assertFalse(s["live"])

    def test_duplicate_identity_is_not_silently_counted_twice(self):
        with self.assertRaises(Problem):
            screen(self.world, "2025-05-01", self.d, extra=[self.world])

    def test_mismatch_and_unverified(self):
        f = self.d / "sales.csv"
        f.write_text("Symbol,Name,country,price (USD),revenue_ttm\nAA,Other,US,10,2000\n")
        result, records = screen(self.world, "2025-05-01", self.d, sales=f)
        self.assertEqual(records[0]["reason"], "conflict")
        self.assertIsNone(records[0]["revenue_ttm_usd"])
        self.world.write_text(self.header + "EE,Corp,US,1,500,\n")
        s, _ = screen(self.world, "2025-05-01", self.d)
        self.assertEqual(s["unverified_types"], 1)
        self.assertEqual(s["declared_equities"], 0)

    def test_batch_accounts_for_missing(self):
        files(self.d, 4, 16)
        with (self.d / "manifest.csv").open("a") as f:
            f.write("LOST,test,2025-03-03,10:15\n")
        result = run(
            self.d / "bars.csv",
            self.d / "manifest.csv",
            self.d / "profiles.json",
            self.d,
            paths=100,
            synthetic=True,
        )
        self.assertEqual(result["states"]["MISSING"], 1)
        self.assertEqual(result["simulated"], 4)
        self.assertEqual(result["paths"], 400)
        self.assertEqual(sum(result["states"].values()), 5)
        self.assertFalse("PAPER" in result["states"])

    def test_workers_reproducible_gzip(self):
        files(self.d, 5, 16)
        args = (self.d / "manifest.csv", self.d / "profiles.json")
        (self.d / "comp.gz").write_bytes(gzip.compress((self.d / "bars.csv").read_bytes()))
        run(self.d / "comp.gz", *args, self.d / "a", paths=200, workers=1)
        run(self.d / "bars.csv", *args, self.d / "b", paths=200, workers=2)
        self.assertEqual((self.d / "a/results.csv").read_bytes(), (self.d / "b/results.csv").read_bytes())
        self.assertNotEqual(job_seed(1, "A"), job_seed(1, "B"))

    def test_non_contiguous_symbol_detected(self):
        files(self.d, 2, 16)
        with (self.d / "bars.csv").open("a") as f:
            f.write("FICT,2025-03-03,10:15,4,4,4,4,4\n")
        with self.assertRaises(Problem):
            run(self.d / "bars.csv", self.d / "manifest.csv", self.d / "profiles.json", self.d, paths=100)


class Evidence(Local):
    def test_publications_use_announcement_time_and_ignore_future(self):
        p = self.d / "e.csv"
        p.write_text(
            "symbol,published,kind,title,source,current,prior,event_date\n"
            "AA,2025-01-02 09:02,earnings,Sales,https://example.com,120,100,\n"
            "AA,2025-01-02 10:15,disclosure,Trade,https://example.com,,,2024-12-10\n"
            "AA,2025-01-02 10:16,news,Later news,https://example.com,,,\n"
            "BB,2025-01-01 10:00,halt,Other symbol,https://example.com,,,\n"
        )
        data = events(p, "AA", "2025-01-02", "10:15")
        self.assertEqual(data["excluded_future"], 1)
        self.assertEqual(data["items"][0]["delay_days"], 23)
        self.assertEqual(data["items"][1]["growth_pct"], 20)
        self.assertFalse(data["halt_on_date"])

    def test_halt_precludes_pass(self):
        p = self.d / "e.csv"
        p.write_text(
            "symbol,published,kind,title,source\nFICT,2025-03-03 10:00,halt,Pause,https://example.org/a\n"
        )
        w, config = example_window()
        doc = outcome(w, config, paths=200, validation=0, event_path=p)
        self.assertIn("halt", doc["blocks"])

    def test_unsafe_source_is_rejected(self):
        p = self.d / "e.csv"
        p.write_text("symbol,published,kind,title,source\nAA,2025-01-02 10:00,news,Text,file:///tmp/file\n")
        with self.assertRaises(Problem):
            events(p, "AA", "2025-01-02", "10:15")

    def test_untrusted_fixture_rejected(self):
        with patch("sources.read_url", return_value=b"unexpected"), self.assertRaises(Problem):
            get_reference(self.d / "market.gz")

    def test_public_chart_symbol_and_type(self):
        for sym, typ in (("AA", "ETF"), ("BB", "EQUITY")):
            meta = dict(symbol=sym, instrumentType=typ, dataGranularity="5m")
            fake = json.dumps({"chart": {"result": [{"meta": meta}]}}).encode()
            with patch("sources.read_url", return_value=fake), self.assertRaises(Problem):
                get_chart("AA", self.d / "chart")

    def test_rss_conservative_timestamp_rounding(self):
        doc = b"""<rss><channel><item><title>Profit</title><link>https://example.org/a</link>
        <pubDate>Mon, 03 Mar 2025 15:15:40 GMT</pubDate></item></channel></rss>"""
        with patch("sources.read_url", return_value=doc):
            get_news("FICT", "America/New_York", self.d / "news.csv")
        with (self.d / "news.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.DictReader(f))["published"], "2025-03-03 10:16")
        with patch("sources.read_url", return_value=b"<!DOCTYPE test>"), self.assertRaises(Problem):
            get_news("FICT", "UTC", self.d / "news.csv")
