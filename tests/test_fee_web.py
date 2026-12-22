"""Cross-check the static page and Python on fictional purchases, using one local Node process."""

import json
import os
import subprocess
import unittest
from decimal import Decimal

from base import ROOT, SKILL
from before_buy import calculate
from fee_question import Purchase
from test_fee_question import BRUSSELS
from test_fee_threshold import sample_entries, schedule


# All prices, quantities and public catalogue rows travel over stdin as data, never as code.
BATCH = """
const {checkFees} = require('./web/fees.js');
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => raw += chunk);
process.stdin.on('end', () => {
    const results = JSON.parse(raw).map(args => {
        try { return checkFees(...args); }
        catch (error) { return {error: error.message}; }
    });
    process.stdout.write(JSON.stringify(results));
});
"""
FIELDS = """quantity unit_price gross_entry entry_commission exit_commission_unchanged
debit unchanged_credit unchanged_net zero_value_net break_even_price break_even_value
rise_pct rise_eur rise_per_share at_break_even previous_tick later_loss""".split()


def invalid_cases(rows):
    row = rows[BRUSSELS]
    for price in ("", " ", "0", "0,00", "-1", "+50", "1.234", "1,000", "1 00", "1e2", "50 €",
                  "NaN", "Infinity", "=1+2", "50\n", "0" * 50, 50, None):
        yield (row, "1", price), "price"
    for quantity in ("", "0", "1,5", "2.0", "1e2", "1 00", "-1", "3\t", "1000000000", 10, True):
        yield (row, quantity, "50"), "quantity"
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

    def test_invalid_inputs_return_no_amounts(self):
        offset = len(self.grid) + len(self.french)
        for index, ((_, quantity, price), reason) in enumerate(self.invalid, offset):
            with self.subTest(case=index, quantity=quantity, price=price, reason=reason):
                self.assertEqual(self.results[index], {"error": reason})
