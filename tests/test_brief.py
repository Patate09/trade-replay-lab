"""Conversation paths for an agent, using only anonymous exercises and fake rates."""

import io
import json
import subprocess
import sys
from unittest.mock import patch

from base import Local, ROOT, SKILL
from brief_view import answer
from fee_question import QuestionError
from run import execute, parser
from trade_brief import DEMO, EXERCISES, MAX_BYTES, calculate_brief


def request(data, lang="bilan"):
    raw = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
    with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(raw))):
        return execute(parser().parse_args([lang, "--stdin"]))


class PaperBrief(Local):
    def test_real_stdin_and_laboratory_run_from_a_different_working_directory(self):
        for main in (SKILL/"scripts/run.py", ROOT/"replay.py"):
            example = {**EXERCISES["risk"], "unit_price": "50,00"}
            p = subprocess.run([sys.executable, "-B", "-S", str(main), "bilan", "--stdin", "--json"],
                               input=json.dumps(example).encode(), cwd=self.d, capture_output=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            actual = json.loads(p.stdout)
            self.assertEqual(actual, calculate_brief(example))
            self.assertFalse(actual["synthetic"])
            self.assertTrue(actual["paper_only"])
            self.assertFalse(list(self.d.iterdir()))

    def test_exercises_and_numbers_survive_both_languages_without_writing(self):
        for fr, en in (("defi", "challenge"), ("risque", "risk"), ("comparer", "compare"),
                       ("palier", "step"), ("rebond", "rebound")):
            copies = []
            for name, lang, demo in (("bilan", "fr", fr), ("brief", "en", en)):
                data = execute(parser().parse_args([name, "--demo", demo]))
                self.assertTrue(data["synthetic"])
                self.assertEqual(data["state"], "ESTIMATE")
                self.assertTrue(data["paper_only"])
                text = answer(data, lang)
                self.assertIn(data["base"]["tariff"]["url"], text)
                self.assertIn(data["base"]["tariff"]["dated"], text)
                self.assertIn(data["base"]["tariff"]["consulted_on"], text)
                if en == "compare":
                    self.assertIn(data["alternative"]["tariff"]["url"], text)
                copies.append(data)
            self.assertEqual(*copies)
        self.assertFalse(list(self.d.iterdir()))

    def test_rebound_is_one_alternative_sale_from_the_mark_not_a_second_round_trip(self):
        data = execute(parser().parse_args(["bilan", "--demo", "rebond"]))
        self.assertEqual(data["rebound"], dict(state="below", from_price=40, to_price=50.40, rise_eur=104,
                                               rise_pct=26, at_price=0, prior_net=-.10))
        self.assertEqual((data["base"]["debit"], data["base"]["rise_pct"]), (502, .8))
        self.assertEqual((data["exits"]["move"]["value"], data["exits"]["move"]["net"]), (400, -104))
        self.assertEqual(set(data["exits"]), {"flat", "move"})
        self.assertIsNone(data["two_outcomes"])
        fr, en = answer(data, "fr"), answer(data, "en")
        self.assertIn("−104,00 € net · Après variation, équilibre à +26 % (+104,00 € brut)", fr.splitlines()[0])
        self.assertIn("−€104.00 net · After the move, break-even at +26% (+€104.00 gross)", en.splitlines()[0])
        self.assertIn("10 × (50,40 € − 40,00 €) = 104,00 €", fr)
        self.assertIn("104,00 € ÷ 400,00 € × 100 = +26 %", fr)
        self.assertIn("+25 % ramène à la valeur d’achat. Il reste −4,00 € net", fr)
        self.assertIn("+25% only restores the entry value. That leaves −€4.00 net", en)
        self.assertIn("sans rachat", fr)
        self.assertIn("€104.00 ÷ €400.00 × 100 = +26%", en)
        self.assertIn("no repurchase", en)

    def test_rebound_uses_the_tradable_tick_and_notional_only_remains_a_total(self):
        d = request(dict(DEMO, unit_price="50,45", move_pct="-20,1"))
        self.assertTrue(d["assumptions"]["move"]["rounded_down"])
        r = d["rebound"]
        self.assertEqual((r["from_price"], r["to_price"], r["rise_eur"]), (40.30, 50.85, 105.50))
        self.assertAlmostEqual(r["rise_pct"], 105.5 / 403 * 100)
        total = request(dict(gross_entry=500, tariff=DEMO["tariff"], quote="EUR", account="EUR", move_pct=-20))
        self.assertEqual(total["rebound"], dict(state="below", from_price=400, to_price=504, rise_eur=104,
                                                rise_pct=26, at_price=0, prior_net=-.01))
        self.assertIn("400,00 € → 504,00 € pour la ligne", answer(total, "fr"))
        self.assertNotIn("per share", answer(total, "en"))

    def test_cent_rounding_shows_the_actual_move_in_the_verdict(self):
        tiny = calculate_brief(dict(DEMO, quantity=10000, unit_price="0.02", move_pct=-20))
        self.assertIn("-20 % demandée, -50 % après arrondi", answer(tiny, "fr").splitlines()[0])
        self.assertIn("+200 % (+200,00 € brut)", answer(tiny, "fr").splitlines()[0])
        flat = calculate_brief(dict(DEMO, quantity=1000, unit_price=1, move_pct=0.99))
        self.assertIn("0.99% requested, 0% after rounding", answer(flat, "en").splitlines()[0])

    def test_rebound_has_no_inferred_mark_or_second_case_and_preserves_a_covered_price(self):
        for data in (DEMO, EXERCISES["risk"], dict(DEMO, target=55), dict(DEMO, stop=49)):
            self.assertNotIn("rebound", calculate_brief(data))
        data = calculate_brief(dict(EXERCISES["compare"], exit="51", move_pct=-20, loss_limit=5))
        self.assertEqual(data["exits"]["move"]["net"], -104)
        self.assertEqual(data["limits"]["loss"]["exceeded_by"], {"move": 99})
        self.assertEqual(data["rebound"], dict(state="covered", from_price=51, to_price=51,
                                               rise_eur=0, rise_pct=0, at_price=6, prior_net=None))
        self.assertIn("Sortie saisie · 51,00 €", answer(data, "fr"))
        for obj in (data["base"], data["split"], data["alternative"], *data["exits"].values()):
            self.assertNotIn("rebound", obj)
        exact = calculate_brief(dict(DEMO, exit="50.40"))["rebound"]
        self.assertEqual((exact["state"], exact["at_price"], exact["prior_net"]), ("covered", 0, None))

    def test_zero_and_unconfirmed_inputs_never_yield_a_percentage(self):
        for case in (dict(exit=0), dict(move_pct=-100), dict(exit=0, move_pct=5)):
            data = request(dict(DEMO, **case))
            self.assertEqual(data["rebound"], dict(state="zero", from_price=0, to_price=None, rise_eur=None,
                                                    rise_pct=None, at_price=None, prior_net=None))
            self.assertIn("depuis zéro est indéfini", answer(data, "fr"))
            self.assertIn("from zero is undefined", answer(data, "en"))
        for change in (dict(quantity=None), dict(account="USD"), dict(tariff="FAKE-PRIVATE"),
                       dict(tariff="BOLERO-BRU", quantity=1, unit_price=249361), dict(exit="1.001")):
            data = request({**DEMO, "exit": 40, **change})
            self.assertEqual(data["state"], "INCOMPLETE")
            self.assertNotIn("rebound", data)
            self.assertNotIn("FAKE-PRIVATE", json.dumps(data))

    def test_rebound_after_a_losing_fee_jump_and_at_micro_euro_precision(self):
        step = calculate_brief(EXERCISES["step"])
        self.assertEqual(step["base"]["break_even_price"], 1000)
        self.assertEqual(step["rebound"], dict(state="below", from_price=1000.01, to_price=1010,
                                               rise_eur=9.99, rise_pct=999 / 1000.01, at_price=0, prior_net=-.01))
        small = calculate_brief(dict(DEMO, quantity=1, unit_price="2496.01", exit="2500.01"))["rebound"]
        self.assertEqual((small["prior_net"], small["at_price"], small["rise_eur"]), (-.000008, .009984, .01))
        large = calculate_brief(dict(DEMO, tariff="SAXO-BE-VIE-SILVER", quantity=1,
                                     unit_price="611479087.57", exit="612458237.42"))
        self.assertEqual(large["rebound"]["rise_eur"], .01)
        self.assertIn("+0.000000001633%", answer(large, "en"))

    def test_explicit_resales_have_a_position_cap_even_when_theoretical_threshold_is_higher(self):
        data = calculate_brief(dict(DEMO, quantity=10, unit_price=100000000, exit=100000000))
        self.assertGreater(data["base"]["break_even_value"], 1000000000)
        self.assertEqual(data["rebound"], dict(state="unavailable", from_price=100000000, to_price=None,
                                               rise_eur=None, rise_pct=None, at_price=None, prior_net=None))
        self.assertIn("1 milliard", answer(data, "fr"))
        self.assertIn("€1 billion", answer(data, "en"))
        edge = calculate_brief(dict(DEMO, quantity=1, unit_price=249360, tariff="BOLERO-BRU", exit="249999.99"))
        self.assertEqual((edge["rebound"]["to_price"], edge["rebound"]["prior_net"]), (250000, -.01))

    def test_percentage_does_not_imply_a_profit_and_price_is_on_the_grid(self):
        d = calculate_brief(EXERCISES["challenge"])
        row = d["exits"]["move"]
        self.assertEqual((row["gross"], row["costs"], row["net"]), (1, 4, -3))
        self.assertEqual(d["base"]["rise_pct"], 4)
        rounded = calculate_brief({**DEMO, "unit_price": "50.45", "move_pct": "1,5"})
        self.assertEqual(rounded["exits"]["move"]["unit_price"], 51.20)
        self.assertTrue(rounded["assumptions"]["move"]["rounded_down"])
        self.assertAlmostEqual(rounded["assumptions"]["move"]["effective_pct"], .75 / 50.45 * 100)
        self.assertIn("51,20", answer(rounded, "fr"))
        self.assertIn("Rounded down", answer(rounded, "en"))
        zero = calculate_brief({**DEMO, "move_pct": -100})
        self.assertEqual(zero["exits"]["move"]["net"], zero["base"]["zero_value_net"])
        self.assertEqual(zero["exits"]["move"]["exit_commission"], 0)

    def test_two_outcomes_never_turn_into_a_forecast_or_an_order(self):
        d = calculate_brief(EXERCISES["risk"])
        self.assertEqual({k: r["net"] for k, r in d["exits"].items()},
                         dict(flat=-4, target=6, stop=-14, gap=-34))
        self.assertEqual(d["two_outcomes"]["rate"], .7)
        self.assertEqual(d["two_outcomes"]["assumes_only"], ["target", "stop"])
        self.assertEqual(d["limits"]["cash"]["entry_shortfall"], 1)
        self.assertEqual(d["limits"]["loss"]["exceeded_by"], {"gap": 14})
        self.assertFalse(d["assumptions"]["gap"]["assumed"])
        self.assertNotIn("decision", d)
        for goal, status in (("50.40", "flat_target"), ("50.39", "impossible")):
            d = calculate_brief({**DEMO, "target": goal, "stop": "49.01"})
            self.assertEqual(d["two_outcomes"]["status"], status)
            self.assertIsNone(d["two_outcomes"]["rate"])
            self.assertTrue(d["assumptions"]["gap"]["assumed"])
            self.assertEqual(d["exits"]["gap"]["unit_price"], 46.55)
        self.assertIsNone(calculate_brief(dict(DEMO, target=51))["two_outcomes"])

    def test_no_fictitious_sell_at_zero_if_assumed_gap_is_below_first_tick(self):
        d = calculate_brief(dict(DEMO, quantity=1, unit_price="0.02",
                                 stop="0.01", budget="2.02", loss_limit=4))
        self.assertEqual(d["assumptions"]["gap"]["unavailable"], "below_tick")
        self.assertNotIn("gap", d["exits"])
        self.assertEqual(d["limits"]["cash"]["entry_shortfall"], 0)
        self.assertEqual(d["limits"]["cash"]["shortfall"], 1.99)
        self.assertEqual(d["limits"]["loss"]["exceeded_by"], {"stop": .01})
        self.assertIn("Gap non chiffrable", answer(d, "fr"))

    def test_compare_identical_exposure_with_per_case_cash_and_no_ranking(self):
        data = calculate_brief(dict(EXERCISES["compare"], budget=503, loss_limit=8))
        split, other = data["split"], data["alternative"]
        self.assertEqual((split["debit"], split["unchanged_net"], split["break_even_price"]), (520, -22, 52.20))
        self.assertEqual(split["extra_entry_cost"], 18)
        self.assertEqual(split["exits"]["move"]["net"], -17)
        self.assertEqual(split["limits"]["cash"]["shortfall"], 17)
        self.assertEqual((other["debit"], other["unchanged_net"], other["break_even_price"]), (505, -10, 51))
        self.assertEqual(other["exits"]["move"]["net"], -5)
        self.assertEqual(other["limits"]["cash"]["shortfall"], 2)
        self.assertEqual(other["flat_net_difference"], -6)
        self.assertEqual(other["limits"]["loss"]["exceeded_by"], {"flat": 2})
        self.assertNotIn("winner", data)
        self.assertNotIn("recommendation", data)
        self.assertEqual(data["base"]["tariff"]["market"], other["tariff"]["market"])

    def test_upper_fee_step_recalculates_both_sides_and_loss_before_rounding(self):
        d = calculate_brief(EXERCISES["step"])
        self.assertEqual(d["base"]["break_even_price"], 1000)
        self.assertEqual(d["base"]["at_break_even"]["net"], 0)
        self.assertEqual(d["exits"]["exit"], d["base"]["later_loss"])
        self.assertEqual(d["exits"]["exit"]["net"], -9.99)
        self.assertEqual((d["base"]["recovery"]["unit_price"], d["base"]["recovery"]["net"]), (1010, 0))
        self.assertNotIn("recovery", d)
        self.assertNotIn("recovery", d["exits"]["exit"])
        self.assertIn("1010,00 € → 20,00 € − 20,00 € = 0,00 €", answer(d, "fr"))
        d = calculate_brief(dict(DEMO, quantity=1, unit_price="2496.01", exit="2500.01", loss_limit=0))
        self.assertEqual(d["limits"]["loss"]["exceeded_by"]["exit"], .000008)
        self.assertIn("−0,000008 €", answer(d, "fr"))

    def test_split_and_alternative_use_their_own_recovery_and_leave_exits_unchanged(self):
        split = calculate_brief(dict(DEMO, tariff="BOLERO-DE", quantity=2, unit_price="492.50", parts=2))
        self.assertEqual(split["base"]["recovery"]["unit_price"], 502.50)
        self.assertEqual(split["split"]["recovery"]["unit_price"], 505)
        self.assertIn("Frais de nouveau couverts à 505,00 €", answer(split, "fr"))
        alternative = calculate_brief(dict(DEMO, quantity=2, unit_price=495, compare_tariff="BOLERO-BRU"))
        self.assertIsNone(alternative["base"]["recovery"])
        self.assertEqual(alternative["alternative"]["recovery"]["unit_price"], 501.25)
        self.assertIn("Costs covered again at €501.25", answer(alternative, "en"))
        self.assertEqual(set(alternative["alternative"]["exits"]), {"flat"})

    def test_notional_only_remains_a_total_never_one_share(self):
        d = dict(gross_entry="500.00", quote="EUR", account="EUR", tariff=DEMO["tariff"], move_pct=1)
        data = calculate_brief(d)
        self.assertIsNone(data["base"]["quantity"])
        self.assertIsNone(data["base"]["break_even_price"])
        self.assertIsNone(data["exits"]["move"]["unit_price"])
        self.assertEqual(data["exits"]["move"]["net"], 1)
        for key in ("parts", "exit", "target", "stop", "gap", "quantity", "unit_price"):
            with self.subTest(key=key), self.assertRaises(QuestionError):
                calculate_brief({**d, key: 5})

    def test_savings_recomputed_on_each_debit_and_not_assumed_without_dates(self):
        # Fictional numbers and reserved example domain only. No country or product is implied.
        rate = dict(annual_pct="3.65", currency="EUR", source="https://example.org/hypothesis",
                    published="2026-12-01", valid_from="2026-12-01", valid_until="2027-01-31",
                    value_from="2026-12-23", value_until="2027-01-02", tax_pct=20, fees_eur="0.10")
        data = dict(EXERCISES["compare"], start="2026-12-22", end="2027-01-02", savings=rate)
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError):
            b = request(data)
        for obj, capital in ((b, 502), (b["split"], 520), (b["alternative"], 505)):
            ref = obj["passive"]
            self.assertEqual(ref["capital"], capital)
            self.assertEqual(ref["days"], 11)
            self.assertEqual(ref["savings"]["days"], 10)
            self.assertEqual(ref["savings"]["net"], float(f"{capital * .0008 - .1:.5f}"))
            self.assertAlmostEqual(ref["exit_minus_savings"]["move"],
                                   obj["exits"]["move"]["net"] - ref["savings"]["net"])
        self.assertIn(rate["source"], answer(b, "fr"))
        for bad in (None, {}, dict(rate, published="2027-01-01"), dict(rate, currency="USD"),
                    dict(rate, source="https://example.org/private?SECRET"), dict(rate, tax_pct=None)):
            result = request(dict(data, savings=bad))
            self.assertEqual(result["state"], "ESTIMATE")
            self.assertEqual(result["passive"]["cash_net"], 0)
            self.assertIsNone(result["passive"]["savings"])
            self.assertIsNotNone(result["passive"]["unavailable"])
            self.assertNotIn("SECRET", json.dumps(result))
        self.assertEqual(calculate_brief(DEMO)["passive"]["unavailable"], "missing_horizon")

    def test_ambiguous_or_dangerous_input_has_no_numbers_no_echo_and_no_fallback(self):
        invalid = [
            dict(quote="USD"), dict(account="CHF"), dict(quantity=True), dict(unit_price=False),
            dict(unit_price=None), dict(unit_price="1.000"), dict(quantity=0), dict(unit_price=-3),
            dict(target=50), dict(stop=50), dict(gap=40), dict(stop=49, gap=49), dict(stop=49, gap=0), dict(target=49),
            dict(parts=1), dict(parts=3), dict(parts=1000000), dict(parts=None), dict(exit=-1),
            dict(budget=-1), dict(move_pct=-101), dict(move_pct="5e2"), dict(loss_limit="NaN"),
            dict(compare_tariff=DEMO["tariff"]), dict(compare_tariff="BOLERO-PAR"),
            dict(compare_tariff="UNKNOWN-X"), dict(tariff="IBKR-BE-EUR"), dict(tariff="FAKE-PERSONAL"),
            dict(journal="FAKE-PERSONAL"), dict(download=True), dict(execute_order=True), dict(leverage=2),
            dict(savings={}), dict(start="2026-12-21", end="2026-12-21"),
            dict(start="2026-12-21", end="2029-01-01"), dict(start="2025-01-01"),
        ]
        for change in invalid:
            with self.subTest(change=change):
                result = request({**DEMO, **change})
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertTrue(result["paper_only"])
                self.assertNotIn("base", result)
                self.assertNotIn("FAKE-PERSONAL", json.dumps(result))
        for missing in DEMO:
            self.assertEqual(request({k: v for k, v in DEMO.items() if k != missing})["state"], "INCOMPLETE")
        self.assertFalse(list(self.d.iterdir()))

    def test_retry_explains_euro_units_across_all_three_input_modes(self):
        for command, data in (("brief", dict(DEMO, move_pct="1%")),
                              ("series", dict(tariff=DEMO["tariff"], quote="EUR", account="EUR",
                                              trades=[dict(quantity=10, unit_price=-50, exit=51)])),
                              ("tickets", dict(tariff=DEMO["tariff"], quote="EUR", account="EUR",
                                               buys=[dict(quantity=10, unit_price=-50)],
                                               sales=[dict(quantity=10, unit_price=51)]))):
            with self.subTest(command=command):
                result = request(data, command)
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertNotIn("in cents", result["message"])
                self.assertIn("50.00 for €50", result["message"])
                self.assertNotIn("net", result)

    def test_malformed_stream_and_out_of_range_are_distinct(self):
        good = json.dumps(DEMO).encode()
        for bad in (b"", b"\xff", b"[]", b"true", good[:-1] + b',"quantity": 100}',
                    good[:-1] + b',"exit": 1e2}', good[:-1] + b',"exit": NaN}',
                    b" " * MAX_BYTES + good, good + good, b"[" * 1500 + b"]" * 1500):
            self.assertEqual(request(bad, "brief")["state"], "INCOMPLETE")
        for change in (dict(quantity=1, unit_price=249361), dict(exit="25000.01")):
            data = request({**DEMO, "tariff": "BOLERO-BRU", **change})
            self.assertEqual(data["reason"], "range")
            self.assertNotIn("base", data)

    def test_neither_parse_errors_nor_conflicting_modes_echo_user_text(self):
        for args in (("--demo", "FAKE-PERSONAL"), ("--demo", "risk", "--demo", "challenge"),
                     ("--demo", "risk", "--stdin"), ("--stdin", "--cookie", "FAKE-PERSONAL")):
            p = subprocess.run([sys.executable, "-B", str(SKILL/"scripts/run.py"), "brief", *args],
                               input=b"", capture_output=True, timeout=20, cwd=self.d)
            self.assertEqual(p.returncode, 2)
            self.assertNotIn(b"FAKE-PERSONAL", p.stderr + p.stdout)
            self.assertNotIn(b"Traceback", p.stderr)
