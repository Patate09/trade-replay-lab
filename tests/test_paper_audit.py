"""Anonymous paper-close checks. No external data or launcher required."""
import argparse
import contextlib
import io
import itertools
import json
import re
import unittest
from unittest.mock import patch

from base import SKILL
from common import RELEASE
from paper_audit import DEMO, answer, calculate_audit, command, register
from paper_series import DEMO as SERIES_DEMO, calculate_series
from trade_brief import MAX_BYTES


def parse(*args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd", required=True))
    return parser.parse_args(args)


def request(data, name="robustesse"):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    with io.TextIOWrapper(io.BytesIO(raw)) as stream, patch("sys.stdin", stream):
        return command(parse(name, "--stdin", "--json"))


def values(*amounts, **options):
    return dict(currency="USD", closes=[dict(gross=x, costs=0) for x in amounts], **options)


class PaperAudit(unittest.TestCase):
    def test_examples_from_the_bundled_guide(self):
        guide = (SKILL / "references/AUDIT.md").read_text(encoding="utf-8")
        series, declared = re.findall(r"```json\n(.*?)\n```", guide, flags=re.S)
        self.assertEqual(json.loads(series), DEMO)
        self.assertEqual(request(series.encode())["split"]["drawdown_change"], 12)
        report = request(declared.encode(), "robustness")
        self.assertEqual((report["gross"], report["costs"], report["net"]), (9, 4, 5))
        self.assertEqual((report["net_without_best"], report["stress"]["net"]), (-5, 0))

    def test_demo_uses_series_rows_and_the_same_dated_terms_in_both_languages(self):
        self.assertEqual(DEMO, {**SERIES_DEMO, "split_after": 2})
        source = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))["sources"]["SAXO-BE"]
        series = calculate_series(SERIES_DEMO)
        self.assertIsNone(calculate_audit(SERIES_DEMO)["split"])
        expected = request(DEMO)
        self.assertEqual({key: expected[key] for key in series}, series)
        for name, lang, warning in (("robustesse", "fr", "Aucune prévision"), ("robustness", "en", "No forecast")):
            args = parse(name, "--demo")
            self.assertEqual(args.language, lang)
            self.assertFalse(args.json)
            result = command(args)
            self.assertEqual(result, {**expected, "synthetic": True})
            self.assertEqual((result["version"], result["state"], result["mode"]), (RELEASE, "ESTIMATE", "series"))
            self.assertEqual((result["gross"], result["costs"], result["net"]), (6, 16, -10))
            self.assertEqual((result["mean_net"], result["profit_factor"], result["net_without_best"]), (-2.5, .375, -16))
            self.assertAlmostEqual(result["net_stddev"] ** 2, 52.75)
            self.assertIsNone(result["stress"])
            self.assertIsNone(result["depends_on_best"])
            self.assertIsNone(result["extra_cost_to_erase_per_close"])
            split = result["split"]
            self.assertEqual((split["initial"]["max_drawdown"], split["control"]["max_drawdown"]), (2, 14))
            self.assertTrue(split["drawdown_worsened"])
            self.assertEqual(split["drawdown_change"], 12)
            text = answer(result, lang)
            self.assertIn(warning, text)
            self.assertIn("Petit échantillon" if lang == "fr" else "Small sample", text)
            for key in ("url", "effective_from", "consulted_on"):
                self.assertIn(source[key], text)
            self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_declared_totals_and_both_sides_never_load_a_schedule(self):
        closes = [dict(gross=12, costs=2), dict(gross=-3, entry_costs=1, exit_costs=1)]
        for currency in ("EUR", "USD", "GBP", "CHF", "CAD"):
            with self.subTest(currency=currency), patch("paper_audit.calculate_series", side_effect=AssertionError), \
                    patch("socket.socket.connect", side_effect=AssertionError), \
                    patch("sqlite3.connect", side_effect=AssertionError):
                result = request(dict(currency=currency, closes=closes), "robustness")
                self.assertEqual((result["account"], result["quote"], result["per_base"]), (currency, currency, 1))
                self.assertTrue(result["sequential"] and result["paper_only"])
                self.assertFalse(result["compounded"] or result["forecast"])
                self.assertEqual(result["scope"], "declared_costs_only")
                self.assertIsNone(result["tariff"])
                first, second = result["rows"]
                self.assertEqual((first["cost_basis"], second["cost_basis"]), ("declared_total", "declared_by_side"))
                self.assertNotIn("entry_costs", first)
                self.assertEqual((second["entry_costs"], second["exit_costs"], second["costs"]), (1, 1, 2))
                self.assertEqual((result["gross"], result["costs"], result["net"]), (9, 4, 5))
                self.assertEqual((result["profit_factor"], result["extra_cost_to_erase_per_close"]), (2, 2.5))
                self.assertTrue(result["depends_on_best"])
                self.assertEqual((result["mean_net"], result["net_stddev"], result["net_without_best"]), (2.5, 7.5, -5))
                self.assertIn("no tariff", answer(result, "en"))
                self.assertIn(currency, answer(result, "fr"))

    def test_equivalent_declared_costs_reproduce_dated_eur_measures_and_stress(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        ids = [row["id"] for row in book["equity"]
               if row["source"] in ("SAXO-BE", "BOLERO") and row["quote"] == "EUR"]
        self.assertIn(DEMO["tariff"], ids)
        for tariff in ids:
            with self.subTest(tariff=tariff):
                result = calculate_audit(dict(DEMO, tariff=tariff, extra_cost_per_close="0.000001"))
                closes = [dict(gross=r["gross"], entry_costs=r["entry_commission"], exit_costs=r["exit_commission"])
                          for r in result["rows"]]
                declared = calculate_audit(dict(currency="EUR", closes=closes, split_after=2,
                                                extra_cost_per_close="0.000001"))
                for key in result.keys() - {"rows", "mode", "tariff", "scope"}:
                    self.assertEqual(result[key], declared[key], key)

    def test_remove_exactly_one_best_even_on_ties_or_a_single_close(self):
        for amounts, best_count, remaining, reliant in (((7, 7, -7, 0), 2, 0, True), ((7, 7, -6), 2, 1, False),
                                                         ((7,), 1, 0, True), ((-1, -3, -1), 2, -4, None),
                                                         ((0, 0), 2, 0, None), ((1, -1), 1, -1, None)):
            result = calculate_audit(values(*amounts))
            self.assertEqual((result["best_count"], result["net_without_best"]), (best_count, remaining))
            self.assertIs(result["depends_on_best"], reliant)
            self.assertIs(result["extra_cost_to_erase_per_close"] is None, sum(amounts) <= 0)
        self.assertEqual(calculate_audit(values(-1, -3))["profit_factor"], 0)
        for x in (0, 1):
            single = calculate_audit(values(x))
            self.assertIsNone(single["profit_factor"])
            self.assertEqual(single["net_stddev"], 0)
            self.assertIn("undefined", answer(single, "en"))

    def test_loss_runs_are_broken_by_zero_and_the_longest_can_be_the_least_expensive(self):
        result = calculate_audit(values(-1, -2, 0, -12, 1, -1, -1, -1))
        self.assertEqual((result["longest_loss_streak"], result["largest_streak_loss"]), (3, 12))
        self.assertEqual((result["sum_net_gains"], result["sum_net_losses_abs"]), (1, 18))
        self.assertEqual((result["losses"], result["ties"], result["max_drawdown"]), (6, 1, 17))

    def test_order_and_control_reset_verified_against_all_pairs_of_closes(self):
        def decline(seq):
            path = [sum(seq[:i]) for i in range(len(seq) + 1)]
            return max(peak - trough for i, peak in enumerate(path) for trough in path[i:])

        for seq in itertools.product((-2, 0, 3), repeat=4):
            data = values(*seq, split_after=2, extra_cost_per_close=1)
            base = calculate_audit(data)
            for summary, fee in ((base, 0), (base["stress"], 1)):
                nets = [x - fee for x in seq]
                split = summary["split"]
                a, b = decline(nets[:2]), decline(nets[2:])
                self.assertEqual(summary["max_drawdown"], decline(nets))
                self.assertEqual((split["initial"]["max_drawdown"], split["control"]["max_drawdown"]), (a, b))
                self.assertEqual((split["drawdown_change"], split["drawdown_worsened"]), (b - a, b > a))
                self.assertEqual(summary["net"], split["initial"]["net"] + split["control"]["net"])

    def test_stress_is_added_once_per_close_and_never_implicitly(self):
        base = values(5, 3, -2)
        self.assertIsNone(calculate_audit(base)["stress"])
        for extra, net, wins, ties in ((0, 6, 2, 0), (2, 0, 2, 0), (3, -3, 1, 1)):
            result = request(dict(base, extra_cost_per_close=extra))
            self.assertEqual([r["net"] for r in result["rows"]], [5, 3, -2])
            self.assertEqual(result["extra_cost_to_erase_per_close"], 2)
            stress = result["stress"]
            self.assertEqual((stress["gross"], stress["costs"], stress["additional_costs"]), (6, 3 * extra, 3 * extra))
            self.assertEqual((stress["net"], stress["positive_net"], stress["ties"]), (net, wins, ties))
            self.assertIn("Surcoût fictif", answer(result, "fr"))

    def test_subcent_signs_and_large_almost_equal_amounts(self):
        data = values("0.000001", *([0] * 99), split_after=99, extra_cost_per_close="0.000001")
        res = request(data)
        self.assertEqual((res["mean_net"], res["extra_cost_to_erase_per_close"]), (1e-8, 1e-8))
        self.assertEqual((res["stress"]["losses"], res["stress"]["ties"]), (99, 1))
        self.assertFalse(res["small_sample"])
        self.assertTrue(res["split"]["control"]["small_sample"])
        self.assertIn("0,00000001 USD", answer(res, "fr"))
        raw = b'{"currency":"USD","closes":[{"gross":0.000001,"costs":0.000002}]}'
        self.assertEqual(request(raw)["net"], -0.000001)
        self.assertEqual(calculate_audit(values(.000001))["net"], .000001)
        large = request(values(*(["999999999.999999", "999999999.999998"] * 49)))
        self.assertEqual(large["net_stddev"], 0.0000005)
        self.assertEqual(large["exact_amounts"]["net"], "97999999999.999853")
        self.assertIn("97999999999.999853 USD", answer(large, "en"))

    def test_dated_pricing_rechecks_bracket_zero_exit_and_precision(self):
        a = dict(quantity=1, unit_price=990, exit=1000)
        result = request(dict(DEMO, tariff="BOLERO-DE", trades=[a, dict(a, exit="1000.01"), dict(a, exit=0)]))
        self.assertEqual([row["net"] for row in result["rows"]], [0, -9.99, -995])
        self.assertEqual(result["gross_winners_not_positive_net"], 2)
        self.assertIn("2026-01", answer(result, "en"))
        self.assertIn("aucune récupération ni revente", answer(result, "fr"))
        subcent = dict(quantity=1, unit_price="2496.01", exit="2500.01")
        self.assertEqual(request(dict(SERIES_DEMO, trades=[subcent]))["net"], -0.000008)
        invalid = request(dict(DEMO, tariff="BOLERO-BRU", trades=[a, dict(a, exit="250000.01")]))
        self.assertEqual((invalid["state"], invalid["reason"]), ("INCOMPLETE", "range"))
        self.assertNotIn("rows", invalid)

    def test_strict_envelope_and_row_types_with_no_partial_result_or_raw_input(self):
        data = values(1, -2)
        row = data["closes"][0]
        bad = [None, [], {}, dict(data, path="PRIVATE-MARKER"), dict(data, tariff=DEMO["tariff"]),
               dict(data, trades=DEMO["trades"]), dict(DEMO, currency="EUR"), dict(DEMO, account="GBP"),
               dict(DEMO, tariff="PRIVATE-MARKER"), dict(DEMO, trades=[row]), dict(data, closes={}),
               dict(data, closes=[]), dict(data, closes=[row] * 101), dict(closes=[row]), dict(currency="CAD")]
        bad.extend(dict(data, currency=x) for x in ("usd", "JPY", "PRIVATE-MARKER", [], None))
        bad.extend(dict(data, split_after=x) for x in (0, 2, -1, True, 1.0, "1", None, [1]))
        for x in (-1, None, False, [], "1e2", "0.0000001", "PRIVATE-MARKER", "1,000", 1000000001):
            bad.append(dict(data, extra_cost_per_close=x))
            bad.append(dict(data, closes=[row, dict(row, costs=x)]))
            if x != -1:
                bad.append(dict(data, closes=[row, dict(row, gross=x)]))
        for extra in (None, {}, dict(gross=1), dict(costs=0), dict(gross=1, exit_costs=0),
                      dict(gross=1, entry_costs=0, exit_costs=-1), dict(row, entry_costs=0, exit_costs=0),
                      dict(row, id="PRIVATE-MARKER"), dict(row, net=1), dict(row, currency="USD")):
            bad.append(dict(data, closes=[row, extra]))
        for i, rejected in enumerate(bad):
            with self.subTest(case=i):
                result = request(rejected)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertTrue(result["paper_only"])
                self.assertEqual(answer(result, "fr"), result["message"])
                self.assertNotIn("PRIVATE-MARKER", json.dumps(result))
                self.assertTrue({"rows", "tariff", "net", "gross", "costs", "stress", "split"}.isdisjoint(result))

    def test_stdin_byte_limits_duplicate_keys_and_invalid_command_modes(self):
        raw = b'{"currency":"USD","closes":[{"gross":1,"costs":0}]}'
        self.assertEqual(request(raw.ljust(MAX_BYTES))["state"], "ESTIMATE")
        invalid = [b"", b"\xff", raw + raw, raw.ljust(MAX_BYTES + 1), b"[" * 1500 + b"]" * 1500,
                   raw.replace(b'"costs":', b'"costs":1,"costs":'), raw[:-1] + b',"currency":"USD"}']
        invalid.extend(raw.replace(b"1", token) for token in (b"NaN", b"-Infinity", b"1e0", b"0.0000001"))
        for data in invalid:
            self.assertEqual(request(data, "robustness")["state"], "INCOMPLETE")
        self.assertNotEqual(request({})["message"], request({}, "robustness")["message"])
        for args in (("robustesse",), ("robustness", "--demo", "--stdin"), ("robustesse", "--std"),
                     ("robustness", "--demo", "--out", "file"), ("robustness", "--stdin", "unwanted")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse(*args)
