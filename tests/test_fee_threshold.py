"""Independent exact checks of the fee threshold for fictional EUR cash purchases."""

import json
from decimal import Decimal, ROUND_CEILING

from base import Local, SKILL
from before_buy import calculate
from fee_question import Purchase
from test_fee_question import BRUSSELS, ask


CENT = Decimal("0.01")


def schedule(fee):
    """Read the public snapshot directly, without invoking the production pricer."""
    rows = fee.get("brackets") or [(Decimal("Infinity"), fee["minimum_quote"], fee["commission_bps"])]
    return [(upper, floor, bps / 10000) for upper, floor, bps in rows]


def fee_at(bands, value):
    for upper, floor, rate in bands:
        if value <= upper:
            return max(floor, value * rate)
    raise AssertionError("Reference price outside the last documented band")


def first_recovery(bands, step, debit, *, after=Decimal(0)):
    """Solve both inequalities in each band, without iteration over prices or bisection.

    For sale value V, V - max(floor, rate * V) >= debit iff
    V >= debit + floor and V * (1 - rate) >= debit. The lower band edge is open.
    """
    lower = Decimal(0)
    for upper, floor, rate in bands:
        needed = max(debit + floor, debit / (1 - rate))
        ticks = max(max(lower, after) // step + 1, (needed / step).to_integral_value(rounding=ROUND_CEILING))
        if ticks * step <= upper:
            return ticks * step
        lower = upper
    return None


def sample_entries(bands):
    # A grid of seven shares can skip a band boundary. A total-only input has no share price.
    yield 7, Decimal("35.71")
    yield 37, Decimal("153.17")
    yield None, Decimal("500")
    cap = bands[-1][0]
    last_proceeds = cap - fee_at(bands, cap) if cap.is_finite() else cap
    for upper, floor, rate in bands:
        boundaries = [upper] if upper.is_finite() else []
        if floor and rate:  # Switch from the minimum fee to a proportional commission.
            boundaries.append((floor / rate // CENT) * CENT)
        for boundary in boundaries:
            near_exit = boundary - 2 * fee_at(bands, boundary)
            for amount in (boundary - CENT, boundary, boundary + CENT, near_exit, near_exit + CENT):
                if amount > cap or amount + fee_at(bands, amount) > last_proceeds:
                    continue  # Out-of-range cases are checked through the public command below.
                yield 1, amount


class FeeThresholds(Local):
    def test_ten_shares_and_total_only_have_different_grids(self):
        full = ask("--demo")
        self.assertEqual(full["tariff"]["id"], BRUSSELS)
        self.assertEqual((full["gross_entry"], full["debit"], full["unchanged_net"]), (500, 502, -4))
        self.assertEqual((full["rise_pct"], full["rise_eur"], full["rise_per_share"]), (0.8, 4, 0.4))
        self.assertEqual((full["break_even_price"], full["break_even_value"]), (50.40, 504))
        self.assertEqual(full["at_break_even"]["net"], 0)
        self.assertEqual((full["previous_tick"]["unit_price"], full["previous_tick"]["net"]), (50.39, -0.10))

        total = ask("Pour 500 €", "--tarif", BRUSSELS)
        for field in ("quantity", "unit_price", "break_even_price", "rise_per_share"):
            self.assertIsNone(total[field])
        self.assertEqual((total["break_even_value"], total["rise_eur"], total["rise_pct"]), (504, 4, 0.8))
        self.assertEqual((total["previous_tick"]["value"], total["previous_tick"]["net"]), (503.99, -0.01))

    def test_cent_per_share_can_require_more_than_the_fees(self):
        result = ask("100 actions à 50 €", "--tarif", BRUSSELS)
        self.assertEqual((result["entry_commission"], result["break_even_price"], result["rise_eur"]),
                         (4, 50.09, 9))
        self.assertEqual(result["at_break_even"]["exit_commission"], 4.0072)
        self.assertEqual(result["at_break_even"]["net"], 0.9928)
        self.assertEqual(result["previous_tick"]["net"], -0.0064)

    def test_subcent_loss_is_not_zero_at_the_minimum_commission_switch(self):
        result = ask("1 action à 2 496,01 €", "--tarif", BRUSSELS)
        self.assertEqual(result["break_even_price"], 2500.02)
        self.assertEqual(result["previous_tick"]["net"], -0.000008)
        self.assertEqual(result["at_break_even"]["net"], 0.009984)

    def test_large_fictional_value_preserves_the_last_cent(self):
        result = ask("1 action à 611 479 087,57 €", "--tarif", "SAXO-BE-VIE-SILVER")
        self.assertEqual(result["break_even_price"], 612458237.43)
        self.assertEqual(result["previous_tick"]["net"], -0.009992)
        self.assertEqual(result["at_break_even"]["net"], 0)

    def test_higher_price_can_reintroduce_a_loss_after_the_first_crossing(self):
        result = ask("1 action à 990 €", "--tarif", "BOLERO-DE")
        self.assertEqual(result["break_even_price"], 1000)
        self.assertEqual(result["at_break_even"]["net"], 0)
        self.assertEqual((result["later_loss"]["unit_price"], result["later_loss"]["net"]), (1000.01, -9.99))
        self.assertEqual(result["recovery"], dict(unit_price=1010, value=1010, gross=20, exit_commission=15,
                                                  costs=20, net=0))
        total = ask("Pour 990 €", "--tarif", "BOLERO-DE")
        self.assertEqual(total["recovery"], dict(result["recovery"], unit_price=None))
        shifted = ask("1 action à 990,01 €", "--tarif", "BOLERO-DE")
        self.assertEqual(shifted["break_even_price"], 1010.01)
        self.assertIsNone(shifted["later_loss"])
        self.assertIsNone(shifted["recovery"])

    def test_final_documented_price_is_inclusive_but_never_extrapolated(self):
        last = ask("Pour 249360 €", "--tarif", "BOLERO-BRU")
        self.assertEqual(last["break_even_value"], 250000)
        for amount in ("249360,01", "250000", "250000,01"):
            with self.subTest(amount=amount):
                result = ask(f"Pour {amount} €", "--tarif", "BOLERO-BRU")
                self.assertEqual(result["state"], "INCOMPLETE")
                for field in ("break_even_value", "rise_pct", "rise_eur", "debit", "unchanged_net", "recovery"):
                    self.assertNotIn(field, result)

    def test_all_dated_eur_schedules_match_the_exact_reference(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                          parse_float=Decimal, parse_int=Decimal)
        rows = [r for r in book["equity"] if r["quote"] == "EUR" and r["source"] in ("SAXO-BE", "BOLERO")]
        self.assertEqual(len(rows), 49)
        for row in rows:
            ref = book["sources"][row["source"]]
            bands = schedule(row["fee"])
            for quantity, price in sample_entries(bands):
                with self.subTest(code=row["id"], shares=quantity, price=price):
                    purchase = Purchase(quantity, price, row["id"], None)
                    result = calculate(purchase)
                    self.assertEqual(result["state"], "ESTIMATE")
                    self.assertEqual(result["tariff"]["id"], row["id"])
                    self.assertEqual(result["tariff"]["url"], ref["url"])
                    self.assertEqual(result["tariff"]["consulted_on"], ref["consulted_on"])
                    self.assertEqual(result["tariff"]["dated"], ref["effective_from"] or "2026-01")
                    self.check_money(result, bands, quantity, price)

    def check_money(self, result, bands, quantity, price):
        q = quantity or 1
        entry, step = q * price, q * CENT
        buy = fee_at(bands, entry)
        debit = entry + buy
        first = first_recovery(bands, step, debit)
        self.assertIsNotNone(first)
        self.assertEqual(result["gross_entry"], float(entry))
        self.assertEqual(result["debit"], float(debit))
        self.assertEqual(result["entry_commission"], float(buy))
        self.assertEqual(result["unchanged_net"], float(-2 * buy))
        self.assertEqual(result["break_even_value"], float(first))
        self.assertEqual(result["break_even_price"], float(first / q) if quantity else None)
        self.assertEqual(result["rise_eur"], float(first - entry))
        self.assertEqual(result["rise_per_share"], float((first - entry) / q) if quantity else None)
        self.assertAlmostEqual(result["rise_pct"], float(100 * (first - entry) / entry), places=11)
        self.assertLess(result["previous_tick"]["net"], 0)
        self.assertGreaterEqual(result["at_break_even"]["net"], 0)

        # The lowest net in a later band occurs at its first accessible price.
        jump = None
        for upper, _, _ in bands[:-1]:
            value = (upper // step + 1) * step
            if first < value <= bands[-1][0] and value - fee_at(bands, value) < debit:
                jump = value
                break
        again = first_recovery(bands, step, debit, after=jump) if jump else None
        if again is not None:
            self.assertLess(again - step - fee_at(bands, again - step), debit)
        for key, value in (("at_break_even", first), ("previous_tick", first - step),
                           ("later_loss", jump), ("recovery", again)):
            case = result[key]
            if value is None:
                self.assertIsNone(case)
                continue
            sell = fee_at(bands, value)
            self.assertEqual(case["unit_price"], float(value / q) if quantity else None)
            self.assertEqual(case["value"], float(value))
            self.assertEqual(case["gross"], float(value - entry))
            self.assertEqual(case["exit_commission"], float(sell))
            self.assertEqual(case["costs"], float(buy + sell))
            self.assertEqual(case["net"], float(value - sell - debit))
