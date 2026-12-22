"""Reconcile two independent liquidation ledgers using the raw dated schedule bands."""

import argparse
import contextlib
import io
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from unittest.mock import patch

from base import ROOT, SKILL
from common import RELEASE
from paper_shock import DEMO, answer, calculate_shock, command, register
from test_fee_threshold import CENT, fee_at
from test_ticket_oracle import dated_schedules
from trade_brief import MAX_BYTES


def parse(*args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd", required=True))
    return parser.parse_args(args)


def request(data, name="choc"):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    with io.TextIOWrapper(io.BytesIO(raw)) as stream, patch("sys.stdin", stream):
        return command(parse(name, "--stdin", "--json"))


def holding(current, shocked, quantity=1):
    return dict(quantity=quantity, current=current, shocked=shocked)


def portfolio(*rows, **options):
    return {**DEMO, "cash": 0, "positions": list(rows), **options}


class PaperShock(unittest.TestCase):
    def test_demo_cash_and_each_sale_count_once_in_two_alternative_liquidations(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        for name, lang in (("choc", "fr"), ("shock", "en")):
            result = command(parse(name, "--demo", "--json"))
            self.assertEqual((result["version"], result["currency"]), (RELEASE, "EUR"))
            self.assertTrue(result["synthetic"] and result["paper_only"])
            self.assertFalse(result["forecast"])
            self.assertEqual(result["cash"], 500)
            for key, gross, fee, net in (("current", 4000, 4.40, 3995.60), ("shocked", 3300, 4, 3296)):
                self.assertEqual(result[key], dict(gross=gross, commission=fee, net=net,
                                                   cash_required=0, cash_shortfall=0, final_shortfall=0))
            self.assertEqual((result["liquidation_loss"], result["displayed_loss"]), (699.6, 704))
            self.assertEqual([(p["liquidation_loss"], p["displayed_loss"]) for p in result["positions"]],
                             [(599.60, 602), (100, 102)])
            self.assertEqual(result["zero"], dict(net=500, liquidation_loss=3495.6, displayed_loss=3500))
            self.assertEqual(result["passive"], dict(capital=3995.60, cash_net=0, final_cash=3995.60))
            self.assertEqual(result["limit"], dict(basis="liquidation", loss_limit=700, loss=699.60,
                                                   excess=0, remaining=.40))
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
            text = answer(result, lang)
            for field in ("url", "effective_from", "consulted_on"):
                self.assertEqual(result["tariff"][field], book["sources"]["SAXO-BE"][field])
                self.assertIn(result["tariff"][field], text)
            for phrase in (("699,60 €", "704,00 €", "Aucune prévision") if lang == "fr"
                           else ("€699.60", "€704.00", "No forecast")):
                self.assertIn(phrase, text)
        self.assertEqual(request(DEMO), {**result, "synthetic": False})

    def test_limit_has_one_explicit_basis_and_does_not_change_sales(self):
        displayed = calculate_shock(dict(DEMO, basis="displayed"))
        self.assertEqual(displayed["limit"], dict(basis="displayed", loss_limit=700, loss=704,
                                                  excess=4, remaining=0))
        omitted = calculate_shock({k: v for k, v in DEMO.items() if k not in ("loss_limit", "basis")})
        self.assertEqual(omitted, {**displayed, "limit": None})
        exact = request(dict(DEMO, loss_limit="699,60"))
        self.assertEqual((exact["limit"]["excess"], exact["limit"]["remaining"]), (0, 0))
        steady = request(portfolio(holding(100, 100), loss_limit=0))
        self.assertEqual((steady["liquidation_loss"], steady["displayed_loss"]), (0, 2))
        self.assertEqual(steady["limit"]["excess"], 0)

    def test_initial_debits_need_cash_even_when_later_credits_cover_them(self):
        data = portfolio(holding(3, "0.01"), holding(4, "0,50"), holding(6, 5), cash="1.40")
        r = request(data)
        self.assertEqual([x["shocked"]["exit_debit"] for x in r["positions"]], [1.99, 1.50, 0])
        self.assertEqual(r["shocked"], dict(gross=6.91, commission=6, net=.91, cash_required=3.49,
                                            cash_shortfall=2.09, final_shortfall=0))
        self.assertEqual(r["current"]["net"], 8.40)
        self.assertEqual((r["limit"]["loss"], r["limit"]["excess"]), (7.49, 0))
        self.assertIn("Espèces insuffisantes", answer(r, "fr"))
        self.assertIn("Insufficient cash", answer(r, "en"))
        self.assertIn("débit 1,99 €", answer(r, "fr"))
        self.assertNotIn("conforme", answer(r, "fr").lower())
        backwards = request(dict(data, positions=data["positions"][::-1]))
        self.assertEqual(r["shocked"], backwards["shocked"])
        funded = request(dict(data, cash="3.49"))
        self.assertEqual(funded["shocked"]["cash_shortfall"], 0)
        self.assertEqual(funded["liquidation_loss"], r["liquidation_loss"])

    def test_actual_deficit_after_credits_and_negative_current_balance(self):
        result = request(portfolio(holding(1, "0.01"), holding(3, "2.50"), cash="0.10"))
        self.assertEqual(result["shocked"], dict(gross=2.61, commission=4, net=-1.39, cash_required=1.99,
                                                 cash_shortfall=1.89, final_shortfall=1.39))
        self.assertEqual(result["current"]["cash_shortfall"], .90)
        self.assertEqual(result["current"]["final_shortfall"], 0)
        negative = request(portfolio(holding("0.01", "0.01")))
        self.assertEqual(negative["current"]["net"], -1.99)
        self.assertIsNone(negative["passive"])
        self.assertIn("net courant négatif", answer(negative, "fr"))

    def test_zero_has_no_sale_and_can_leave_more_than_a_nearly_worthless_sale(self):
        r = request(portfolio(holding(1, 0), holding(5, "0.00"), cash=20))
        self.assertEqual(r["shocked"], dict(gross=20, commission=0, net=20, cash_required=0,
                                            cash_shortfall=0, final_shortfall=0))
        self.assertEqual(r["zero"], dict(net=20, liquidation_loss=2, displayed_loss=6))
        self.assertEqual(r["positions"][0]["liquidation_loss"], -1)
        self.assertEqual(r["positions"][0]["shocked"], dict(unit_price=0, value=0, commission=0,
                                                            credit=0, exit_debit=0))
        tiny = request(portfolio(holding(5, "0.01"), cash=20))
        self.assertGreater(tiny["liquidation_loss"], tiny["zero"]["liquidation_loss"])

    def test_charge_step_can_make_lower_price_improve_net_without_expanding_limit(self):
        r = request(portfolio(holding("1000.01", 1000), tariff="BOLERO-DE", loss_limit=10))
        self.assertEqual((r["current"]["commission"], r["shocked"]["commission"]), (15, 5))
        self.assertEqual((r["liquidation_loss"], r["displayed_loss"]), (-9.99, 5.01))
        self.assertEqual((r["limit"]["excess"], r["limit"]["remaining"]), (0, 10))
        self.assertIn("exact start unknown", answer(r, "en"))
        self.assertIn("−9,99 €", answer(r, "fr"))
        self.assertIn("1000,00 € < montant ≤ 2500,00 € → 15,00 €", answer(r, "fr"))
        self.assertIn("€250.00 < amount ≤ €1000.00 → €5.00 · net credit €995.00", answer(r, "en"))

    def test_subcent_excess_survives_large_cash_balance(self):
        data = portfolio(holding("2500.02", "2500.01"), basis="displayed", loss_limit="2.01",
                         cash="999997499.98")
        r = request(data)
        self.assertEqual(r["current"]["gross"], 1000000000)
        self.assertEqual(r["shocked"]["net"], 999999997.989992)
        self.assertEqual((r["displayed_loss"], r["liquidation_loss"]), (2.010008, .009992))
        self.assertEqual(r["limit"]["excess"], .000008)
        self.assertIn("0,000008 €", answer(r, "fr"))
        self.assertEqual(request(dict(data, cash="999997499.99"))["reason"], "range")

    def test_per_order_ceiling_and_portfolio_ceiling_are_distinct(self):
        edge = portfolio(*[holding(250000, 250000)] * 12, tariff="BOLERO-BRU")
        r = request(edge)
        self.assertEqual((r["current"]["gross"], r["current"]["commission"]), (3000000, 3840))
        above = portfolio(holding(1, 1), holding("250000.01", 0), tariff="BOLERO-BRU")
        self.assertEqual(request(above)["reason"], "range")
        for data in (portfolio(holding(500000001, 1), holding(499999999, 0), cash="0.01"),
                     portfolio(holding(1, 0), loss_limit="1000000000.01"),
                     portfolio(holding(1000000001, 0))):
            self.assertEqual(request(data)["reason"], "range")
        edge = request(portfolio(holding("0.01", 0, 999999999), loss_limit=1000000000))
        self.assertEqual(edge["displayed_loss"], 9999999.99)

    def test_all_49_dated_schedules_at_each_fee_step_against_independent_ledger(self):
        schedules = dated_schedules()
        self.assertEqual(len(schedules), 49)
        for code, bands in schedules.items():
            cases = [holding("25.17", "24.37", 13)]
            for upper, floor, rate in bands:
                if upper < bands[-1][0]:
                    cases.append(holding(upper + CENT, upper))
                if floor and rate:
                    edge = (floor / rate // CENT) * CENT
                    cases.append(holding(edge + CENT, edge))
            for case in cases:
                with self.subTest(tariff=code, case=case):
                    rows = [case, holding("0.02", "0.01"), holding(13, 0), holding(100, "99.99", 2)]
                    result = calculate_shock(portfolio(*rows, cash="0.07", tariff=code))
                    balances = {}
                    for key in ("current", "shocked"):
                        values = [Decimal(r[key]) * r["quantity"] for r in rows]
                        fees = [fee_at(bands, x) if x else 0 for x in values]
                        credits = [x - fee for x, fee in zip(values, fees)]
                        debit = sum(-x for x in credits if x < 0)
                        cash = Decimal("0.07")
                        balances[key] = cash + sum(credits)
                        self.assertEqual(result[key], dict(gross=float(cash + sum(values)), commission=float(sum(fees)),
                                                           net=float(balances[key]), cash_required=float(debit),
                                                           cash_shortfall=float(max(0, debit - cash)),
                                                           final_shortfall=float(max(0, -balances[key]))))
                        self.assertEqual([p[key]["credit"] for p in result["positions"]], list(map(float, credits)))
                    self.assertEqual(result["liquidation_loss"], float(balances["current"] - balances["shocked"]))

    def test_incomplete_anonymous_requests_return_no_old_or_private_values(self):
        private = "private-user-value"
        invalid = [None, [], {}, dict(DEMO, extra=private), dict(DEMO, tariff=private),
                   dict(DEMO, tariff="IBKR-AT-EUR"), dict(DEMO, account="USD"), dict(DEMO, quote="USD"),
                   dict(DEMO, tariff="SAXO-BE-NASDAQ-BRONZE"), dict(DEMO, positions=tuple()),
                   dict(DEMO, positions=[{}]), dict(DEMO, positions=[holding(1, 0)] * 13),
                   dict(DEMO, positions=[dict(holding(1, 0), symbol=private)]),
                   portfolio(holding(0, 0)), portfolio(holding(1, 2)), portfolio(holding(1, -1)),
                   portfolio(holding(1, 0, 1000000000)), portfolio(holding(1, 0, 1.5)),
                   dict(DEMO, basis="gross"), dict(DEMO, basis=[]), dict(DEMO, basis=None)]
        invalid.extend({k: v for k, v in DEMO.items() if k != field} for field in DEMO)
        for value in (None, True, False, -1, "", "1 000", "01", "1.001", "0.001", "1e2", private, []):
            invalid.extend((dict(DEMO, cash=value), dict(DEMO, loss_limit=value), portfolio(holding(value, 0)),
                            portfolio(holding(1, value)), portfolio(holding(1, 0, value))))
        for data in invalid:
            with self.subTest(data=data):
                result = request(data)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertFalse({"tariff", "positions", "limit", "current", "shocked"} & result.keys())
                self.assertNotIn(private, json.dumps(result))
                self.assertEqual(result["message"], answer(result, "fr"))
        self.assertEqual(request(dict(DEMO, tariff="IBKR-AT-EUR"))["reason"], "source")
        self.assertEqual(request(dict(DEMO, account="GBP"))["reason"], "currency")

    def test_public_cli_formula_demo_and_missing_basis_in_both_languages(self):
        def replay(name, *args, data=None):
            return subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", str(ROOT / "replay.py"), name, *args],
                                  input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=15)

        missing_basis = {k: v for k, v in DEMO.items() if k != "basis"}
        for name, formula in (("choc", "0,08 % × 3000,00 €, min. 2,00 € → 2,40 €"),
                              ("shock", "0.08% × €3000.00, min. €2.00 → €2.40")):
            example = replay(name, "--demo")
            self.assertEqual((example.returncode, example.stderr), (0, ""))
            self.assertIn(formula, example.stdout)
            supplied = replay(name, "--stdin", "--json", data=DEMO)
            self.assertEqual((supplied.returncode, supplied.stderr), (0, ""))
            self.assertEqual(json.loads(supplied.stdout), calculate_shock(DEMO))
            incomplete = replay(name, "--stdin", data=missing_basis)
            self.assertEqual((incomplete.returncode, incomplete.stderr), (2, ""))
            self.assertEqual(request(missing_basis, name)["reason"], "basis")
            for label in ("loss_limit", "basis", "liquidation", "displayed"):
                self.assertIn(label, incomplete.stdout)
            private = replay(name, "--stdin", "--private-user-value")
            self.assertEqual(private.returncode, 2)
            self.assertNotIn("private-user-value", private.stdout + private.stderr)

    def test_bounded_input_duplicate_keys_and_cli_exclusive_modes(self):
        body = json.dumps(DEMO).encode()
        for raw in (b"", b"\xff", b" " * MAX_BYTES + body, body.replace(b'"500.00"', b"5e2"),
                    body.replace(b'"500.00"', b"NaN"), body.replace(b'"500.00"', b"500.000"),
                    body.replace(b'"quantity": 30', b'"quantity": 30, "quantity": 30'),
                    b'{"cash":0,' + body[1:]):
            self.assertEqual(request(raw, "shock")["state"], "INCOMPLETE")
        self.assertEqual(request(body + b" " * (MAX_BYTES - len(body)))["state"], "ESTIMATE")
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (("choc",), ("shock", "--demo", "--stdin"), ("shock", "--dem")):
                with self.assertRaises(SystemExit):
                    parse(*args)
