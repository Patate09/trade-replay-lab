"""Fictional, anonymous CSV amounts are entry costs, never a new commission schedule."""

import json
import unittest
from decimal import Decimal

from base import SKILL
from before_buy import calculate
from fee_statement import parse_statement
from test_fee_question import BRUSSELS
from test_fee_threshold import CENT, fee_at, first_recovery, sample_entries, schedule


HEADER = "date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif\n"


def imported(code, count, price, charges):
    # All charges are fictional recorded EUR amounts in cents, not rates.
    amounts = ";".join(f"{cents * CENT:.2f}" for cents in charges)
    row = f"2025-01-21;ACHAT;{count};{price:.2f};EUR;{amounts};{code}\n"
    purchase, observed = parse_statement(HEADER + row.replace(".", ","))
    return calculate(purchase, recorded=observed)


class StatementRecovery(unittest.TestCase):
    def test_explicit_zero_entry_charges_do_not_reactivate_the_catalogue_on_purchase(self):
        result = imported(BRUSSELS, 10, 50, (0, 0, 0))
        self.assertEqual((result["entry_commission"], result["statement"]["total_charges"]), (0, 0))
        self.assertEqual((result["debit"], result["unchanged_net"]), (500, -2))
        self.assertEqual((result["break_even_price"], result["rise_eur"]), (50.20, 2))

    def test_equal_recorded_totals_have_the_same_debit_and_threshold(self):
        # The purchase predates the catalogue. The schedule can only price the hypothetical sale.
        for fees in ((200, 0, 100), (0, 300, 0), (111, 32, 157)):
            with self.subTest(cents=fees):
                result = imported(BRUSSELS, 10, 50, fees)
                self.assertEqual(result["entry_commission"], float(CENT * fees[0]))
                statement = result["statement"]
                self.assertEqual(statement["date"], "2025-01-21")
                self.assertEqual(statement["taxes"], float(CENT * fees[1]))
                self.assertEqual(statement["other_fees"], float(CENT * fees[2]))
                self.assertEqual(statement["total_charges"], 3)
                self.assertEqual((result["debit"], result["unchanged_credit"], result["unchanged_net"]),
                                 (503, 498, -5))
                self.assertEqual((result["break_even_price"], result["rise_eur"], result["rise_pct"]),
                                 (50.50, 5, 1))
                self.assertGreaterEqual(result["tariff"]["as_of"], result["tariff"]["consulted_on"])

    def test_one_extra_cent_of_recorded_cost_can_move_recovery_into_the_next_band(self):
        exact = imported("BOLERO-DE", 1, 992, (125, 55, 120))
        shifted = imported("BOLERO-DE", 1, 992, (125, 55, 121))
        self.assertEqual((exact["debit"], exact["break_even_price"]), (995, 1000))
        self.assertEqual((exact["later_loss"]["unit_price"], exact["later_loss"]["net"]), (1000.01, -9.99))
        self.assertEqual(exact["recovery"], dict(unit_price=1010, value=1010, exit_commission=15, gross=18,
                                                 costs=18, net=0))
        self.assertEqual((shifted["debit"], shifted["break_even_price"]), (995.01, 1010.01))
        self.assertEqual(shifted["at_break_even"]["exit_commission"], 15)
        self.assertIsNone(shifted["later_loss"])
        self.assertIsNone(shifted["recovery"])

    def test_observed_entry_and_fractional_exit_fee_keep_the_sign_before_rounding(self):
        result = imported(BRUSSELS, 1, Decimal("2495.01"), (100, 100, 100))
        self.assertEqual(result["break_even_price"], 2500.02)
        self.assertEqual(result["previous_tick"]["net"], -0.000008)
        self.assertEqual(result["at_break_even"]["net"], 0.009984)

    def test_recorded_debit_against_independent_sale_inequalities(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                          parse_float=Decimal, parse_int=Decimal)
        rows = {r["id"]: r["fee"] for r in book["equity"]}
        for code in (BRUSSELS, "SAXO-BE-VIE-SILVER", "SAXO-BE-ATH-BRONZE",
                     "BOLERO-BRU", "BOLERO-DE", "BOLERO-ES"):
            bands = schedule(rows[code])
            for count, price in sample_entries(bands):
                if count is None:
                    continue  # The CSV describes a known quantity and unit price.
                for fees in ((85, 4, 10), (810, 19, 134)):
                    with self.subTest(tariff=code, count=count, price=price, cents=fees):
                        result = imported(code, count, price, fees)
                        entry = count * price
                        paid = CENT * sum(fees)
                        debit = entry + paid
                        step = count * CENT
                        first = first_recovery(bands, step, debit)
                        self.assertIsNotNone(first)
                        self.assertEqual(result["state"], "ESTIMATE")
                        self.assertEqual(result["tariff"]["id"], code)
                        self.assertEqual(result["entry_commission"], float(CENT * fees[0]))
                        self.assertEqual(result["statement"]["total_charges"], float(paid))
                        self.assertEqual(result["debit"], float(debit))
                        self.assertEqual(result["zero_value_net"], float(-debit))
                        self.assertEqual(result["unchanged_net"], float(-paid - fee_at(bands, entry)))
                        self.assertEqual(result["break_even_price"], float(first / count))
                        self.assertEqual(result["break_even_value"], float(first))
                        self.assertEqual(result["rise_eur"], float(first - entry))
                        self.assertAlmostEqual(result["rise_pct"], float(100 * (first - entry) / entry), 11)
                        for key, value in (("at_break_even", first), ("previous_tick", first - step)):
                            sale = fee_at(bands, value)
                            self.assertEqual(result[key]["exit_commission"], float(sale))
                            self.assertEqual(result[key]["costs"], float(paid + sale))
                            self.assertEqual(result[key]["net"], float(value - debit - sale))
                        self.assertLess(result["previous_tick"]["net"], 0)
                        self.assertGreaterEqual(result["at_break_even"]["net"], 0)
