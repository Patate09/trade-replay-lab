"""Pure checks on independent paper closes. No trades, journals or external files."""
import argparse
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from base import SKILL
from common import RELEASE
from paper_series import DEMO, answer, calculate_series, command, register
from trade_brief import MAX_BYTES


def parse(*args):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd", required=True))
    return parser.parse_args(args)


def request(data, name="serie"):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
    with io.TextIOWrapper(io.BytesIO(raw)) as stream, patch("sys.stdin", stream):
        return command(parse(name, "--stdin", "--json"))


def series(*trades, tariff=DEMO["tariff"]):
    return dict(account="EUR", quote="EUR", tariff=tariff,
                trades=[dict(quantity=q, unit_price=price, exit=end) for q, price, end in trades])


class PaperSeries(unittest.TestCase):
    def test_demo_matches_both_languages_and_reports_only_dated_terms(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        source = book["sources"]["SAXO-BE"]
        for name, lang, disclaimer in (("serie", "fr", "Aucune prévision"), ("series", "en", "No forecast")):
            args = parse(name, "--demo")
            self.assertEqual(args.language, lang)
            self.assertFalse(args.json)
            actual = command(args)
            self.assertEqual(actual["state"], "ESTIMATE")
            self.assertEqual(actual["version"], RELEASE)
            self.assertTrue(actual["synthetic"] and actual["paper_only"] and actual["sequential"])
            self.assertFalse(actual["compounded"] or actual["forecast"])
            self.assertEqual((actual["count"], actual["gross"], actual["costs"], actual["net"]), (4, 6, 16, -10))
            self.assertEqual((actual["positive_gross"], actual["positive_net"], actual["ties"], actual["losses"]),
                             (3, 1, 1, 2))
            self.assertEqual(actual["gross_winners_not_positive_net"], 2)
            self.assertEqual([r["net"] for r in actual["rows"]], [-2, 6, -14, 0])
            self.assertEqual([r["cumulative_net"] for r in actual["rows"]], [-2, 4, -10, -10])
            self.assertEqual([r["drawdown"] for r in actual["rows"]], [2, 0, 14, 14])
            self.assertEqual(actual["max_drawdown"], 14)
            text = answer(actual, lang)
            self.assertIn(disclaimer, text)
            self.assertIn("avant frais 3/4 · après frais 1/4" if lang == "fr"
                          else "before fees 3/4 · after fees 1/4", text)
            for field in ("url", "effective_from", "consulted_on"):
                self.assertEqual(actual["tariff"][field], source[field])
                self.assertIn(source[field], text)
            self.assertEqual(json.loads(json.dumps(actual, allow_nan=False)), actual)
            self.assertEqual(request(DEMO, name), {**actual, "synthetic": False})

    def test_peak_starts_at_zero_and_cannot_follow_a_later_trough(self):
        loss = (10, 50, 49)
        win = (10, 50, 52)
        a = calculate_series(series(loss, loss, win))
        b = calculate_series(series(loss, win, loss))
        self.assertEqual((a["net"], b["net"]), (-12, -12))
        self.assertEqual((a["max_drawdown"], b["max_drawdown"]), (28, 14))
        self.assertEqual(calculate_series(series(win, win))["max_drawdown"], 0)
        self.assertEqual([r["debit"] for r in a["rows"]], [502, 502, 502])

    def test_actual_exit_is_repriced_across_a_tariff_jump(self):
        data = series((1, 990, 1000), (1, 990, "1000.01"), (1, 1001, 1000), tariff="BOLERO-DE")
        result = calculate_series(data)
        a, b, c = result["rows"]
        self.assertEqual((a["break_even_price"], a["net"], b["break_even_price"], b["net"]),
                         (1000, 0, 1000, -9.99))
        self.assertEqual((b["entry_commission"], b["exit_commission"]), (5, 15))
        self.assertEqual((c["entry_commission"], c["exit_commission"], c["net"]), (15, 5, -21))
        self.assertEqual(result["gross_winners_not_positive_net"], 2)
        self.assertEqual(result["net"], -30.99)
        self.assertIn("2026-01", answer(result, "en"))

    def test_subcent_signs_and_running_totals_survive_before_display_rounding(self):
        loss = (1, "2496,01", "2500.01")
        win = (1, "2504.24", "2508.25")
        actual = request(series(loss, win, loss))
        self.assertEqual((actual["positive_net"], actual["losses"], actual["ties"]), (1, 2, 0))
        self.assertEqual([r["cumulative_net"] for r in actual["rows"]], [-0.000008, 0, -0.000008])
        self.assertEqual((actual["net"], actual["max_drawdown"]), (-0.000008, 0.000008))
        self.assertIn("−0,000008 €", answer(actual, "fr"))

    def test_explicit_zero_has_no_sale_commission(self):
        actual = request(series((10, 50, 0)))
        self.assertEqual((actual["gross"], actual["costs"], actual["net"]), (-500, 2, -502))
        self.assertEqual(actual["rows"][0]["exit_commission"], 0)
        self.assertIn("no recovery or resale", answer(actual, "en"))

    def test_documented_ceiling_inclusive_and_no_partial_result_above_it(self):
        for price, end in ((500, "250000.01"), (249361, 250000)):
            result = request(series((1, 500, 500), (1, price, end), tariff="BOLERO-BRU"))
            self.assertEqual((result["state"], result["reason"]), ("INCOMPLETE", "range"))
            self.assertNotIn("rows", result)
        self.assertEqual(request(series((1, 249360, 250000), tariff="BOLERO-BRU"))["ties"], 1)

    def test_strict_envelope_and_no_echo_of_bad_or_mixed_rows(self):
        good = DEMO["trades"][0]
        bad = [None, [], {}, dict(DEMO, account="USD"), dict(DEMO, quote="CHF"), dict(DEMO, trades=[]),
               dict(DEMO, tariff="IBKR-BE-EUR"), dict(DEMO, tariff="FAKE-PRIVATE"),
               dict(DEMO, path="FAKE-PRIVATE"), dict(DEMO, trades=[good] * 101)]
        bad.extend({k: v for k, v in DEMO.items() if k != missing} for missing in DEMO)
        for change in (dict(tariff="BOLERO-BRU"), dict(id="FAKE-PRIVATE"), dict(stop=10), dict(quantity=False),
                       dict(quantity=0), dict(quantity=1.5), dict(exit="FAKE-PRIVATE"), dict(exit=-1),
                       dict(exit=None), dict(unit_price=0), dict(unit_price="0.001")):
            bad.append(dict(DEMO, trades=[good, {**good, **change}]))
        for missing in good:
            bad.append(dict(DEMO, trades=[good, {k: v for k, v in good.items() if k != missing}]))
        for i, data in enumerate(bad):
            with self.subTest(case=i):
                result = request(data)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertTrue(result["paper_only"])
                self.assertEqual(answer(result, "fr"), result["message"])
                self.assertNotIn("FAKE-PRIVATE", json.dumps(result))
                self.assertTrue({"rows", "tariff", "net", "gross", "costs"}.isdisjoint(result))

    def test_stream_limits_and_parser_modes(self):
        repeated = dict(DEMO, trades=[DEMO["trades"][0]] * 100)
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            result = request(repeated, "series")
        self.assertEqual((result["count"], result["net"], result["max_drawdown"]), (100, -200, 200))
        good = json.dumps(DEMO).encode()
        for raw in (b"", b"\xff", good + good, b" " * MAX_BYTES + good, good[:-1] + b',"trades":[]}',
                    good.replace(b'"exit":', b'"exit":1,"exit":'), good.replace(b'"50.20"', b'NaN'),
                    good.replace(b'"50.20"', b'5.02e1')):
            self.assertEqual(request(raw, "series")["state"], "INCOMPLETE")
        self.assertNotEqual(request({})["message"], request({}, "series")["message"])
        for args in (("serie",), ("series", "--demo", "--stdin"), ("serie", "--std")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse(*args)
