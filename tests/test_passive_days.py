"""Fictional rates, value dates and fees. Never resolve a source or use a live rate."""

import json
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction
from unittest.mock import patch

import base  # noqa: F401 - add the standalone skill to the test import path
from common import Problem
from passive_days import compare


START, END = "2024-02-28", "2024-03-03"
RATE = {
    "currency": "EUR", "source": "https://example.org/fictional/savings.pdf",
    "published": "2024-02-27", "valid_from": START, "valid_until": "2024-03-02",
    "value_from": "2024-02-29", "value_until": "2024-03-02",
    "annual_pct": "3.65", "tax_pct": "25", "fees_eur": "0.01",
}


class PassiveDays(unittest.TestCase):
    def test_same_entry_debit_delayed_value_dates_and_one_fixed_fee(self):
        rate = RATE.copy()
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("socket.socket.connect", side_effect=AssertionError):
            result = compare(Decimal("502.00"), START, END, rate)
        self.assertEqual(rate, RATE)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertIsNone(result["unavailable"])
        self.assertEqual((result["capital"], result["currency"], result["cash_net"]), (502, "EUR", 0))
        self.assertEqual((result["start"], result["end"], result["days"]), (START, END, 4))
        savings = result["savings"]
        for field in ("currency", "source", "published", "valid_from", "valid_until", "value_from", "value_until"):
            self.assertEqual(savings[field], RATE[field])
        self.assertEqual((savings["days"], savings["convention"]), (2, "ACT/365 simple"))
        self.assertEqual((savings["annual_pct"], savings["tax_pct"], savings["fees_eur"]), (3.65, 25, .01))
        # 502 × 3.65% × 2/365 = 0.1004. The tax applies to gross interest, prior to the fee.
        self.assertEqual((savings["interest"], savings["tax_eur"], savings["net"]), (.1004, .0251, .0653))

    def test_end_excluded_and_inclusive_validity_cover_all_366_days_without_compounding(self):
        rate = dict(RATE, published="2024-01-01", valid_from="2024-01-01", valid_until="2024-12-31",
                    value_from="2024-01-01", value_until="2025-01-01", annual_pct=100, tax_pct=0, fees_eur=0)
        result = compare(365, "2024-01-01", "2025-01-01", rate)
        self.assertEqual(result["days"], 366)
        self.assertEqual(result["savings"]["days"], 366)
        self.assertEqual(result["savings"]["net"], 366)

    def test_no_rounding_before_deductions_even_under_a_low_precision_callers_context(self):
        rate = dict(RATE, annual_pct=Decimal("2.37"), tax_pct=12.5, fees_eur="0.058")
        gross = Fraction(50203, 100) * Fraction(237, 10000) * Fraction(2, 365)
        net = gross * Fraction(7, 8) - Fraction(58, 1000)
        with localcontext() as context:
            context.prec = 3
            result = compare(502.03, START, END, rate)["savings"]
        self.assertEqual((result["interest"], result["tax_eur"]), (float(gross), float(gross / 8)))
        self.assertEqual(result["net"], float(net))
        self.assertTrue(-.01 < result["net"] < 0)

    def test_zero_rate_or_no_interest_days_never_cancels_the_fixed_fee(self):
        for changes in (dict(annual_pct=0), dict(value_from=END, value_until=END)):
            savings = compare(100, START, END, dict(RATE, **changes))["savings"]
            self.assertEqual((savings["interest"], savings["tax_eur"], savings["net"]), (0, 0, -.01))
        full_tax = compare(100, START, END, dict(RATE, tax_pct=100, fees_eur=0))["savings"]
        self.assertEqual(full_tax["net"], 0)

    def test_exact_tie_even_when_gross_interest_repeats_in_decimal(self):
        # EUR 2,250 × 1% × 2/365 × (1 − 27%) = EUR 0.09 before the fixed fee.
        rate = dict(RATE, annual_pct=1, tax_pct=27, fees_eur="0.09")
        self.assertEqual(compare(2250, START, END, rate)["savings"]["net"], 0)

    def check_unavailable(self, rate, reason):
        result = compare(502, START, END, rate)
        self.assertEqual(result, dict(capital=502, currency="EUR", start=START, end=END, days=4,
                                      cash_net=0, savings=None, unavailable=reason))
        json.dumps(result, allow_nan=False)

    def test_absence_partial_rate_and_undisclosed_costs_are_never_zero(self):
        self.check_unavailable(None, "missing_rate")
        self.check_unavailable({}, "incomplete_rate")
        for key in RATE:
            incomplete = RATE.copy()
            del incomplete[key]
            self.check_unavailable(incomplete, "incomplete_rate")
            for value in (None, ""):
                self.check_unavailable(dict(RATE, **{key: value}), "incomplete_rate")

    def test_rate_must_be_known_at_start_and_cover_the_whole_horizon(self):
        for changes in (dict(published="2024-02-29"), dict(valid_from="2024-02-29"),
                        dict(valid_until="2024-03-01"), dict(value_from="2024-02-27"),
                        dict(value_until="2024-03-04")):
            self.check_unavailable(dict(RATE, **changes), "out_of_date")
        for changes in (dict(valid_until="2024-02-27"), dict(value_until=START), dict(published="2024-02-30"),
                        dict(currency="USD"), dict(extra="PRIVATE"), dict(value_from=True)):
            self.check_unavailable(dict(RATE, **changes), "invalid_rate")

    def test_strict_rate_numbers_and_finite_json(self):
        for rate in (True, False, [], "2.0", 0, {1: "PRIVATE"}):
            self.check_unavailable(rate, "invalid_rate")
        for key in ("annual_pct", "tax_pct", "fees_eur"):
            for value in (True, False, -1, " 3", "+2", "3%", "2,00", "1_000", "1e2", ".2", "1.",
                          Decimal("sNaN"), Decimal("1e500"), Decimal("1e-500"), float("nan"), float("inf"), []):
                with self.subTest(field=key, bad=repr(value)):
                    self.check_unavailable(dict(RATE, **{key: value}), "invalid_rate")
        for key in ("annual_pct", "tax_pct"):
            self.check_unavailable(dict(RATE, **{key: "100.00000000001"}), "invalid_rate")

    def test_nonpublic_or_ambiguous_source_is_omitted_entirely(self):
        for source in ("SYNTHETIC", "http://example.org/x", "https://PRIVATE@example.org/",
                       "https://example.org/?PRIVATE", "https://example.org/#PRIVATE", "https://example.org/?",
                       "https://example.org/#", "https://localhost/", "https://my.local/", "https://a.internal/",
                       "https://10.0.0.1/", "https://127.0.0.1/", "https://[::1]/", "https://[::1",
                       "https://bad..org/", "https://-bad.org/", "https://example.org/\\PRIVATE",
                       "https://example.org/a b", "https://example.org/<PRIVATE>", "https://example.invalid/x"):
            with self.subTest(source=source):
                self.check_unavailable(dict(RATE, source=source), "invalid_rate")

    def test_bad_capital_or_horizon_raises_only_a_generic_problem(self):
        for capital in (0, -1, False, True, None, "502", "PRIVATE", {}, [], float("nan"), float("-inf"),
                        Decimal("sNaN"), Decimal("1e500"), Decimal("1e-500")):
            with self.assertRaises(Problem) as exc:
                compare(capital, START, END)
            self.assertNotIn("PRIVATE", str(exc.exception))
        for start, end in ((END, END), (END, START), ("2024-01-01", "2025-01-02"), ("2023-02-29", END),
                           ("20240228", END), (START, "2024-3-3"), (True, END), (START, "PRIVATE")):
            with self.assertRaises(Problem) as exc:
                compare(100, start, end)
            self.assertNotIn("PRIVATE", str(exc.exception))
