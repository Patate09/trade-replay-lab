"""Check fictional EUR exits and equal purchases against the published fee table."""

import json
import unittest
from decimal import Decimal

from base import SKILL
from test_fee_threshold import CENT, fee_at, first_recovery, schedule
from trade_brief import calculate_brief


def examples(bands):
    """Yield quantity, entry, target, stop, gap and number of equal buys."""
    yield 10, Decimal(50), Decimal(51), Decimal(49), Decimal(47), 10
    yield 12, Decimal("463.17"), Decimal(480), Decimal(450), Decimal(400), 3
    for upper, floor, rate in bands:
        edges = [upper] if upper.is_finite() and upper < bands[-1][0] else []
        if floor and rate:
            edges.append(floor / rate)
        for edge in edges:
            # Last tradable unit price before the fee changes, for ten shares.
            last = (edge // (10 * CENT)) * CENT
            entry = last - (2 * fee_at(bands, 10 * last) // (10 * CENT)) * CENT
            for target in (last, last + CENT):
                yield 10, entry, target, entry - CENT, entry - 2 * CENT, 2
            # Stop and gap straddle the same edge on the way down.
            yield 10, last + 2 * CENT, last + 3 * CENT, last + CENT, last, 2


class BriefOracle(unittest.TestCase):
    def test_explicit_rebound_matches_independent_band_inequalities_for_each_dated_eur_tariff(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                          parse_float=Decimal, parse_int=Decimal)
        rows = [r for r in book["equity"] if r["quote"] == "EUR" and r["source"] in ("SAXO-BE", "BOLERO")]
        self.assertEqual(len(rows), 49)
        for row in rows:
            bands = schedule(row["fee"])
            for q, price, mark, *_ in examples(bands):
                with self.subTest(tariff=row["id"], shares=q, entry=price, mark=mark):
                    request = dict(quantity=q, unit_price=str(price), tariff=row["id"], account="EUR",
                                   quote="EUR", exit=str(mark))
                    rebound = calculate_brief(request)["rebound"]
                    value, step = q * mark, q * CENT
                    paid = q * price + fee_at(bands, q * price)
                    net = value - fee_at(bands, value) - paid
                    if net >= 0:
                        self.assertEqual(rebound, dict(state="covered", from_price=float(mark), to_price=float(mark),
                                                       rise_eur=0, rise_pct=0, at_price=float(net), prior_net=None))
                        continue
                    level = first_recovery(bands, step, paid, after=value)
                    self.assertIsNotNone(level)
                    prior = level - step
                    self.assertEqual(rebound, dict(state="below", from_price=float(mark), to_price=float(level / q),
                                                   rise_eur=float(level - value), rise_pct=float((level - value) * 100 / value),
                                                   at_price=float(level - paid - fee_at(bands, level)),
                                                   prior_net=float(prior - paid - fee_at(bands, prior))))

    def test_dated_eur_exits_and_split_purchases(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                          parse_float=Decimal, parse_int=Decimal)
        rows = [r for r in book["equity"] if r["quote"] == "EUR" and r["source"] in ("SAXO-BE", "BOLERO")]
        self.assertEqual(len(rows), 49)
        for row in rows:
            bands = schedule(row["fee"])
            for q, price, target, stop, gap, parts in examples(bands):
                with self.subTest(tariff=row["id"], quantity=q, entry=price, target=target, parts=parts):
                    request = dict(quantity=q, unit_price=str(price), tariff=row["id"], account="EUR",
                                   quote="EUR", target=str(target), stop=str(stop), gap=str(gap), parts=parts)
                    result = calculate_brief(request)
                    value = q * price
                    buy = fee_at(bands, value)
                    self.check_purchase(result["base"], bands, q, value, buy)
                    self.assertEqual(result["split"]["parts"], parts)
                    split_buy = parts * fee_at(bands, value / parts)
                    self.check_purchase(result["split"], bands, q, value, split_buy)
                    nets = {}
                    for label, exit_price in (("target", target), ("stop", stop), ("gap", gap)):
                        proceeds = q * exit_price
                        sale = fee_at(bands, proceeds)
                        gross = proceeds - value
                        nets[label] = gross - buy - sale
                        line = result["exits"][label]
                        self.assertEqual(line["unit_price"], float(exit_price))
                        self.assertEqual(line["value"], float(proceeds))
                        self.assertEqual(line["gross"], float(gross))
                        self.assertEqual(line["exit_commission"], float(sale))
                        self.assertEqual(line["costs"], float(buy + sale))
                        self.assertEqual(line["net"], float(nets[label]))
                    self.check_two_outcomes(result["two_outcomes"], nets["target"], -nets["stop"])

    def check_purchase(self, result, bands, quantity, value, paid):
        # All purchases are combined in one resale, even when entry was split.
        debit = value + paid
        first = first_recovery(bands, quantity * CENT, debit)
        self.assertIsNotNone(first)
        self.assertEqual(result["entry_commission"], float(paid))
        self.assertEqual(result["debit"], float(debit))
        self.assertEqual(result["unchanged_net"], float(-paid - fee_at(bands, value)))
        self.assertEqual(result["break_even_price"], float(first / quantity))

    def check_two_outcomes(self, result, gain, loss):
        self.assertGreater(loss, 0)
        if gain > 0:
            self.assertEqual(result["status"], "conditional")
            self.assertAlmostEqual(result["rate"], float(loss / (gain + loss)), places=14)
        else:
            self.assertEqual(result["status"], "flat_target" if gain == 0 else "impossible")
            self.assertIsNone(result["rate"])

    def test_target_sign_before_display_rounding(self):
        # Either result displays as EUR 0.00. Only one permits a two-outcome rate.
        for price, target, net in (("2496.01", "2500.01", "-0.000008"), ("2504.24", "2508.25", "0.000008")):
            with self.subTest(price=price):
                result = calculate_brief(dict(quantity=1, unit_price=price, tariff="SAXO-BE-BRU-BRONZE",
                                              account="EUR", quote="EUR", target=target, stop="2495"))
                self.assertEqual(result["exits"]["target"]["net"], float(net))
                buy = max(Decimal(2), Decimal(price) * Decimal("0.0008"))
                stop_loss = Decimal(price) - 2495 + buy + 2
                self.check_two_outcomes(result["two_outcomes"], Decimal(net), stop_loss)
