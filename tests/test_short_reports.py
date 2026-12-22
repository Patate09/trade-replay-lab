"""Verify the concise views from both folders without a journal, account or data feed."""
import json
import subprocess
import sys
from unittest.mock import patch

from base import Local, ROOT, SKILL
from company_html import FLAGS
from short_reports import EN_FLAGS, company_lines, rehearsal_lines
from run import execute, parser


class ShortReports(Local):
    def invoke(self, *args, skill=True, status=0):
        cmd = SKILL/"scripts/run.py" if skill else ROOT/"replay.py"
        proc = subprocess.run([sys.executable, "-B", "-S", str(cmd), *args], input=b"", cwd=self.d,
                              timeout=20, capture_output=True)
        self.assertEqual(proc.returncode, status, proc.stderr)
        self.assertFalse(list(self.d.iterdir()))
        return (proc.stdout + proc.stderr).decode("utf-8").replace("\r\n", "\n").strip()

    def test_company_summary_explains_what_is_missing_without_guessing_a_percentage(self):
        full = json.loads(self.invoke("companies", "--demo"))
        self.assertFalse(full["expansion_approved"])
        self.assertEqual(full["coverage"]["intraday_verified"], 0)
        self.assertEqual(set(FLAGS), set(EN_FLAGS))
        bad_period = next(c for c in full["cards"] if c["issuer"]["id"] == "PAPER-E")
        self.assertIsNone(bad_period["metrics"]["growth_pct"]["value"])
        self.assertEqual(bad_period["metrics"]["margin_pct"]["value"], "15")
        for lang in ("fr", "en"):
            text = self.invoke("companies", "--demo", "--summary", lang, "--issuer", "PAPER-E", skill=lang == "fr")
            self.assertEqual(text, "\n".join(company_lines(full, lang, "PAPER-E")))
            self.assertIn((FLAGS if lang == "fr" else EN_FLAGS)["noncomparable_period"], text)
            self.assertIn("PAPER-E", text)
            self.assertNotIn("PAPER-A", text)
            for key in ("current", "prior"):
                period = bad_period[key]
                source = bad_period["sources"][period["source"]]
                for field in (period["start"], period["end"], source["published_at"], source["collected_at"]):
                    self.assertIn(field, text)
            self.assertIn("15 %", text)

    def test_unknown_issuer_cannot_silently_return_the_first_card_or_write_a_report(self):
        for opts in (("--issuer", "PAPER-A"), ("--summary", "fr", "--issuer", "PRIVATE-MARKER"),
                     ("--issuer", "PAPER-A", "--summary", "en", "--out", "cards")):
            reply = self.invoke("companies", "--demo", *opts, status=2)
            self.assertNotIn("PRIVATE-MARKER", reply)
            self.assertNotIn("SYNTHETIC", reply)

    def test_changed_currency_is_not_mistaken_for_comparable_growth(self):
        data = execute(parser().parse_args(["companies", "--demo"]))
        card = next(c for c in data["cards"] if "currency_change" in c["flags"])
        self.assertIsNone(card["metrics"]["growth_pct"]["value"])
        card["issuer"]["name"] = "PRIVATE-MARKER"
        text = "\n".join(company_lines(data, "en", card["issuer"]["id"]))
        self.assertIn(EN_FLAGS["currency_change"], text)
        self.assertNotIn("PRIVATE-MARKER", text)
        counts = data["coverage"]
        self.assertIn(f"{counts['metrics_available']}/{counts['metric_slots']}", text)

    def test_rehearsal_separates_the_target_stop_and_execution_and_has_no_journal(self):
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            data = execute(parser().parse_args(["rehearse"]))
        self.assertFalse(data["accepted"] or data["journal_written"])
        self.assertEqual(data["result"]["cause"], "gap")
        self.assertLess(data["result"]["net"], data["before"]["sizing"]["stop_net"])
        self.assertEqual(data["before"]["sizing"]["quantity"], 4)
        self.assertNotAlmostEqual(data["result"]["net"], data["before"]["sizing"]["gap_5_net"])
        for lang in ("fr", "en"):
            view = self.invoke("rehearse", "--summary", lang, skill=lang == "en")
            self.assertEqual(view, "\n".join(rehearsal_lines(data, lang)))
            amount = f"{abs(data['result']['net']):.2f}"
            self.assertIn(amount.replace(".", ",") if lang == "fr" else amount, view)
            self.assertIn(data["state"], view)
            self.assertIn("SYNTHETIC", view)
            self.assertIn(data["before"]["timezone"], view)

    def test_series_reaches_both_entrypoints_without_persistence(self):
        for command in ("serie", "series"):
            result = json.loads(self.invoke(command, "--demo", "--json", skill=command == "serie"))
            self.assertTrue(result["synthetic"] and result["paper_only"])
            self.assertEqual((result["positive_gross"], result["positive_net"], result["ties"]), (3, 1, 1))
            self.assertEqual((result["gross"], result["costs"], result["net"]), (6, 16, -10))
            self.assertEqual(result["max_drawdown"], 14)
            output = self.invoke(command, "--demo", skill=command != "serie")
            self.assertIn(result["tariff"]["id"], output)
            self.assertIn(result["tariff"]["url"], output)
