"""Independent arithmetic and safety invariants for the cash-flow exercise."""
import contextlib
import io
import json
import random
import unittest
from datetime import date, timedelta
from fractions import Fraction
from unittest.mock import patch

from base import SKILL
from common import RELEASE
from fee_question import QuestionError
from paper_flows import DEMO, answer, calculate_flows
from run import CHECKS, main


def case(*rows, opening=1000, currency="EUR"):
    start = date(2026, 1, 1)
    return dict(currency=currency, opening=opening, start=start.isoformat(),
                rows=[dict(date=(start + timedelta(days=i)).isoformat(), value=v, flow=f)
                      for i, (v, f) in enumerate(rows, 1)])


def call(*args, raw=b""):
    out, err = io.StringIO(), io.StringIO()
    with io.TextIOWrapper(io.BytesIO(raw)) as stream, patch("sys.stdin", stream), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = main(args)
        except SystemExit as exc:
            status = exc.code
    return status, out.getvalue(), err.getvalue()


class FlowAccounting(unittest.TestCase):
    def test_deposit_masks_loss_in_two_languages(self):
        for command, word in (("apports", "versements"), ("flows", "deposits")):
            code, out, err = call(command, "--demo", "--json")
            self.assertEqual((code, err), (0, ""))
            r = json.loads(out)
            self.assertTrue(r["synthetic"] and r["paper_only"])
            self.assertFalse(r["forecast"])
            self.assertEqual(r["version"], RELEASE)
            self.assertEqual((r["opening"], r["closing"], r["change"], r["flows"]), (1000, 1430, 430, 500))
            self.assertEqual((r["net"], r["gross"], r["costs"]), (-70, None, None))
            self.assertEqual([x["net"] for x in r["rows"]], [-200, 130])
            self.assertEqual([x["return_pct"] for x in r["rows"]], [-20, 10])
            self.assertEqual((r["twr_pct"], r["max_drawdown_pct"]), (-12, 20))
            self.assertEqual((r["cash"]["closing"], r["cash"]["net"]), (1500, 0))
            self.assertEqual(r["shortfall"], 70)
            self.assertAlmostEqual(r["recovery_pct"], 70 / 1430 * 100)
            self.assertAlmostEqual(r["index_recovery_pct"], 12 / 88 * 100)
            code, out, err = call(command, "--demo")
            self.assertEqual((code, err), (0, ""))
            self.assertIn(word, out)
            self.assertIn("−70", out.splitlines()[0])
            self.assertIn("−12", out)
            self.assertIn("1430", out)
            self.assertNotIn("None", out)

    def test_costs_were_already_deducted_and_are_never_deducted_twice(self):
        data = case((800, 500), (1430, 0), currency="USD")
        for record, cost in zip(data["rows"], ("3.05", 2)):
            record["costs"] = cost
        r = calculate_flows(data)
        self.assertEqual((r["net"], r["gross"], r["costs"]), (-70, -64.95, 5.05))
        self.assertEqual(r["rows"][0]["gross"], -196.95)
        self.assertIn("USD", answer(r, "en"))
        self.assertIn("5,05", answer(r, "fr"))
        data["rows"][1].pop("costs")
        with self.assertRaises(QuestionError):
            calculate_flows(data)

    def test_withdrawals_at_end_and_profitable_money_losing_index(self):
        # +50%, then −40% on smaller capital. A fictional withdrawal is not a loss.
        a = calculate_flows(case((1500, -1000), (300, -300)))
        self.assertEqual((a["net"], a["closing"], a["twr_pct"]), (300, 0, -10))
        self.assertEqual(a["max_drawdown_pct"], 40)
        self.assertEqual(a["shortfall"], 0)
        self.assertEqual(a["recovery_pct"], 0)
        self.assertIsNone(a["cash"]["closing"])
        self.assertEqual(a["cash"]["unavailable_at"], "2026-01-03")
        self.assertIn("retrait impossible le 2026-01-03", answer(a, "fr"))
        # Non-fundable withdrawals must stay flagged after a later deposit.
        b = calculate_flows(case((1500, -1200), (300, 500)))
        self.assertIsNone(b["cash"]["net"])
        self.assertEqual(b["cash"]["unavailable_at"], "2026-01-02")
        self.assertIn("2026-01-02", answer(b, "en"))

    def test_zero_and_full_withdrawal_are_different(self):
        lost = calculate_flows(case((0, 0)))
        self.assertEqual((lost["net"], lost["twr_pct"], lost["max_drawdown_pct"]), (-1000, -100, 100))
        self.assertIsNone(lost["recovery_pct"])
        self.assertIsNone(lost["index_recovery_pct"])
        self.assertIn("impossible", answer(lost, "fr"))
        withdrawn = calculate_flows(case((1000, -1000)))
        self.assertEqual((withdrawn["net"], withdrawn["twr_pct"], withdrawn["max_drawdown_pct"]), (0, 0, 0))
        for rows in [((0, 500),), ((0, 500), (550, 0)), ((1000, -1000), (500, 0)), ((1000, -1001),)]:
            with self.subTest(rows=rows), self.assertRaises(QuestionError):
                calculate_flows(case(*rows))

    def test_late_deposit_and_flat_price_give_no_fake_profit(self):
        a = calculate_flows(case((1000, 200), (1200, -700), (500, 400)))
        self.assertEqual((a["change"], a["flows"], a["twr_pct"], a["net"]), (-100, -100, 0, 0))
        self.assertEqual(a["cash"]["closing"], 900)
        self.assertEqual(a["costs"], None)
        self.assertEqual(a["index_recovery_pct"], 0)
        outcome = calculate_flows(case((800, -800)))
        self.assertEqual(outcome["shortfall"], 200)
        self.assertIsNone(outcome["recovery_pct"])
        self.assertEqual(outcome["index_recovery_pct"], 25)
        self.assertIn("25", answer(outcome, "fr"))

    def test_random_cent_paths_with_exact_fraction_oracle(self):
        rng = random.Random(2804)
        for _ in range(125):
            rows, begins, ends = [], [10_000], []
            for __ in range(8):
                value = rng.randint(150, 50000)
                flow = rng.randint(-value+1, 5000)
                rows.append((f"{value/100:.2f}", f"{flow/100:.2f}"))
                ends.append(value)
                begins.append(value + flow)
            r = calculate_flows(case(*rows, opening="100.00"))
            self.assertEqual(r["net"], (sum(ends)-sum(begins[:-1]))/100)
            ix = [Fraction(1)]
            for a, b in zip(begins, ends):
                ix.append(ix[-1] * Fraction(b, a))
            deep = max(1 - hi2 / hi1 for i, hi1 in enumerate(ix) for hi2 in ix[i:])
            self.assertEqual(r["twr_pct"], float((ix[-1] - 1) * 100))
            self.assertEqual(r["max_drawdown_pct"], float(100 * deep))

    def test_invalid_or_unrepresentable_amounts_dates_and_extra_fields(self):
        for value in (True, None, "", ".", " 1", "1.001", "0.", "5%", "1e2", "1,000", "1_000",
                      "Infinity", "NaN", "-1", 1_000_000_001, 10**150, {}, []):
            with self.subTest(value=value), self.assertRaises(QuestionError):
                calculate_flows(case((value, 0)))
        for data in ({}, {**DEMO, "account_number": "PRIVATE"}, {**DEMO, "currency": []},
                     {**DEMO, "currency": "JPY"}, {**DEMO, "start": "2026-02-31"}, {**DEMO, "start": None},
                     {**DEMO, "rows": []}, {**DEMO, "rows": [None]}, {**DEMO, "rows": "bad"},
                     {**DEMO, "rows": list(reversed(DEMO["rows"]))}, {**DEMO, "rows": DEMO["rows"][:1]*2},
                     case((100, 0), opening=0), case(*[(1000, 0)] * 25),
                     {**DEMO, "rows": [{**DEMO["rows"][0], "balance": 0}]}):
            with self.subTest(data=data), self.assertRaises(QuestionError):
                calculate_flows(data)

    def test_fraction_of_a_cent_is_never_labelled_total_loss(self):
        for data in (case(("0.01", 0), opening=100_000),
                     case(("0.01", "999999999.99"), ("0.01", 0), opening=1_000_000_000)):
            r = calculate_flows(data)
            self.assertFalse(r["total_loss"])
            self.assertGreater(r["index_level"], 0)
            for row in r["rows"]:
                self.assertGreater(row["index_level"], 0)
            self.assertIn("> −100", answer(r, "en"))
            self.assertIn("< 100", answer(r, "fr"))
        r = calculate_flows(case((0, 0)))
        self.assertTrue(r["total_loss"])
        self.assertEqual(r["index_level"], 0)
        self.assertNotIn("> −100", answer(r, "fr"))

    def test_money_result_and_return_to_peak_are_distinct(self):
        r = calculate_flows(case((500, 0), (1000, 0)))
        self.assertEqual((r["max_drawdown_pct"], r["index_recovery_pct"]), (50, 0))
        self.assertNotIn("combler la perte", answer(r, "fr"))
        self.assertIn("dernier niveau", answer(r, "fr"))
        self.assertIn("last index level", answer(r, "en"))

    def test_misordered_cli_flags_do_not_echo_free_text(self):
        for cmd in ("frais", "fee-check", *CHECKS):
            for args in (("--json", cmd, "--stdin", "PRIVATE-MARKER"), ("--PRIVATE-MARKER", cmd, "--demo")):
                with self.subTest(cmd=cmd, prefix=args[0]):
                    code, out, err = call(*args)
                    self.assertEqual(code, 2)
                    self.assertNotIn("PRIVATE-MARKER", out + err)
                    self.assertIn(cmd + " --help", err)

    def test_json_privacy_and_fail_closed(self):
        for cmd in ("apports", "flows"):
            for raw in (b'{"PRIVATE":1}', b'{"value":"PRIVATE", "value":0}', b"[\xff]", b" " * 8193,
                        b'{"opening":1e4}', b'{"opening": NaN}'):
                status, out, err = call(cmd, "--stdin", "--json", raw=raw)
                self.assertEqual((status, err), (2, ""))
                self.assertEqual(json.loads(out)["state"], "INCOMPLETE")
                self.assertNotIn("PRIVATE", out)
            status, out, err = call(cmd, "--stdin", "--PRIVATE")
            self.assertEqual(status, 2)
            self.assertNotIn("PRIVATE", out + err)
            status, out, err = call(cmd, "--stdin", "--json", raw=json.dumps(DEMO).encode())
            self.assertEqual((status, err), (0, ""))
            self.assertFalse(json.loads(out)["synthetic"])
