"""Compare the offline browser arithmetic with Python on anonymous paper scenarios."""
import json
import math
import os
import random
import subprocess
import unittest
from datetime import date, timedelta

from base import ROOT
from paper_audit import CURRENCIES as AUDIT_UNITS, DEMO as TARIFF_INPUT, calculate_audit
from paper_flows import CURRENCIES as FLOW_UNITS, DEMO, calculate_flows


BATCH = """
const { checkFlows, checkAudit } = require('./web/insights.js');
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => raw += chunk);
process.stdin.on('end', () => {
    const results = JSON.parse(raw).map(([kind, data]) => {
        try { return (kind === 'flows' ? checkFlows : checkAudit)(data); }
        catch (error) { return {threw: error instanceof Error, echo: String(error).includes('PRIVATE-MARKER')}; }
    });
    // JSON normally converts non-finite numbers to null, concealing a broken ratio.
    process.stdout.write(JSON.stringify(results, (_, v) =>
        typeof v === 'number' && !Number.isFinite(v) ? 'nonfinite' : v));
});
"""
FLOW = """opening closing days flows net change costs gross net_contributions shortfall recovery_pct
index_level total_loss index_recovery_pct twr_pct max_drawdown_pct"""
PERIOD = "date before value flow closing net gross costs return_pct twr_pct index_level total_loss drawdown_pct"
AUDIT = """count positive_gross positive_net gross costs net net_without_best best_net depends_on_best
longest_loss_streak max_drawdown net_stddev profit_factor mean_net extra_cost_to_erase_per_close"""


def batch(inputs):
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
    run = subprocess.run(["node", "--input-type=commonjs", "-e", BATCH], cwd=ROOT, env=env, timeout=30,
                         input=json.dumps(inputs, allow_nan=False), encoding="utf-8", capture_output=True)
    if run.returncode:
        raise AssertionError(run.stderr)
    return zip(inputs, json.loads(run.stdout), strict=True)


def flows(*pairs, opening="1000", start="2024-02-28"):
    day = date.fromisoformat(start)
    return dict(currency="EUR", opening=opening, start=start,
                rows=[dict(date=(day + timedelta(days=i)).isoformat(), value=str(v), flow=str(f))
                      for i, (v, f) in enumerate(pairs, 1)])


def audit(*values, **options):
    return dict(currency="USD", closes=[dict(gross=str(x), costs="0") for x in values], **options)


class WebInsights(unittest.TestCase):
    def fields(self, got, ref, keys):
        # Require the contract and check any extra shared scalar fields as well.
        self.assertFalse(set(keys.split()) - got.keys())
        for key in sorted(ref.keys() & got.keys()):
            actual, expected = got[key], ref[key]
            if isinstance(expected, (dict, list)):
                continue
            if expected is None or isinstance(expected, bool):
                self.assertIs(actual, expected, key)
            elif isinstance(expected, str):
                self.assertEqual(actual, expected, key)
            else:
                self.assertIn(type(actual), (int, float), key)
                if key.endswith("_pct") or key in ("index_level", "mean_net", "net_stddev", "profit_factor",
                                                   "extra_cost_to_erase_per_close"):
                    # Near-zero indices must stay positive, even if TWR displays as −100%.
                    tol = 0 if key == "index_level" else 1e-11
                    self.assertTrue(math.isclose(actual, expected, rel_tol=1e-14, abs_tol=tol),
                                    (key, actual, expected))
                else:
                    self.assertEqual(actual, expected, key)

    def test_pre_flow_valuations_loss_withdrawal_and_almost_total_loss(self):
        cases = [DEMO, flows((0, 0)), flows((800, -800)), flows((1500, -1200), (300, 500)),
                 flows((500, 0), (1000, 0)), flows((1000, 0), start="0099-12-31"),
                 flows(("0.01", "999999999.99"), ("0.01", "0"), opening="1000000000"),
                 flows(*[("0.01", "999999999.99")] * 24, opening="1000000000"),
                 flows(*[("1000000000", "-999999999.99")] * 24, opening="0,01")]
        rng = random.Random(382)
        for currency in sorted(FLOW_UNITS):
            data = flows(*[(rng.randrange(500, 1500), rng.randrange(-400, 500)) for _ in range(24)])
            data["currency"] = currency
            for row in data["rows"]:
                row.update(value=row["value"] + ",01", flow=row["flow"] + ".50", costs="1,05")
            cases.append(data)
        for i, ((_, data), result) in enumerate(batch([("flows", x) for x in cases])):
            with self.subTest(case=i):
                ref = calculate_flows(data)
                self.fields(result, ref, FLOW)
                self.fields(result["cash"], ref["cash"], "closing net unavailable_at")
                for actual, expected in zip(result["rows"], ref["rows"], strict=True):
                    self.fields(actual, expected, PERIOD)

    def test_comma_inputs_use_the_same_cents_and_preserve_half_cent_dispersion(self):
        data = audit("999999999,99", "1000000000", extra_cost_per_close="0,01")
        for row in data["closes"]:
            row["costs"] = "0,02"
        (_, result), = batch([("audit", data)])
        for row in data["closes"]:
            row.update(gross=row["gross"].replace(",", "."), costs="0.02")
        ref = calculate_audit(dict(data, extra_cost_per_close="0.01"))
        self.fields(result, ref, AUDIT)
        self.fields(result["stress"], ref["stress"], "net max_drawdown")
        self.assertEqual(result["net_stddev"], 0.005)

    def test_net_streaks_tied_bests_split_and_stress(self):
        cases = [audit(0), audit(1), audit(-1), audit(7, 7, -7, 0, split_after=2, extra_cost_per_close="0"),
                 audit(-2, -3, 0, -12, 1, -1, split_after=3), audit(5, 3, -2, extra_cost_per_close="2"),
                 audit("999999999.99", "1000000000", split_after=1)]
        rng = random.Random(909)
        for unit in AUDIT_UNITS:
            closes = [dict(gross=f"{rng.randrange(-500, 600)/100:.2f}", costs=f"{rng.randrange(101)/100:.2f}")
                      for _ in range(100)]
            cases.append(dict(currency=unit, closes=closes, split_after=37, extra_cost_per_close="0.01"))
        for i, ((_, data), result) in enumerate(batch([("audit", x) for x in cases])):
            with self.subTest(case=i):
                ref = calculate_audit(data)
                self.fields(result, ref, AUDIT)
                for actual, expected in zip(result["rows"], ref["rows"], strict=True):
                    self.fields(actual, expected, "gross costs net cumulative_net drawdown")
                self.assertIn("split", result)
                if ref["stress"] is not None:
                    self.fields(result["stress"], ref["stress"], "net max_drawdown")
                for actual, expected in ((result, ref), (result["stress"], ref["stress"])):
                    if actual and "split" in actual and expected["split"] is not None:
                        self.fields(actual["split"], expected["split"], "drawdown_change")
                        for side in ("initial", "control"):
                            self.fields(actual["split"][side], expected["split"][side], "count net max_drawdown")

    def test_strict_shapes_dates_ranges_currency_and_no_private_echo(self):
        f, a = flows((100, 0), (90, 0)), audit(1, -1)
        first, last = f["rows"]
        row = a["closes"][0]
        bad_flows = [dict(f, currency="JPY"), dict(f, start="0000-01-01"), dict(f, opening="0"),
                     flows((0, 1)), flows((10, -11)), flows((10, -10), (1, 0)), flows(*[(1, 0)] * 25)]
        for changed in ([], [first, first], [last, first], [dict(first, date="2023-02-29")],
                        [dict(first, costs="1"), last], [dict(first, name="PRIVATE-MARKER")], [None]):
            bad_flows.append(dict(f, rows=changed))
        bad_audits = [TARIFF_INPUT, dict(a, currency="AUD"), audit(), audit(*([1] * 101)),
                      dict(a, closes=[dict(gross="1", entry_costs="1", exit_costs="0")]),
                      dict(a, closes=[dict(row, id="PRIVATE-MARKER")]), dict(a, closes=[dict(gross="1")])]
        bad_audits.extend(dict(a, split_after=x) for x in (0, 2, 1.5, True, "1", None))
        for x in ("-1", "1.001", "1e2", "1000000000.01", "1\n", "PRIVATE-MARKER", 1, True, None):
            bad_flows.extend([dict(f, opening=x), dict(f, rows=[dict(first, value=x)])])
            bad_audits.extend([dict(a, extra_cost_per_close=x), dict(a, closes=[dict(row, costs=x)])])
            if x != "-1":
                bad_flows.append(dict(f, rows=[dict(first, flow=x)]))
                bad_audits.append(dict(a, closes=[dict(row, gross=x)]))
        inputs = [(key, data) for key, base, invalid in (("flows", f, bad_flows), ("audit", a, bad_audits))
                  for data in [None, {}, dict(base, path="PRIVATE-MARKER"), *invalid]]
        for i, ((kind, _), result) in enumerate(batch(inputs)):
            with self.subTest(kind=kind, case=i):
                self.assertEqual(result, {"threw": True, "echo": False})
