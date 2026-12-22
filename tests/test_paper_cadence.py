"""Independently price fictional funded schedules and check the command boundary."""

import argparse
import contextlib
import io
import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from base import SKILL
from common import RELEASE
from paper_cadence import DEMO, answer, calculate_cadence, command, register
from test_fee_threshold import CENT, fee_at, first_recovery
from test_ticket_oracle import dated_schedules
from trade_brief import MAX_BYTES


def parse(*args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd", required=True))
    return parser.parse_args(args)


def request(data, name="rythme"):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    with io.TextIOWrapper(io.BytesIO(raw)) as stream, patch("sys.stdin", stream):
        return command(parse(name, "--stdin", "--json"))


def pair(price, budget, tariff="BOLERO-DE"):
    return dict(DEMO, months=2, group_months=2, monthly_quantity=1, unit_price=price,
                monthly_budget=budget, tariff=tariff)


class PaperCadence(unittest.TestCase):
    def test_demo_matches_dated_source_and_accounts_for_every_euro(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        source = book["sources"]["SAXO-BE"]
        for name, lang in (("rythme", "fr"), ("cadence", "en")):
            args = parse(name, "--demo")
            self.assertEqual(args.language, lang)
            self.assertFalse(args.json)
            with patch("socket.socket.connect", side_effect=AssertionError), \
                    patch("sqlite3.connect", side_effect=AssertionError):
                result = command(args)
            self.assertEqual(request(DEMO, name), {**result, "synthetic": False})
            self.assertEqual(result["version"], RELEASE)
            self.assertTrue(result["paper_only"] and result["synthetic"])
            self.assertFalse(result["forecast"])
            self.assertEqual((result["quantity"], result["total_budget"], result["gross_entry"]), (24, 1224, 1200))
            self.assertEqual((result["cost_difference"], result["max_wait_months"]), (16, 2))
            self.assertEqual((result["passive"]["capital"], result["passive"]["cash_net"]), (1224, 0))
            self.assertIsNone(result["passive"]["savings"])
            for key, orders, debit, left, after, net, level, before, at, exposure in (
                    ("monthly", 12, 1224, 0, 1198, -26, 51.09, -.08, .16, 132),
                    ("grouped", 4, 1208, 16, 1214, -10, 50.42, -.16, .08, 108)):
                p = result[key]
                self.assertEqual((p["orders"], p["debit"], p["cash_left"], p["credit"]), (orders, debit, left, 1198))
                self.assertEqual((p["final_cash"], p["gross"], p["costs"], p["net"]), (after, 0, -net, net))
                self.assertEqual((p["entry_commission"], p["exit_commission"]), (2 * orders, 2))
                self.assertEqual((p["break_even_price"], p["previous_tick"]["net"], p["at_break_even"]["net"]),
                                 (level, before, at))
                self.assertEqual((p["zero_value_net"], p["share_months"]), (-debit, exposure))
            text = answer(result, lang)
            for field in ("url", "effective_from", "consulted_on"):
                self.assertEqual(result["tariff"][field], source[field])
                self.assertIn(source[field], text)
            for phrase in (("0 à 2 mois", "51,09 €", "50,42 €", "Aucune prévision", "dates de valeur") if lang == "fr"
                           else ("0 to 2 months", "€51.09", "€50.42", "No forecast", "value dates")):
                self.assertIn(phrase, text)
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_each_contribution_arrives_before_its_month_end_and_carries_forward(self):
        grouped = calculate_cadence(DEMO)["grouped"]["schedule"]
        self.assertEqual([x["month"] for x in grouped if x["quantity"]], [3, 6, 9, 12])
        self.assertEqual([x["cash_left"] for x in grouped[:6]], [102, 204, 4, 106, 208, 8])
        self.assertEqual([x["shares_held"] for x in grouped[:6]], [0, 0, 6, 6, 6, 12])
        self.assertEqual([x["debit"] for x in grouped], [0, 0, 302] * 4)
        self.assertEqual([x["commission"] for x in grouped], [0, 0, 2] * 4)
        self.assertEqual(grouped[-1]["available"], 318)
        self.assertEqual(grouped[-1]["shares_held"], 24)

    def test_first_unfunded_order_blocks_both_summaries_and_never_uses_resale_cash(self):
        for data, name, month, step, available, required, gap in (
                (dict(DEMO, monthly_budget=0), "monthly", 1, "purchase", 0, 102, 102),
                (dict(DEMO, monthly_budget="101,99"), "monthly", 1, "purchase", 101.99, 102, .01),
                (pair(600, 605), "grouped", 2, "purchase", 1210, 1215, 5),
                (pair("2500.01", "2502.01", DEMO["tariff"]), "monthly", 1, "purchase", 2502.01, 2502.010008, .000008),
                (pair("0.01", "2.01", DEMO["tariff"]), "monthly", 2, "sale", 0, 1.98, 1.98)):
            with self.subTest(case=data):
                r = request(data)
                self.assertEqual((r["state"], r["reason"]), ("INCOMPLETE", "budget"))
                self.assertEqual((r["plan"], r["month"], r["stage"]), (name, month, step))
                self.assertEqual((r["available"], r["required"], r["shortfall"]), (available, required, gap))
                self.assertNotIn("monthly", r)
                self.assertNotIn("grouped", r)
                self.assertNotIn("cost_difference", r)
                self.assertIn(f"mois {month}", answer(r, "fr"))
                self.assertIn(f"month {month}", request(data, "cadence")["message"])
        funded = request(pair("0.01", "3.00", DEMO["tariff"]))["monthly"]
        self.assertEqual((funded["credit"], funded["cash_left"], funded["final_cash"]), (-1.98, 1.98, 0))

    def test_grouping_can_cost_more_or_change_nothing(self):
        r = calculate_cadence(pair(600, "607.50"))
        self.assertEqual((r["monthly"]["costs"], r["grouped"]["costs"], r["cost_difference"]), (25, 30, -5))
        equal = calculate_cadence(pair(3000, 3010, DEMO["tariff"]))
        self.assertEqual(equal["cost_difference"], 0)
        self.assertNotEqual(equal["monthly"]["share_months"], equal["grouped"]["share_months"])

    def test_fee_jump_above_first_recovery_and_different_bands_at_exit(self):
        r = calculate_cadence(pair(495, 510))
        a, b = r["monthly"], r["grouped"]
        self.assertEqual((a["exit_commission"], a["at_break_even"]["exit_commission"]), (5, 15))
        self.assertEqual((a["break_even_price"], b["break_even_price"]), (507.5, 500))
        self.assertEqual((b["later_loss"]["unit_price"], b["later_loss"]["net"]), (500.01, -9.98))
        self.assertIsNone(a["recovery"])
        self.assertNotIn("recovery", r)
        self.assertEqual((b["recovery"]["unit_price"], b["recovery"]["net"]), (505, 0))
        self.assertIn("Retour en perte", answer(r, "fr"))
        self.assertIn("Frais de nouveau couverts à 505,00 €", answer(r, "fr"))
        self.assertIn("Costs covered again at €505.00", answer(r, "en"))
        self.assertIn("exact start unknown", answer(r, "en"))
        precise = calculate_cadence(pair("1247.01", 1251, DEMO["tariff"]))
        self.assertEqual(precise["monthly"]["previous_tick"]["net"], -.000016)
        self.assertIn("−0,000016 €", answer(precise, "fr"))

    def test_schedule_ceiling_is_not_extrapolated(self):
        edge = request(pair(125000, 126000, "BOLERO-BRU"))
        self.assertEqual(edge["grouped"]["net"], -640)
        self.assertIsNone(edge["monthly"]["break_even_price"])
        self.assertIsNone(edge["grouped"]["previous_tick"])
        self.assertIsNone(edge["grouped"]["recovery"])
        self.assertIn("outside documented limits", answer(edge, "en"))
        above = request(pair("125000.01", 126000, "BOLERO-BRU"))
        self.assertEqual((above["state"], above["reason"]), ("INCOMPLETE", "range"))
        self.assertNotIn("monthly", above)

    def test_all_dated_eur_rows_against_independent_decimal_bands_and_cash_ledger(self):
        tariffs = dated_schedules()
        self.assertEqual(len(tariffs), 49)
        for code, bands in tariffs.items():
            for months, block, count, price in ((12, 3, 2, Decimal(50)), (20, 5, 3, Decimal("118.73")),
                                                (2, 2, 1, Decimal("492.50"))):
                with self.subTest(code=code, months=months):
                    r = calculate_cadence(dict(DEMO, months=months, group_months=block, tariff=code,
                                               monthly_quantity=count, unit_price=price, monthly_budget=1000))
                    qty, gross = count * months, count * months * price
                    for name, interval in (("monthly", 1), ("grouped", block)):
                        p = r[name]
                        per_buy = count * interval * price
                        fee = fee_at(bands, per_buy)
                        debit = gross + months // interval * fee
                        sell = fee_at(bands, gross)
                        self.assertEqual(p["debit"], float(debit))
                        self.assertEqual(p["final_cash"], float(1000 * months - debit + gross - sell))
                        recovery = first_recovery(bands, qty * CENT, debit)
                        self.assertEqual(p["break_even_price"], float(recovery / qty))
                        for k, value in (("previous_tick", recovery - qty * CENT), ("at_break_even", recovery)):
                            self.assertEqual(p[k]["net"], float(value - debit - fee_at(bands, value)))
                        for i, row in enumerate(p["schedule"], 1):
                            left = i * 1000 - (i // interval) * (per_buy + fee)
                            self.assertEqual(row["cash_left"], float(left))
                            self.assertEqual(row["shares_held"], (i // interval) * count * interval)

    def test_no_default_budget_or_terms_no_echo_and_no_invalid_periods(self):
        for key in DEMO:
            missing = request({k: v for k, v in DEMO.items() if k != key})
            self.assertEqual(missing["missing"], [key])
            self.assertNotIn("cost_difference", missing)
        for changes in (dict(months=21), dict(months=1), dict(group_months=1), dict(group_months=5),
                        dict(group_months=13), dict(group_months=0), dict(months=True), dict(months="1.5"),
                        dict(monthly_quantity="0.5"), dict(monthly_quantity=0), dict(monthly_quantity=999999999),
                        dict(unit_price="0.001"), dict(unit_price=0), dict(monthly_budget="0.001"),
                        dict(monthly_budget=None), dict(monthly_budget=-2), dict(monthly_budget=999999999),
                        dict(tariff="FAKE-PRIVATE"), dict(quote="USD"), dict(account="USD"),
                        dict(tariff="SAXO-BE-NASDAQ-BRONZE"), dict(filename="FAKE-PRIVATE"), dict(savings={}),
                        dict(leverage=2), dict(exit=54), dict(budget=999)):
            with self.subTest(case=changes):
                r = request(dict(DEMO, **changes))
                self.assertEqual(r["state"], "INCOMPLETE")
                self.assertTrue({"monthly", "grouped", "cost_difference", "net"}.isdisjoint(r))
                self.assertNotIn("FAKE-PRIVATE", json.dumps(r))

    def test_json_and_mutually_exclusive_modes(self):
        raw = json.dumps(DEMO).encode()
        for invalid in (b"", b"\xff", b"[]", b"null", raw + raw, b" " * MAX_BYTES + raw,
                        raw[:-1] + b',"months":12}', raw.replace(b'"50.00"', b"5e1"),
                        raw.replace(b'"102.00"', b"NaN")):
            self.assertEqual(request(invalid)["state"], "INCOMPLETE")
        for args in (("rythme",), ("cadence", "--demo", "--stdin"), ("rythme", "--std")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse(*args)
