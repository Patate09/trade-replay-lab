"""Exercise the two offline workshop calculators against their Python models."""
import json
import os
import subprocess
import unittest

from base import ROOT
from belgian_tob import DEMO as TOB_DEMO, SCOPE, calculate_tob
from build_demo import data
from common import Problem
from paper_cadence import DEMO as CADENCE_DEMO, FundingError, calculate_cadence


# The batch contains only anonymous data. No input is interpolated into the script.
BATCH = """
const {checkBelgian, checkCadence} = require('./web/charges.js');
let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', () => {
    const outputs = JSON.parse(input).map(([kind, row, fields]) => {
        const before = JSON.stringify([row, fields]);
        let out;
        try {
            out = kind === 'tob' ? checkBelgian(row, fields) : checkCadence(row, fields);
        } catch (error) {
            out = {error: error.message, details: error.details};
        }
        if (before !== JSON.stringify([row, fields])) throw new Error('mutation');
        return out;
    });
    process.stdout.write(JSON.stringify(outputs));
});
"""

BRU = "SAXO-BE-BRU-BRONZE"
TAX = dict(quantity="10", unit_price="50", target="51", stop="48", gap="45", scope=True)
CADENCE = dict(months="12", monthly_quantity="2", unit_price="50", monthly_budget="102", group_months="3")
CADENCE_KEYS = """months monthly_quantity unit_price monthly_budget group_months max_wait_months quantity
                  total_budget gross_entry passive monthly grouped cost_difference""".split()


def batch(cases):
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
    proc = subprocess.run(["node", "--input-type=commonjs", "-e", BATCH], cwd=ROOT, env=env,
                          input=json.dumps(cases, allow_nan=False), encoding="utf-8",
                          capture_output=True, timeout=30, check=True)
    results = json.loads(proc.stdout)
    if len(cases) != len(results):
        raise AssertionError("Incomplete workshop response")
    return results


def expected(kind, row, fields):
    terms = dict(account="EUR", quote="EUR", tariff=row["id"])
    if kind == "tob":
        result = calculate_tob(dict(fields, **terms, scope=SCOPE))
        # Source metadata lives in the page's catalogue, separate from the calculation.
        result["base"].pop("tariff")
        return {key: result[key] for key in ("base", "exits", "two_outcomes")}
    result = calculate_cadence(dict(fields, **terms))
    return {key: result[key] for key in CADENCE_KEYS}


def price(cents):
    return f"{cents // 100},{cents % 100:02d}"


def pair(amount, budget):
    return dict(CADENCE, monthly_quantity="1", months="2", group_months="2",
                unit_price=amount, monthly_budget=budget)


class WorkshopCharges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {row["id"]: row for row in data()["rows"]}

    def compare(self, cases):
        for (kind, row, fields), actual in zip(cases, batch(cases)):
            with self.subTest(kind=kind, schedule=row["id"], fields=fields):
                self.assertEqual(actual, expected(kind, row, fields))

    def test_examples_are_explicit_and_match_both_receipts(self):
        brussels = self.rows[BRU]
        self.assertEqual(expected("tob", brussels, TAX)["exits"], calculate_tob(TOB_DEMO)["exits"])
        self.assertEqual(expected("cadence", brussels, CADENCE)["monthly"],
                         calculate_cadence(CADENCE_DEMO)["monthly"])
        self.compare([("tob", brussels, TAX), ("cadence", brussels, CADENCE)])

    def test_tob_all_brussels_bands_cap_half_cents_and_later_loss(self):
        cases = []
        eligible = [r for r in self.rows.values() if r["market"] == "Brussels"]
        self.assertEqual(len(eligible), 4)
        for row in eligible:
            fee = row["fee"]
            points = [(1, 3), (10, 5000), (1, 2999), (1, 3000), (7, 3571), (39, 717)]
            if fee.get("brackets"):
                for upper, _, _ in fee["brackets"][:-1]:
                    edge = upper * 100 // 37
                    points.extend((37, edge + n) for n in (-1, 0, 1, 2))
            else:
                switch = fee["minimum_quote"] * 1_000_000 // fee["commission_bps"]
                points.extend((1, switch + n) for n in (-1, 0, 1))
                points.extend([(1, 45714285), (1, 45714286), (100, 500000), (1, 99999999999)])
            for q, tick in points:
                fields = dict(TAX, quantity=str(q), unit_price=price(tick), target=price(tick + 1),
                              stop=price(tick - 1), gap=price(tick - 2))
                cases.append(("tob", row, fields))
        for tariff, entry, target in ((BRU, "3018.22", "3044.29"), ("SAXO-BE-BRU-GOLD", "20970.01", "21130"),
                                      ("BOLERO-BRU", "243.27", "249.99"), ("BOLERO-BRU", "243.27", "250.01")):
            cases.append(("tob", self.rows[tariff], dict(TAX, quantity="1", unit_price=entry, target=target)))
        self.compare(cases)

    def test_monthly_and_grouped_all_49_schedules_including_boundaries(self):
        self.assertEqual(len(self.rows), 49)
        cases = []
        for row in self.rows.values():
            fee = row["fee"]
            for months, block, count, amount in ((12, 3, 2, "50,00"), (20, 5, 3, "118.73"), (2, 2, 1, "492.50")):
                fields = dict(months=str(months), group_months=str(block), monthly_quantity=str(count),
                              monthly_budget="1000", unit_price=amount)
                cases.append(("cadence", row, fields))
            edges = [upper * 100 for upper, _, _ in fee.get("brackets", [])]
            if not edges:
                edges = [fee["minimum_quote"] * 1_000_000 // fee["commission_bps"]]
            for i, edge in enumerate(edges):
                for offset in (-1, 0, 1):
                    if fee.get("brackets") and i == len(edges) - 1 and offset == 1:
                        continue
                    cases.append(("cadence", row, pair(price(edge // 2 + offset), "200000")))
        for amount, budget in (("495", "510"), ("600", "607.50")):
            cases.append(("cadence", self.rows["BOLERO-DE"], pair(amount, budget)))
        for amount, budget in (("0.01", "3"), ("1247.01", "1251"), ("3000", "3010"),
                               ("499500000", "500000000")):
            cases.append(("cadence", self.rows[BRU], pair(amount, budget)))
        self.compare(cases)

    def test_funding_error_uses_first_impossible_month_including_sale(self):
        cases = [("cadence", self.rows[code], fields) for code, fields in (
            (BRU, dict(CADENCE, monthly_budget="0")), (BRU, dict(CADENCE, monthly_budget="101,99")),
            ("BOLERO-DE", pair("600", "605")), (BRU, pair("2500.01", "2502.01")), (BRU, pair("0.01", "2.01")))]
        for args, result in zip(cases, batch(cases)):
            with self.subTest(inputs=args[2]), self.assertRaises(FundingError) as error:
                expected(*args)
            self.assertEqual(result, {"error": "budget", "details": error.exception.details})

    def test_bad_levels_periods_ranges_and_unsupported_venues_fail_in_both_engines(self):
        examples = []
        for field in (dict(target="50"), dict(stop="50"), dict(gap="48"), dict(gap="0"),
                      dict(gap="-1"), dict(target="51.001"), dict(stop="1e1")):
            examples.append(("tob", BRU, dict(TAX, **field), "levels"))
        for code, field in (("BOLERO-BRU", dict(target="25001")),
                            ("BOLERO-BRU", dict(quantity="1", unit_price="249000", target="250000")),
                            (BRU, dict(target="100000001")), (BRU, dict(quantity="999999999"))):
            examples.append(("tob", code, dict(TAX, **field), "range"))
        for code, row in self.rows.items():
            if row["market"] != "Brussels":
                examples.append(("tob", code, TAX, "tariff"))
        for field in (dict(months="0"), dict(months="1"), dict(months="21"), dict(months="3.0"),
                      dict(group_months="1"), dict(group_months="5"), dict(group_months="13")):
            examples.append(("cadence", BRU, dict(CADENCE, **field), "periods"))
        for field in (dict(monthly_quantity="999999999"), dict(monthly_budget="999999999"),
                      dict(unit_price="100000000")):
            examples.append(("cadence", BRU, dict(CADENCE, **field), "range"))
        examples.append(("cadence", "BOLERO-BRU", pair("125000.01", "126000"), "range"))
        cases = [(kind, self.rows[code], fields) for kind, code, fields, _ in examples]
        for args, result, example in zip(cases, batch(cases), examples):
            with self.subTest(case=example):
                with self.assertRaises(Problem):
                    expected(*args)
                self.assertEqual(result, {"error": example[-1]})

    def test_boolean_scope_and_strict_unformatted_strings_never_echo_input(self):
        row = self.rows[BRU]
        examples = []
        for value in (False, None, "true", 1, [], {}, "SECRET"):
            examples.append(("tob", row, dict(TAX, scope=value), "scope"))
        for kind, base, count in (("tob", TAX, "quantity"), ("cadence", CADENCE, "monthly_quantity")):
            for key in base:
                missing = {k: v for k, v in base.items() if k != key}
                examples.append((kind, row, missing, "scope" if key == "scope" else "input"))
            for invalid in (None, [], "SECRET", dict(base, account="SECRET"), dict(base, leverage="2")):
                examples.append((kind, row, invalid, "input"))
            for raw in ("", " ", "\n1", "1\n", " 1", "1 ", "1 000", "1\u202f000", "1e2", "1.000", "1,000",
                        "−1", "+1", "-1", "NaN", "Infinity", "0" * 100, "SECRET", 1, True, None, {}):
                examples.append((kind, row, dict(base, unit_price=raw), "price"))
                examples.append((kind, row, dict(base, **{count: raw}), "quantity"))
                if kind == "cadence":
                    examples.append((kind, row, dict(base, monthly_budget=raw), "amounts"))
            for raw in ("0", "1.0", "2,5", "1000000000"):
                examples.append((kind, row, dict(base, **{count: raw}), "quantity"))
            bolero = self.rows["BOLERO-BRU"]
            top = bolero["fee"]["brackets"][0]
            for broken in (None, {}, dict(row, quote="USD"), dict(row, source="SECRET"),
                           dict(row, fee={}), dict(row, fee=dict(row["fee"], extra=True)),
                           dict(bolero, fee=dict(bolero["fee"], brackets=[top, top]))):
                examples.append((kind, broken, base, "tariff"))
        results = batch([item[:3] for item in examples])
        self.assertNotIn("SECRET", json.dumps(results))
        for i, (result, example) in enumerate(zip(results, examples)):
            with self.subTest(case=i):
                self.assertEqual(result, {"error": example[-1]})
