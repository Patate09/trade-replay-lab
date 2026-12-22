"""Compare offline sale values and funding needs at the same hypothetical prices."""
import json
import os
import subprocess
import unittest

from base import ROOT
from build_demo import data
from common import Problem
from paper_shock import calculate_shock


BATCH = """
const {checkShock} = require('./web/charges.js');
if (typeof checkShock !== 'function') throw new Error('checkShock missing');
let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', () => {
    const outputs = JSON.parse(input).map(([row, fields]) => {
        const before = JSON.stringify([row, fields]);
        let out;
        try { out = checkShock(row, fields); }
        catch (error) {
            out = {threw: error instanceof Error, echo: (String(error) + JSON.stringify(error)).includes('PRIVATE')};
        }
        if (before !== JSON.stringify([row, fields])) throw new Error('mutation');
        return out;
    });
    process.stdout.write(JSON.stringify(outputs, (_, value) =>
        typeof value === 'number' && !Number.isFinite(value) ? 'nonfinite' : value));
});
"""
BRU = "SAXO-BE-BRU-BRONZE"
KEYS = "cash current shocked liquidation_loss displayed_loss zero limit passive positions".split()


def batch(cases):
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
    proc = subprocess.run(["node", "--input-type=commonjs", "-e", BATCH], cwd=ROOT, env=env,
                          input=json.dumps(cases, allow_nan=False), encoding="utf-8",
                          capture_output=True, timeout=30)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    results = json.loads(proc.stdout)
    if len(cases) != len(results):
        raise AssertionError("Incomplete liquidation batch")
    return results


def position(current, shocked, quantity=1):
    return dict(quantity=str(quantity), current=str(current), shocked=str(shocked))


def portfolio(*positions, cash="0", **options):
    return dict(cash=cash, positions=list(positions), **options)


def price(cents):
    return f"{cents // 100},{cents % 100:02d}"


def python_result(row, fields):
    return calculate_shock(dict(fields, account="EUR", quote="EUR", tariff=row["id"]))


class WebShock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {row["id"]: row for row in data()["rows"]}

    def compare(self, cases):
        results = batch(cases)
        for i, ((row, fields), actual) in enumerate(zip(cases, results)):
            with self.subTest(schedule=row["id"], case=i):
                ref = python_result(row, fields)
                self.assertEqual({k: actual[k] for k in KEYS}, {k: ref[k] for k in KEYS})
        return results

    def test_all_schedules_at_minimum_switches_steps_and_inclusive_upper_bounds(self):
        self.assertEqual(len(self.rows), 49)
        cases = []
        for row in self.rows.values():
            fee = row["fee"]
            cases.append((row, portfolio(position("0.01", 0), position("0.02", "0.01"),
                                         position("50.01", 40, 7), cash="0,01")))
            bands = fee.get("brackets") or [(1_000_000_000, fee["minimum_quote"], fee["commission_bps"])]
            edges, cap = set(), 0
            for upper, floor, rate in bands:
                if fee.get("brackets"):
                    edges.add(upper * 100)
                if floor and rate:
                    switch = int(floor * 1_000_000 // rate)
                    if cap <= switch <= upper * 100:
                        edges.add(switch)
                cap = upper * 100
            for edge in sorted(edges):
                lines = [position(price(edge), price(edge - 1))]
                if edge < cap:
                    lines += [position(price(edge + 1), price(edge)),
                              position(price(edge // 37 + 1), price(edge // 37), 37)]
                cases.append((row, portfolio(*lines, basis="liquidation", loss_limit="0")))
        self.compare(cases)

    def test_demo_both_limits_micro_euros_and_signed_losses_at_a_fee_jump(self):
        row = self.rows[BRU]
        demo = portfolio(position(100, 80, 30), position(50, 40, 10), cash="500", loss_limit="700")
        micro = portfolio(position("2500.01", "2500.00"), basis="liquidation", loss_limit="0.01")
        jump = portfolio(position("1000.01", 1000), basis="liquidation", loss_limit="1.23")
        exact = dict(demo, basis="liquidation", loss_limit="699,60")
        a, b, small, step, tie = self.compare([(row, dict(demo, basis="liquidation")),
                                              (row, dict(demo, basis="displayed")), (row, micro),
                                              (self.rows["BOLERO-DE"], jump), (row, exact)])
        self.assertEqual((a["current"]["net"], a["shocked"]["net"], a["zero"]["net"]), (3995.6, 3296, 500))
        self.assertEqual((a["limit"]["loss"], a["limit"]["remaining"]), (699.6, .4))
        self.assertEqual((b["limit"]["loss"], b["limit"]["excess"]), (704, 4))
        self.assertEqual((small["liquidation_loss"], small["limit"]["remaining"]), (.009992, .000008))
        self.assertEqual((step["liquidation_loss"], step["displayed_loss"], step["limit"]["remaining"]),
                         (-9.99, 5.01, 1.23))
        self.assertEqual((tie["limit"]["remaining"], tie["limit"]["excess"]), (0, 0))

    def test_zero_skips_sale_and_debits_can_require_cash_even_with_a_positive_balance(self):
        tiny = portfolio(position("0.01", 0))
        mixed = portfolio(position(10, "0.01"), position(20, 10), position("0.01", 0), position("0.02", "0.02"),
                          cash="1")
        cases = [tiny, dict(tiny, cash="1.99"), mixed, portfolio(*([position(1, 1)] * 12)),
                 portfolio(position(1, "0.99", 999999999), cash="1"),
                 portfolio(position("999999999.99", "999999999.98"), cash="0.01")]
        loss, flat, funded, *rest = self.compare([(self.rows[BRU], x) for x in cases])
        self.assertIsNone(loss["passive"])
        self.assertEqual(loss["current"]["final_shortfall"], 1.99)
        self.assertEqual((loss["shocked"]["commission"], loss["shocked"]["net"]), (0, 0))
        self.assertEqual(flat["passive"]["capital"], 0)
        post = funded["shocked"]
        self.assertEqual((post["cash_required"], post["cash_shortfall"], post["final_shortfall"]), (3.97, 2.97, 0))
        self.assertEqual([x["current"]["gross"] for x in rest], [12, 1_000_000_000, 1_000_000_000])
        self.assertEqual(rest[-1]["liquidation_loss"], .009992)

    def test_invalid_limits_shapes_prices_and_out_of_scope_amounts_fail_without_echo(self):
        row, line = self.rows[BRU], position(10, 9)
        base = portfolio(line)
        bad = [{}, dict(cash="0"), dict(positions=[line]), dict(base, path="PRIVATE"), portfolio(), portfolio(*([line] * 13)),
               portfolio(None), portfolio(dict(line, symbol="PRIVATE")), portfolio(position(10, 11)),
               portfolio(position(0, 0)), portfolio(position(1, 0, 0)), portfolio(position(1, 0, 1000000000)),
               portfolio(position(500000000, 0), position(500000000, 0), cash="0.01"),
               dict(base, basis="displayed"), dict(base, loss_limit="10"),
               dict(base, basis="displayed", loss_limit="1000000000.01"),
               dict(base, basis="PRIVATE", loss_limit="10"), dict(base, basis="liquidation", loss_limit="-1")]
        for key in line:
            bad.append(portfolio({k: v for k, v in line.items() if k != key}))
        for raw in ("", "-1", "1.001", "1e2", "1\n", "PRIVATE", True, None, {}):
            bad.extend([dict(base, cash=raw), dict(base, basis="displayed", loss_limit=raw)])
            bad.extend(portfolio(dict(line, **{key: raw})) for key in line)
        cases = [(row, fields) for fields in bad]
        for tariff in self.rows.values():
            bands = tariff["fee"].get("brackets")
            if bands:
                cases.append((tariff, portfolio(position(price(bands[-1][0] * 100 + 1), 0))))
        for i, (tariff, fields) in enumerate(cases):
            with self.subTest(case=i):
                with self.assertRaises(Problem) as failure:
                    python_result(tariff, fields)
                self.assertNotIn("PRIVATE", str(failure.exception))
        # The browser accepts only unformatted strings and gets its schedule separately.
        cases.extend((row, fields) for fields in (None, [], dict(base, account="PRIVATE"), dict(base, cash=1),
                     dict(base, basis="displayed", loss_limit=10), portfolio(dict(line, quantity=1)),
                     portfolio(dict(line, current=10)), portfolio(dict(line, shocked=0))))
        cases.extend((broken, base) for broken in (None, {}, dict(row, quote="USD"),
                                                   dict(row, source="PRIVATE"), dict(row, fee={})))
        for i, result in enumerate(batch(cases)):
            with self.subTest(case=i):
                self.assertEqual(result, {"threw": True, "echo": False})
