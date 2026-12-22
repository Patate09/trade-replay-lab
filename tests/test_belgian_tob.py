"""Opt-in Belgian tax examples, checked against an independent cent-by-cent search."""
import argparse
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from base import SKILL
from belgian_tob import DEMO, SCOPE, answer, calculate_tob, command, register
from trade_brief import MAX_BYTES, calculate_brief


PURCHASE = {k: v for k, v in DEMO.items() if k not in ("target", "stop", "gap")}


def request(data, name="tob"):
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd"))
    args = parser.parse_args([name, "--stdin", "--json"])
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(raw))):
        return command(args)


def brute_force(fee, quantity, cents):
    """Whole cents of consideration and millionths of a euro for fees. No production pricer."""
    bands = [(upper * 100, int(floor * 1_000_000), bps) for upper, floor, bps in fee.get("brackets", [])]
    if not bands:
        bands = [(10**12, fee["minimum_quote"] * 1_000_000, fee["commission_bps"])]

    def charges(amount):
        tax = min(160000, (amount * 35 + 5000) // 10000) * 10000
        for upper, floor, rate in bands:
            if amount <= upper:
                return tax + max(floor, amount * rate)
        raise AssertionError("Outside documented bands")

    paid = quantity * cents * 10000 + charges(quantity * cents)
    for candidate in range(cents, bands[-1][0] // quantity + 1):
        value = quantity * candidate
        net = value * 10000 - charges(value) - paid
        if net >= 0:
            return candidate / 100, net / 1_000_000, previous / 1_000_000
        previous = net
    raise AssertionError("No crossing")


class BelgianTOB(unittest.TestCase):
    def test_documented_example_requires_the_same_scope_and_matches_demo(self):
        guide = (SKILL / "references/TOB.md").read_text(encoding="utf-8")
        example = json.loads(guide.split("```json\n", 1)[1].split("\n```", 1)[0])
        self.assertEqual(example, DEMO)
        expected = calculate_tob(DEMO)
        self.assertEqual(request(example), expected)
        for field in ("source", "rate_from", "cap_from", "consulted_on"):
            self.assertIn(expected["tax"][field], guide)

    def test_demo_has_two_separate_assessments_and_does_not_change_brief(self):
        result = calculate_tob(DEMO)
        base = result["base"]
        self.assertEqual((base["gross_entry"], base["entry_commission"], base["entry_tob"], base["debit"]),
                         (500, 2, 1.75, 503.75))
        self.assertEqual((base["unchanged_net"], base["unchanged_credit"], base["zero_value_net"]),
                         (-7.50, 496.25, -503.75))
        self.assertEqual((base["break_even_price"], base["rise_eur"], base["rise_pct"]), (50.76, 7.60, 1.52))
        self.assertEqual((base["previous_tick"]["net"], base["at_break_even"]["net"]), (-.03, .07))
        self.assertIsNone(base["recovery"])
        self.assertNotIn("recovery", result)
        for key, gross, tax, charges, net in (("flat", 0, 1.75, 7.5, -7.5), ("target", 10, 1.79, 7.54, 2.46),
                                              ("stop", -20, 1.68, 7.43, -27.43), ("gap", -50, 1.58, 7.33, -57.33)):
            row = result["exits"][key]
            self.assertEqual((row["gross"], row["exit_tob"], row["costs"], row["net"]), (gross, tax, charges, net))
            self.assertEqual(row["commissions"], 4)
        self.assertAlmostEqual(result["two_outcomes"]["rate"], 27.43 / (2.46 + 27.43))
        self.assertEqual(result["two_outcomes"]["assumes_only"], ["target", "stop"])
        self.assertEqual(result["passive"]["unavailable"], "missing_horizon")
        untaxed = calculate_brief({k: v for k, v in DEMO.items() if k != "scope"})
        self.assertEqual(untaxed["base"]["debit"], 502)
        self.assertEqual(untaxed["exits"]["target"]["net"], 6)

    def test_rounded_tax_and_brokerage_jumps_can_each_reintroduce_a_loss(self):
        for tariff, entry, first, target, net, again, recovered in (
                ("SAXO-BE-BRU-BRONZE", "3018.22", 3044.28, "3044.29", -.000008, "3044.30", .009984),
                ("SAXO-BE-BRU-GOLD", "20970.01", 21129.99, "21130", -.000003, "21130.01", .009994),
                ("BOLERO-BRU", "243.27", 249.99, "250.01", -2.49, "252.50", 0)):
            with self.subTest(tariff=tariff):
                result = calculate_tob(dict(PURCHASE, tariff=tariff, quantity=1, unit_price=entry,
                                            target=target, stop="100", gap="90", exit=again))
                self.assertEqual(result["base"]["break_even_price"], first)
                self.assertEqual(result["base"]["later_loss"], result["exits"]["target"])
                self.assertEqual(result["exits"]["target"]["net"], net)
                self.assertEqual(result["base"]["recovery"], result["exits"]["exit"])
                self.assertEqual(result["base"]["recovery"]["net"], recovered)
                self.assertEqual(result["two_outcomes"]["status"], "impossible")
                self.assertIsNone(result["two_outcomes"]["rate"])
                self.assertIn("Retour en perte", answer(result, "fr"))
                self.assertIn("Later loss", answer(result, "en"))
                self.assertIn("Frais de nouveau couverts", answer(result, "fr"))
                self.assertIn("Costs covered again", answer(result, "en"))
        flat = calculate_tob(dict(PURCHASE, quantity=1, unit_price="243.27", tariff="BOLERO-BRU",
                                  target="249.99", stop=230))
        self.assertEqual(flat["two_outcomes"]["status"], "flat_target")
        self.assertTrue(flat["assumptions"]["gap"]["assumed"])
        self.assertEqual(flat["exits"]["gap"]["unit_price"], 218.50)

    def test_brute_force_each_brussels_schedule_near_all_fee_boundaries(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        selected = [r for r in book["equity"] if r["market"] == "Brussels"]
        self.assertEqual(len(selected), 4)
        for row in selected:
            fee = row["fee"]
            points = [(1, 1), (10, 5000), (1, 24327), (7, 3571), (1, 301822), (1, 2097001)]
            if fee.get("brackets"):
                for upper, _, _ in fee["brackets"][:-1]:
                    edge = upper * 100 // 37
                    points.extend((37, edge + n) for n in (-1, 0, 1))
            else:
                switch = fee["minimum_quote"] * 1_000_000 // fee["commission_bps"]
                points.extend((1, switch + n) for n in (-1, 0, 1))
                points.extend([(100, 457142), (100, 457143), (1000, 50000)])
            for q, cents in points:
                with self.subTest(tariff=row["id"], q=q, cents=cents):
                    base = calculate_tob(dict(PURCHASE, tariff=row["id"], quantity=q, unit_price=cents / 100))["base"]
                    self.assertEqual((base["break_even_price"], base["at_break_even"]["net"],
                                      base["previous_tick"]["net"]), brute_force(fee, q, cents))

    def test_half_cent_and_per_leg_cap_never_include_brokerage_in_tax_base(self):
        result = calculate_tob(dict(PURCHASE, quantity=1, unit_price="29.99", exit="30"))
        self.assertEqual(result["base"]["entry_tob"], .10)
        self.assertEqual(result["exits"]["exit"]["exit_tob"], .11)
        cap = calculate_tob(dict(PURCHASE, quantity=1, unit_price=500000, exit=450000, target=700000))
        self.assertEqual(cap["base"]["entry_tob"], 1600)
        self.assertEqual(cap["exits"]["exit"]["exit_tob"], 1575)
        self.assertEqual(cap["exits"]["target"]["tob"], 3200)
        self.assertEqual(cap["exits"]["target"]["commissions"], 960)
        self.assertEqual(cap["exits"]["target"]["net"], 195840)

    def test_no_resale_at_zero_and_cash_needed_when_exit_credit_is_negative(self):
        result = calculate_tob(dict(PURCHASE, quantity=1, unit_price="2.00", exit=0, move_pct=-100,
                                    stop="1.50", gap="1.45", budget="4.01", loss_limit="4.00"))
        for key in ("exit", "move"):
            row = result["exits"][key]
            self.assertEqual((row["exit_commission"], row["exit_tob"], row["credit"], row["net"]), (0, 0, 0, -4.01))
        self.assertEqual(result["limits"]["cash"]["entry_shortfall"], 0)
        self.assertEqual(result["limits"]["cash"]["shortfall"], .56)
        self.assertEqual(result["limits"]["loss"]["exceeded_by"]["gap"], .57)
        tiny = calculate_tob(dict(PURCHASE, quantity=1, unit_price="0.02", stop="0.01"))
        self.assertEqual(tiny["assumptions"]["gap"]["unavailable"], "below_tick")
        self.assertNotIn("gap", tiny["exits"])

    def test_same_capital_and_dated_savings_with_no_live_call(self):
        rate = dict(currency="EUR", source="https://example.org/hypothesis", published="2026-12-01",
                    annual_pct="3.65", valid_from="2026-12-01", valid_until="2027-01-31",
                    value_from="2026-12-23", value_until="2027-01-02", fees_eur="0.10", tax_pct=20)
        data = dict(DEMO, start="2026-12-22", end="2027-01-02", savings=rate)
        with patch("socket.socket.connect", side_effect=AssertionError):
            result = request(data)
        passive = result["passive"]
        self.assertEqual((passive["capital"], passive["days"], passive["savings"]["days"]), (503.75, 11, 10))
        self.assertEqual(passive["savings"]["net"], .303)
        self.assertEqual(passive["exit_minus_savings"]["target"], 2.157)
        self.assertIn(rate["source"], answer(result, "en"))
        invalid = request(dict(data, savings=dict(data["savings"], source="https://example.org/?SECRET")))
        self.assertIsNone(invalid["passive"]["savings"])
        self.assertNotIn("SECRET", json.dumps(invalid))
        due = request(dict(DEMO, start="2026-12-22", end="2027-06-01"))
        self.assertIn("review_due", due["base"]["tariff"]["issues"])
        self.assertIn("Révision", answer(due, "fr"))

    def test_scope_is_never_assumed_or_extended(self):
        changes = dict(resident="FR_private_individual", instrument="ETF", market="Brussels_primary",
                       intermediary="foreign", execution="multiple_fills", tob="exempt")
        for key in SCOPE:
            missing = {k: v for k, v in SCOPE.items() if k != key}
            for scope in (missing, dict(SCOPE, **{key: changes[key]})):
                self.assertEqual(request(dict(DEMO, scope=scope))["reason"], "tob_scope")
        for scope in (None, True, [], "BE", dict(SCOPE, country="BE"), dict(SCOPE, instrument="SIR")):
            self.assertEqual(request(dict(DEMO, scope=scope))["reason"], "tob_scope")
        for key in PURCHASE:
            self.assertEqual(request({k: v for k, v in DEMO.items() if k != key})["state"], "INCOMPLETE")
        for tariff in ("BOLERO-DE", "SAXO-BE-PAR-BRONZE", "SAXO-BE-NASDAQ-BRONZE", "CUSTOM-1"):
            self.assertEqual(request(dict(DEMO, tariff=tariff))["reason"], "tob_tariff")

    def test_invalid_input_never_returns_a_partial_estimate_or_echoes_private_data(self):
        for change in (dict(account="USD"), dict(quote="CHF"), dict(quantity=True), dict(quantity=0),
                       dict(quantity=1.5), dict(unit_price="50.001"), dict(unit_price=False), dict(unit_price="NaN"),
                       dict(unit_price=0), dict(target=50), dict(stop=50), dict(gap=48), dict(gap=0), dict(exit=-1),
                       dict(move_pct=-101), dict(parts=1), dict(gross_entry=500), dict(tax_bps=35),
                       dict(leverage=2), dict(order="SECRET"), dict(iban="SECRET"), dict(tariff="SECRET-123"),
                       dict(start="2025-01-01"), dict(end="2026-12-31"), dict(start="2026-12-22", end="2028-01-01"),
                       dict(tariff="BOLERO-BRU", target=25001), dict(tariff="BOLERO-BRU", quantity=1,
                                                                     unit_price=249000, target=250000)):
            with self.subTest(change=change):
                result = request(dict(DEMO, **change), "belgian-tax")
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertTrue(result["paper_only"])
                self.assertFalse(result["synthetic"])
                self.assertNotIn("base", result)
                self.assertNotIn("SECRET", json.dumps(result))
                self.assertEqual(result["message"], answer(result, "en"))
        raw = json.dumps(DEMO).encode()
        for invalid in (b"", b"\xff", b"[]", b"true", raw + raw, raw[:-1] + b',"scope":{}}',
                        raw[:-1] + b',"exit":1e2}', raw[:-1] + b',"exit":NaN}', b" " * MAX_BYTES + raw,
                        raw.replace(b'"tob": "standard"', b'"tob":"standard","tob":"standard"')):
            self.assertEqual(request(invalid)["state"], "INCOMPLETE")

    def test_commands_in_both_languages_with_json_and_no_private_echo(self):
        program = [sys.executable, "-B", "-S", "-X", "utf8", str(SKILL / "scripts/run.py")]
        expected = calculate_tob(DEMO)
        for name, lang in (("tob", "fr"), ("belgian-tax", "en")):
            p = subprocess.run([*program, name, "--demo", "--json"], capture_output=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            report = json.loads(p.stdout)
            self.assertEqual(report, dict(expected, synthetic=True))
            text = answer(report, lang)
            self.assertIn("Point mort" if lang == "fr" else "Break-even", text)
            self.assertIn(report["base"]["tariff"]["url"], text)
            for field in ("source", "rate_from", "cap_from", "consulted_on"):
                self.assertIn(report["tax"][field], text)
            p = subprocess.run([*program, name, "--stdin"], input=json.dumps(DEMO).encode(),
                               capture_output=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(p.stdout.decode().splitlines(), answer(expected, lang).splitlines())
            for flags in (["--stdin", "--json"], ["--demo", "--stdin", "SECRET"]):
                p = subprocess.run([*program, name, *flags], input=b'{"api":"SECRET"}',
                                   capture_output=True, timeout=20)
                self.assertEqual(p.returncode, 2)
                self.assertNotIn(b"SECRET", p.stderr + p.stdout)
                self.assertNotIn(b"Traceback", p.stderr + p.stdout)
