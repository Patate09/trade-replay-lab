"""Independent per-ticket accounting and common-price recovery for EUR cash shares."""

import json
import unittest
from decimal import Decimal, ROUND_CEILING

from base import SKILL
from paper_tickets import calculate_tickets
from test_fee_threshold import CENT, fee_at, schedule


def dated_schedules():
    book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                      parse_float=Decimal, parse_int=Decimal)
    return {row["id"]: schedule(row["fee"]) for row in book["equity"]
            if row["quote"] == "EUR" and row["source"] in ("SAXO-BE", "BOLERO")}


def examples(bands):
    yield [(2, Decimal(50)), (3, Decimal(49))], [(1, Decimal(51)), (4, Decimal(50))]
    many = [(q, Decimal("118.73") + q * CENT) for q in range(1, 21)]
    one = [(210, Decimal("117.04"))]
    yield many, one
    yield one, many
    yield many, [(21 - q, p) for q, p in many]
    # Two distinct fills. On Bronze in Brussels the previous tick loses EUR 0.000016.
    yield [(1, Decimal("2496.01"))] * 2, [(1, Decimal("2500.01")), (1, Decimal("2500.02"))]

    # The smaller ticket alone crosses the EUR 250 step on the Bolero schedules.
    yield [(4, Decimal("246.87"))], [(3, Decimal(250)), (1, Decimal("250.01"))]

    for upper, floor, rate in bands:
        edges = [upper] if upper < bands[-1][0] else []
        if floor and rate:
            edges.append(floor / rate)
        for edge in edges:
            # At the common price, both 3-share tickets change together. In the
            # actual sales, one is below or at the boundary and one is above.
            last = (edge // (3 * CENT)) * CENT
            sales = [(3, last), (2, last - CENT), (3, last + CENT)]
            paid = sum(fee_at(bands, q * last) for q, _ in sales)
            buy = last - (2 * paid / 8).quantize(CENT, rounding=ROUND_CEILING)
            for price in (buy, buy + CENT):
                yield [(q, price) for q, _ in sales], sales


def common_price(bands, sizes, debit):
    """Use nondecreasing fees as successive lower bounds, even across fee jumps."""
    quantity = sum(sizes)

    def fees(price):
        return sum(fee_at(bands, q * price) for q in sizes)

    def net(price):
        return quantity * price - debit - fees(price)

    first = (debit / quantity).quantize(CENT, rounding=ROUND_CEILING)
    while net(first) < 0:
        # Higher prices cannot cost less in brokerage. No skipped tick can
        # recover even the current commissions and the purchase debit.
        first = ((debit + fees(first)) / quantity).quantize(CENT, rounding=ROUND_CEILING)

    # Net increases within each band. Only a ticket entering a new band can
    # undo recovery. All tickets must remain within the documented range.
    largest = max(sizes)
    jumps = {(upper // (q * CENT) + 1) * CENT for upper, _, _ in bands[:-1] for q in sizes}
    later = next((p for p in sorted(jumps)
                  if p > first and p * largest <= bands[-1][0] and net(p) < 0), None)
    return first, later, net


def tickets(rows):
    return [dict(quantity=q, unit_price=str(price)) for q, price in rows]


class TicketOracle(unittest.TestCase):
    def test_dated_eur_separate_fills_and_common_recovery(self):
        schedules = dated_schedules()
        self.assertEqual(len(schedules), 49)
        for code, bands in schedules.items():
            for buys, sales in examples(bands):
                with self.subTest(tariff=code, buys=buys, sales=sales):
                    result = calculate_tickets(dict(account="EUR", quote="EUR", tariff=code,
                                                    buys=tickets(buys), sales=tickets(sales)))
                    self.check_totals(result, bands, buys, sales)

    def check_totals(self, result, bands, buys, sales):
        sizes = [q for q, _ in sales]
        entry = sum(q * p for q, p in buys)
        gross = sum(q * p for q, p in sales) - entry
        buy = sum(fee_at(bands, q * p) for q, p in buys)
        sell = sum(fee_at(bands, q * p) for q, p in sales)
        debit = entry + buy
        self.assertEqual(result["quantity"], sum(sizes))
        self.assertEqual(result["gross_entry"], float(entry))
        self.assertEqual(result["entry_commission"], float(buy))
        self.assertEqual(result["debit"], float(debit))
        self.assertEqual(result["exit_commission"], float(sell))
        self.assertEqual(result["gross"], float(gross))
        self.assertEqual(result["costs"], float(buy + sell))
        self.assertEqual(result["net"], float(gross - buy - sell))
        for key, rows in (("buys", buys), ("sales", sales)):
            self.assertEqual([row["commission"] for row in result[key]],
                             [float(fee_at(bands, q * p)) for q, p in rows])

        first, later, net = common_price(bands, sizes, debit)
        self.assertEqual(result["break_even_price"], float(first))
        self.assertLess(net(first - CENT), 0)
        self.assertGreaterEqual(net(first), 0)
        # Walk every tradable cent after the loss, independently of any search shortcuts.
        again = None
        if later is not None:
            candidate = later + CENT
            while candidate * max(sizes) <= bands[-1][0]:
                if net(candidate) >= 0:
                    again = candidate
                    break
                candidate += CENT
        for key, price in (("previous_tick", first - CENT), ("at_break_even", first),
                           ("later_loss", later), ("recovery", again)):
            if price is None:
                self.assertIsNone(result[key])
            else:
                self.assertEqual(result[key]["unit_price"], float(price))
                self.assertEqual(result[key]["net"], float(net(price)))
