"""Cross-check the static page and Python on fictional purchases, using one local Node process."""

import json
import os
import subprocess
import unittest
from decimal import Decimal

from base import ROOT, SKILL
from before_buy import calculate, commission, quote_outcome
from fee_question import Purchase, resolve
from test_fee_question import BRUSSELS
from test_fee_threshold import CENT, fee_at, first_recovery, sample_entries, schedule
from trade_brief import calculate_brief


# All prices, quantities and public catalogue rows travel over stdin as data, never as code.
BATCH = """
const {checkFees, checkRebound} = require('./web/fees.js');
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => raw += chunk);
process.stdin.on('end', () => {
    const results = JSON.parse(raw).map(args => {
        try { return args[0] === 'rebound' ? checkRebound(...args.slice(1)) : checkFees(...args); }
        catch (error) { return {error: error.message}; }
    });
    process.stdout.write(JSON.stringify(results));
});
"""
FIELDS = """quantity unit_price gross_entry entry_commission exit_commission_unchanged
debit unchanged_credit unchanged_net zero_value_net break_even_price break_even_value
rise_pct rise_eur rise_per_share at_break_even previous_tick later_loss recovery""".split()


def invalid_cases(rows):
    row = rows[BRUSSELS]
    for price in ("", " ", "0", "0,00", "-1", "+50", "1.234", "1,000", "1 00", "1e2", "50 €",
                  "NaN", "Infinity", "=1+2", "50\n", "0" * 50, 50, None):
        yield (row, "1", price), "price"
    for quantity in ("", "0", "1,5", "2.0", "1e2", "1 00", "-1", "3\t", "1000000000", 10, True):
        yield (row, quantity, "50"), "quantity"
    for bad in (None, {}, {"move_pct": "5"}, {"move_pct": True}, {"move_pct": 1, "exit": "51"},
                {"exit": "50,005"}, {"exit": ""}, {"exit": "1e2"}, {"exit": False}, {"exit": "-1"}):
        yield (row, "2", "50", bad), "exit"
    yield (row, "1", "0,01", {"move_pct": -5}), "below_tick"
    yield (row, "2", "500000000", {"move_pct": 1}), "range"
    yield (rows["BOLERO-BRU"], None, "249360", {"exit": "250000,01"}), "range"
    yield (row, "2", "500000000,01"), "range"
    for price in ("249360,01", "250000", "250000,01"):
        yield (rows["BOLERO-BRU"], None, price), "range"
    bolero = rows["BOLERO-DE"]
    band = bolero["fee"]["brackets"][0]
    for broken in (None, {}, {**row, "quote": "USD"}, {k: v for k, v in row.items() if k != "quote"},
                   {**row, "source": "UNKNOWN"}, {**row, "fee": {}}, {**row, "tier": ""},
                   {**bolero, "fee": {**bolero["fee"], "brackets": [band, band]}}):
        yield (broken, "10", "50"), "tariff"


class WebFeeParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"),
                          parse_float=Decimal, parse_int=Decimal)
        cls.rows = {r["id"]: r for r in book["equity"]
                    if r["quote"] == "EUR" and r["source"] in ("SAXO-BE", "BOLERO")}
        cls.grid = [(row, str(qty) if qty is not None else None, f"{price:.2f}")
                    for row in cls.rows.values() for qty, price in sample_entries(schedule(row["fee"]))]
        cls.french = [
            (cls.rows[BRUSSELS], "10", "50,00"),
            (cls.rows[BRUSSELS], "100", " 50,0 "),
            (cls.rows[BRUSSELS], "1", "0,01"),
            (cls.rows[BRUSSELS], "1", "2\u202f496,01"),
            (cls.rows[BRUSSELS], "1 000", "0,50"),
            (cls.rows[BRUSSELS], None, "1\u00a0000,50"),
            (cls.rows[BRUSSELS], "2", "500 000 000,00"),
            (cls.rows[BRUSSELS], None, "1 000 000 000,00"),
            (cls.rows["SAXO-BE-VIE-SILVER"], "1", "611 479 087,57"),
            (cls.rows["BOLERO-DE"], "1", "990,00"),
            (cls.rows["BOLERO-DE"], "1", "990,01"),
            (cls.rows["BOLERO-BRU"], None, "249 360,00"),
        ]
        cls.invalid = list(invalid_cases(cls.rows))
        inputs = cls.grid + cls.french + [args for args, _ in cls.invalid]
        de = cls.rows["BOLERO-DE"]
        cls.reentry = [(de, qty, amount) for qty, amount in (
            ("1", "990"), (None, "990"), ("3", "329.99"), ("1", "69880"), ("1", "990.01"))]
        cls.reentry_start = len(inputs)
        inputs.extend(cls.reentry)
        # Test-only shortened fee books. A jump need not be reversible within
        # a published band, and the first recovery may precede a second loss.
        prefix = de["fee"]["brackets"][:2]
        cls.bounds = [
            (dict(de, fee=dict(de["fee"], brackets=prefix + bands)), "1", "990")
            for bands in ([[1009.99, 15, 0]], [[1010, 15, 0]],
                          [[1002, 15, 0], [1006, 16, 0], [1015, 20, 0], [1020, 30, 0]])]
        inputs.extend(cls.bounds)
        cls.moves = [(*entry, {"move_pct": pct}) for entry in cls.grid for pct in (-20, -5, 0, 1, 5)]
        cls.custom = [
            (cls.rows[BRUSSELS], "2", "50", {"exit": "50,50"}),
            (cls.rows[BRUSSELS], "2", "50", {"exit": "0,00"}),
            (cls.rows[BRUSSELS], None, "500", {"exit": "0"}),
            (cls.rows[BRUSSELS], "1", "50", {"exit": "0.01"}),
            (cls.rows[BRUSSELS], "1", "2496.01", {"exit": "2500.01"}),
            (cls.rows[BRUSSELS], None, "500", {"exit": "504"}),
            (cls.rows["BOLERO-DE"], "1", "990", {"exit": "1000"}),
            (cls.rows["BOLERO-DE"], "1", "990", {"exit": "1000,01"}),
            (cls.rows["BOLERO-BRU"], None, "249360", {"exit": "250000"}),
        ]
        cls.rebounds = cls.moves + cls.custom + [
            (cls.rows[BRUSSELS], "10", "50", {"move_pct": -20}),
            (cls.rows[BRUSSELS], "10", "50", {"exit": "40,00"}),
            (cls.rows[BRUSSELS], "10", "50", {"exit": "51"}),
            (cls.rows[BRUSSELS], "1", "49.99", {"move_pct": -20}),
            (cls.rows[BRUSSELS], "1", "998401278.97", {"exit": "999999999.99"}),
            (cls.rows[BRUSSELS], "1", "998401278.98", {"exit": "999999999.99"}),
            (cls.rows[BRUSSELS], "2", "500000000", {"move_pct": -20}),
            (cls.rows[BRUSSELS], None, "1000000000", {"move_pct": 0}),
            (de, "3", "329.99", {"exit": "333.34"}),
            (de, None, "990", {"exit": "1 000,01"}),
        ]
        cls.rebound_invalid = [(args, reason) for args, reason in cls.invalid if len(args) == 4]
        # No initial break-even in this tariff. Even a resale right at the
        # cap cannot turn an invalid entry into a complete brief.
        for qty in (None, "1"):
            for sale in ("0", "250000"):
                cls.rebound_invalid.append(((cls.rows["BOLERO-BRU"], qty, "249360.01", {"exit": sale}), "range"))
        cls.rebound_invalid.extend([((de, "1", "990"), "exit"),
                                    ((de, "1", "990", {"move_pct": -21}), "exit"),
                                    ((de, "0", "990", {"exit": "991"}), "quantity"),
                                    ((None, "1", "990", {"exit": "991"}), "tariff")])
        cls.rebound_start = len(inputs)
        inputs.extend(("rebound", *args) for args in cls.rebounds)
        inputs.extend(("rebound", *args) for args, _ in cls.rebound_invalid)
        inputs.extend(("rebound", *args, {"exit": "1000.01"}) for args in cls.bounds)
        inputs.append(("rebound", *cls.bounds[-1], {"exit": "1015.01"}))
        inputs.extend(cls.moves + cls.custom)
        env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
        batch = subprocess.run(["node", "--input-type=commonjs", "-e", BATCH], cwd=ROOT, env=env,
                               input=json.dumps(inputs, default=float, allow_nan=False), encoding="utf-8",
                               capture_output=True, timeout=30, check=True)
        cls.results = json.loads(batch.stdout)
        if len(cls.results) != len(inputs):
            raise AssertionError("Incomplete batch of browser calculations")

    def compare(self, entries, offset):
        for index, (row, quantity, price) in enumerate(entries, offset):
            with self.subTest(tariff=row["id"], quantity=quantity, price=price):
                count = int("".join(quantity.split())) if quantity is not None else None
                amount = Decimal("".join(price.split()).replace(",", "."))
                result = calculate(Purchase(count, amount, row["id"], None))
                self.assertEqual(result["state"], "ESTIMATE")
                actual = self.results[index]
                self.assertEqual(actual, {key: result[key] for key in FIELDS})
                credit = amount * (count or 1) - Decimal(str(result["exit_commission_unchanged"]))
                self.assertEqual(actual["unchanged_credit"], float(credit))

    def test_all_dated_schedules_and_band_edges(self):
        self.assertEqual(len(self.rows), 49)
        self.assertEqual(len(self.grid), 1161)
        self.compare(self.grid, 0)

    def test_french_decimal_comma_and_grouping(self):
        self.compare(self.french, len(self.grid))

    def test_exact_recovery_including_total_only_and_percentage_band(self):
        self.compare(self.reentry, self.reentry_start)
        for i, (row, qty, amount) in enumerate(self.reentry, self.reentry_start):
            with self.subTest(quantity=qty, price=amount):
                result = self.results[i]
                later, recovery = result["later_loss"], result["recovery"]
                if amount == "990.01":
                    self.assertIsNone(later)
                    self.assertIsNone(recovery)
                    continue
                self.assertLess(later["net"], 0)
                self.assertGreater(recovery["value"], later["value"])
                self.assertGreaterEqual(recovery["net"], 0)
                self.assertEqual(recovery["unit_price"] is None, qty is None)
                if amount == "990":
                    self.assertEqual((later["value"], later["net"]), (1000.01, -9.99))
                    self.assertEqual((recovery["value"], recovery["net"]), (1010, 0))
                elif amount == "69880":
                    self.assertEqual((recovery["unit_price"], recovery["net"]), (70045.07, 0.002395))
                else:
                    self.assertEqual((recovery["unit_price"], recovery["net"]), (336.66, 0.01))
                purchase = Purchase(int(qty) if qty else None, Decimal(amount), row["id"], None)
                costs, _ = resolve(purchase)
                buy = commission(costs, purchase.amount, purchase.quantity or 1, True)
                tick = Decimal(str(recovery["unit_price"] if qty else recovery["value"]))
                self.assertEqual(recovery, quote_outcome(purchase, costs, buy, tick))
                self.assertLess(quote_outcome(purchase, costs, buy, tick - Decimal("0.01"))["net"], 0)

    def test_no_extrapolation_or_skipping_a_short_recovery_band(self):
        start = self.reentry_start + len(self.reentry)
        for i, expected in enumerate((None, 1010, 1015), start):
            with self.subTest(expected=expected):
                result = self.results[i]
                self.assertEqual(result["later_loss"]["unit_price"], 1000.01)
                if expected is None:
                    self.assertIsNone(result["recovery"])
                else:
                    self.assertEqual(result["recovery"]["unit_price"], expected)
                    self.assertEqual(result["recovery"]["net"], 0)

    def test_invalid_inputs_return_no_amounts(self):
        offset = len(self.grid) + len(self.french)
        for index, ((_, quantity, price, *scenario), reason) in enumerate(self.invalid, offset):
            with self.subTest(case=index, quantity=quantity, price=price, scenario=scenario, reason=reason):
                self.assertEqual(self.results[index], {"error": reason})

    def test_rebound_from_executed_price_against_exact_decimal_fee_bands(self):
        limit = Decimal("1000000000")
        for i, (row, qty, price, scenario) in enumerate(self.rebounds, self.rebound_start):
            with self.subTest(tariff=row["id"], quantity=qty, price=price, scenario=scenario):
                bands, count = schedule(row["fee"]), int(qty or 1)
                start = Decimal(price)
                if "exit" in scenario:
                    executed = Decimal("".join(scenario["exit"].split()).replace(",", "."))
                else:
                    raw = start * (100 + scenario["move_pct"]) / 100
                    executed = raw // CENT * CENT
                current = count * executed
                result = self.results[i]
                if current > min(bands[-1][0], limit):
                    self.assertEqual(result, {"error": "range"})
                    continue
                empty = dict(from_price=float(executed), to_price=None, at_price=None, prior_net=None,
                             rise_eur=None, rise_pct=None)
                if current == 0:
                    self.assertEqual(result, dict(empty, state="zero"))
                    continue
                debit = count * start + fee_at(bands, count * start)
                net = current - fee_at(bands, current) - debit
                if net >= 0:
                    self.assertEqual(result, dict(empty, state="covered", to_price=float(executed),
                                                  rise_eur=0, rise_pct=0, at_price=float(net)))
                    continue
                step = count * CENT
                target = first_recovery(bands, step, debit, after=current)
                if target is None or target > limit:
                    self.assertEqual(result, dict(empty, state="unavailable"))
                    continue
                self.assertEqual(result, dict(state="below", from_price=float(executed), to_price=float(target / count),
                    rise_eur=float(target - current), rise_pct=float((target - current) * 100 / current),
                    at_price=float(target - fee_at(bands, target) - debit),
                    prior_net=float(target - step - fee_at(bands, target - step) - debit)))
                self.assertLess(result["prior_net"], 0)
                self.assertGreaterEqual(result["at_price"], 0)

    def test_rebound_rejects_bad_input_and_handles_a_second_fee_jump(self):
        offset = self.rebound_start + len(self.rebounds)
        for i, (_, reason) in enumerate(self.rebound_invalid, offset):
            self.assertEqual(self.results[i], {"error": reason})
        start = offset + len(self.rebound_invalid)
        short, exact, crossed, last = self.results[start:start + 4]
        for result, price in ((short, 1000.01), (last, 1015.01)):
            self.assertEqual(result, dict(state="unavailable", from_price=price, to_price=None,
                                          rise_eur=None, rise_pct=None, at_price=None, prior_net=None))
        self.assertEqual((exact["to_price"], exact["prior_net"], exact["at_price"]), (1010, -.01, 0))
        self.assertEqual((crossed["to_price"], crossed["prior_net"], crossed["at_price"]), (1015, -.01, 0))

    def test_move_buttons_match_the_brief_at_every_sampled_fee_edge(self):
        offset = len(self.results) - len(self.custom) - len(self.moves)
        for i, (row, qty, price, move) in enumerate(self.moves, offset):
            with self.subTest(tariff=row["id"], quantity=qty, price=price, move=move):
                raw = Decimal(price) * (100 + move["move_pct"]) / 100
                quoted = (raw * 100 // 1) / 100
                if quoted * int(qty or 1) > schedule(row["fee"])[-1][0]:
                    self.assertEqual(self.results[i], {"error": "range"})
                    continue
                entry = dict(quantity=qty, unit_price=price) if qty else dict(gross_entry=price)
                brief = calculate_brief(dict(tariff=row["id"], account="EUR", quote="EUR", **entry, **move))
                sale = brief["exits"]["move"]
                self.assertEqual(self.results[i], dict(sale, before_tick=float(raw), rounded_down=raw != quoted))

    def test_free_price_including_no_sale_subcent_net_and_last_covered_exit(self):
        for i, (row, qty, price, manual) in enumerate(self.custom, len(self.results) - len(self.custom)):
            with self.subTest(tariff=row["id"], quantity=qty, price=price, exit=manual):
                purchase = Purchase(int(qty) if qty else None, Decimal(price), row["id"], None)
                costs, _ = resolve(purchase)
                buy = commission(costs, purchase.amount, purchase.quantity or 1, True)
                quoted = Decimal(manual["exit"].replace(",", "."))
                sale = quote_outcome(purchase, costs, buy, quoted)
                self.assertEqual(self.results[i], dict(sale, before_tick=float(quoted), rounded_down=False))
