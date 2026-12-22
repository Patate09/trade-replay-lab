"""Hand-calculated paper scenarios. All inputs are local and fictional."""
from dataclasses import asdict, replace

from base import Local, SKILL
from basket import assess_basket
from common import Problem, strictly_json
from economics import Costs, Limits
from engine import outcome, parse_case
from market import Bar
from pricing import comparison
from report import html_report
from sample import example_window


class Protections(Local):
    def setUp(self):
        super().setUp()
        self.plan = strictly_json(SKILL / "assets/price-check.json")
        self.profile, _, _, _, self.levels = parse_case(self.plan)
        self.c = self.profile.costs
        self.limits = self.profile.limits

    def case(self, q, **changes):
        return replace(self.limits, quantity=q, **changes).check(self.levels, self.c, 0.01)

    def test_quantity_is_constrained_by_gap_even_if_the_stop_fits(self):
        one, two, three = (self.case(q) for q in (1, 2, 3))
        self.assertIn("costs_exceed_target", one["blocks"])
        self.assertIsNone(one["break_even_win_rate"])
        self.assertAlmostEqual(two["break_even_win_rate"], 0.9609706, places=6)
        self.assertIn("gap_budget", two["blocks"])
        self.assertNotIn("daily_gap_budget", two["blocks"])
        self.assertEqual(three["affordable_at_stop"], 3)
        self.assertEqual(three["affordable_with_risk"], 1)
        self.assertAlmostEqual(three["stop_net"], -28.956723, places=6)
        self.assertAlmostEqual(three["gap_5_net"], -76.433406, places=6)
        self.assertAlmostEqual(three["break_even_win_rate"], 0.93235751, places=6)
        self.assertEqual(three["gap_5_tick_price"], 340.40)
        self.assertAlmostEqual(three["gap_5_tick_net"], -76.444006, places=5)
        self.assertAlmostEqual(three["gap_overshoot"], 41.444006, places=5)
        self.assertAlmostEqual(three["daily_gap_overshoot"], 16.444006, places=5)
        self.assertEqual(set(three["base_blocks"]), {"gap_budget", "daily_gap_budget"})
        self.assertIn("stress_budget", three["blocks"])
        self.assertLess(three["gap_10_net"], three["gap_5_net"])
        self.assertLess(three["gap_5_net"], three["gap_1_net"])

    def test_committed_risk_and_known_liquidity(self):
        limited = self.case(3, risk=100, committed_risk=35, max_fill_quantity=2)
        self.assertIn("daily_budget", limited["blocks"])
        self.assertIn("liquidity", limited["blocks"])
        self.assertEqual(limited["affordable_with_risk"], 0)
        self.assertEqual(limited["daily_available"], 25)
        self.assertNotIn("gap_budget", limited["blocks"])

    def test_exchange_rate_changes_gross_but_not_quote_currency_fees(self):
        c = replace(self.c, exit_per_base=1.1253 * 1.0025)
        z = replace(self.limits, quantity=3).check(self.levels, c, .01)
        self.assertAlmostEqual(z["target_net"], -0.34234, places=6)
        self.assertEqual(z["break_even_limit"], 370.17)
        self.assertAlmostEqual(z["target_net"], self.case(3)["target_fx_stress_net"], places=6)
        self.assertAlmostEqual(self.case(3)["target_slip_stress_net"], -0.340974, places=6)
        self.assertAlmostEqual(z["gross_target"], 1110.12 / c.exit_per_base - 1092.54 / 1.1253, places=6)
        self.assertAlmostEqual(z["gross_target"] - sum(z["target_fees"].values()), z["target_net"], places=5)
        self.assertAlmostEqual(z["target_fees"]["commission"], 1 / 1.1253 + 1 / c.exit_per_base, places=6)

    def test_limit_has_no_spread_on_sale(self):
        c = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0, spread_bps=20)
        z = self.limits.check((100, 99, 102), c, .01)
        self.assertEqual(z["target_net"], 1.9)
        self.assertEqual(z["stop_net"], -1.199)
        self.assertEqual(z["target_fees"]["spread"], .1)
        self.assertEqual(z["break_even_limit"], 100.1)
        self.assertEqual(z["break_even_market"], 100.21)
        self.assertIsNone(z["target_fx_stress_net"])

    def test_symbol_and_tariff_are_separate(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=0, synthetic=True)
        page = html_report(doc)
        self.assertIn("<title>FICT ·", page)
        self.assertIn("<h1>FICT ", page)
        self.assertIn("Barème CUSTOM", page)
        self.assertIn("Seuil de réussite", page)
        self.assertIn("Budget", page)
        self.assertIn("Épargne", page)
        self.assertIn("fees_unconfirmed", doc["cautions"])
        z = doc["sizing"]
        self.assertGreater(min(z["target_fx_stress_net"], z["target_slip_stress_net"]), 0)
        self.assertLess(z["target_combined_stress_net"], 0)
        self.assertIn("combined_costs", doc["cautions"])
        self.assertNotIn("confirment pas la moyenne positive", page)

    def paper_line(self, name):
        plan = strictly_json(SKILL / "assets/price-check.json")
        plan.update(symbol=name, synthetic=True, levels={"entry": 100, "stop": 99, "target": 102})
        plan["profile"].update(
            costs=asdict(Costs("USD", "USD", 1, 0, 0, 0, 0, 0, 0)),
            limits=asdict(Limits(210, 20, 120, 6, 12, 1, committed_risk=2, max_fill_quantity=1)),
        )
        return plan

    def test_individually_possible_but_unfunded_together(self):
        a, b = self.paper_line("AAA"), self.paper_line("BBB")
        result = assess_basket([a, b])
        self.assertTrue(all(not row["base_blocks"] for row in result["cases"]))
        self.assertEqual(result["base_blocks"], ["basket_cash", "basket_daily_budget"])
        self.assertEqual(result["blocks"], [*result["base_blocks"], "individual_stress", "basket_stress_budget"])
        self.assertEqual(result["cash_shortfall"], 10)
        self.assertEqual(result["gap_5_loss"], 11.9)
        self.assertEqual(result["daily_overshoot"], 1.9)
        self.assertEqual(result["state"], "BLOCK")
        self.assertEqual(assess_basket([b, a])["guard_loss"], result["guard_loss"])

    def test_no_silent_basket_assumptions(self):
        a, b = self.paper_line("AAA"), self.paper_line("BBB")
        self.assertRaises(Problem, assess_basket, [a])
        self.assertRaises(Problem, assess_basket, [a, a])
        self.assertRaises(Problem, assess_basket, [a, {**b, "at": "10:20"}])
        b["profile"]["limits"]["committed_risk"] = 0
        self.assertRaises(Problem, assess_basket, [a, b])

    def test_savings_same_cash_same_horizon_no_lookahead(self):
        a = self.paper_line("AAA")
        benchmark = dict(annual_pct=2, source="SYNTHETIC", as_of=a["date"], accrual="linear_minutes")
        a["profile"]["savings"] = benchmark

        def result():
            p, _, day, at, levels = parse_case(a)
            return p.assess(levels, day, at)

        plan = result()
        self.assertIn("savings_example", plan["cautions"])
        ref = plan["passive"]
        self.assertEqual((ref["minutes"], ref["capital"], ref["currency"]), (340, 100, "USD"))
        self.assertAlmostEqual(ref["savings"]["interest"], 100 * .02 * 340 / 525600, places=8)
        benchmark["accrual"] = "next_day"
        self.assertEqual(result()["passive"]["savings"]["interest"], 0)
        benchmark["as_of"] = "2026-10-20"
        self.assertIn("savings_future", result()["cautions"])
        self.assertIsNone(result()["passive"]["savings"])
        for invalid in ("http://example.org", "https://name@example.org", "https://example.org/?x=1"):
            benchmark["source"] = invalid
            self.assertRaises(Problem, parse_case, a)

    def test_review_is_for_one_day_and_never_transferred_between_tariffs(self):
        p = self.plan["profile"]
        p["fees_checked_for"] = self.plan["date"]
        profile, _, day, at, levels = parse_case(self.plan)
        self.assertNotIn("fees_unconfirmed", profile.assess(levels, day, at)["cautions"])
        self.assertIn("fees_unconfirmed", profile.assess(levels, "2026-10-20", at)["cautions"])
        p["costs"].update(spread_bps=10, exit_per_base=1.13)
        change = self.d / "new.json"
        record = comparison(self.plan, ["SAXO-BE-NASDAQ-BRONZE"], out=change)["cases"][0]
        self.assertNotIn("fees_checked_for", strictly_json(change)["profile"])
        self.assertIn("fees_unconfirmed", record["cautions"])
        self.assertIn("schedule_date", record["cautions"])
        self.assertTrue(record["schedule"]["source"].startswith("https://"))
        self.assertEqual(record["assumptions"]["spread_bps"], 10)
        self.assertEqual(record["assumptions"]["exit_per_base"], 1.13)

    def test_improved_fx_does_not_free_up_budget(self):
        guard = self.case(3)
        z = replace(self.limits, quantity=3).check(self.levels, replace(self.c, exit_per_base=1), .01)
        self.assertGreater(z["gap_5_net"], 0)
        self.assertEqual(z["guard_loss"], guard["guard_loss"])
        self.assertEqual(z["affordable_with_risk"], 1)
        self.assertIn("gap_budget", z["blocks"])

    def test_zero_gain_and_exact_budget_boundary(self):
        # 100 + 1 in, 102 - 1 out. A break-even target does not permit a positive result.
        c = Costs("USD", "USD", 1, 0, 1, 0, 0, 0, 0)
        lim = Limits(101, 0, 101, 7.95, 7.95, 1)
        z = lim.check((100, 99, 102), c, .01)
        self.assertEqual(z["break_even_win_rate"], 1)
        self.assertEqual(z["base_blocks"], ["costs_exceed_target"])
        self.assertEqual(z["blocks"], ["costs_exceed_target", "stress_budget"])
        self.assertEqual(z["affordable_with_risk"], 1)
        self.assertEqual(z["gap_overshoot"], 0)

    def test_fractional_cash_exactly_funds_three(self):
        c = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
        lim = Limits(.30, 0, .30, 1, 1, 3)
        z = lim.check((.10, .09, .20), c, .01)
        self.assertEqual(z["base_blocks"], [])
        self.assertEqual(z["blocks"], ["stress_budget"])
        self.assertEqual(z["affordable_under_stress"], 2)
        self.assertEqual(z["affordable_at_stop"], 3)
        self.assertEqual(z["affordable_with_risk"], 3)
        self.assertEqual(replace(lim, cash=.299).check((.1, .09, .2), c, .01)["affordable_with_risk"], 2)

    def test_aligned_price_can_be_the_only_budget_failure(self):
        # 340.404 at a 1-cent tick. The continuous stress fits the budget but 340.40 does not.
        z = self.case(3, risk=76.44, daily_remaining=100)
        self.assertGreater(z["gap_5_net"], -76.44)
        self.assertLess(z["gap_5_tick_net"], -76.44)
        self.assertEqual(z["base_blocks"], ["gap_budget"])
        self.assertEqual(z["blocks"], ["gap_budget", "stress_budget"])
        self.assertEqual(z["affordable_with_risk"], 2)

    def test_no_positive_tick_below_stop(self):
        c = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
        z = Limits(1, 0, 1, .015, 1, 1).check((.02, .01, .03), c, .01)
        self.assertEqual(z["gap_5_tick_price"], 0)
        self.assertEqual(z["gap_5_tick_net"], -.02)
        self.assertEqual(z["affordable_with_risk"], 0)
        self.assertIn("gap_budget", z["blocks"])

    def test_malformed_assumptions_are_rejected(self):
        for key, bad in [("spread_bps", -1), ("spread_bps", True), ("exit_per_base", 0),
                         ("exit_per_base", float("inf")), ("exit_per_base", 1.03)]:
            p = self.paper_line("AAA")
            p["profile"]["costs"][key] = bad
            self.assertRaises(Problem, parse_case, p)
        for key, bad in [("committed_risk", -1), ("max_fill_quantity", False), ("max_fill_quantity", .5)]:
            p = self.paper_line("AAA")
            p["profile"]["limits"][key] = bad
            self.assertRaises(Problem, parse_case, p)

    def test_limit_touch_followed_by_adverse_gap_without_fill(self):
        w, p = example_window()
        p = replace(p, costs=Costs("USD", "USD", 1, 0, 0, 0, 0, 0, 0))
        p = replace(p, limits=Limits(200, 0, 200, 4, 6, 1))
        k = len(w.current) - 1
        for _, bars in w.prior:
            bars[k] = Bar(101.5, 101.5, 101.5, 101.5)
            bars[k + 1] = Bar(101.5, 103, 101.5, 102)
            bars[k + 2] = Bar(99, 99.5, 98, 99)
        doc = outcome(w, p, (101.5, 100, 103), paths=100, validation=0)
        self.assertEqual(doc["intact"]["mean_net"], 1.5)
        self.assertEqual(doc["intact_no_fill"]["mean_net"], -2.5)
        self.assertEqual(doc["intact_no_fill"]["gaps"], len(w.prior))
        self.assertIn("no_fill_fragile", doc["cautions"])
        self.assertIn("gap_budget", doc["blocks"])
        self.assertEqual(doc["state"], "BLOCK")

    def test_independent_holdout_net(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=100)
        hist = doc["history"]
        check = hist["validation"]
        scored = {row["date"]: row["observed_net"] for row in check["observations"]}
        expected = [t["net"] for t in hist["trades"] if t["date"] in scored]
        self.assertEqual(len(expected), check["n"])
        self.assertAlmostEqual(check["mean_net"], sum(expected) / len(expected), places=5)
        self.assertEqual("holdout_negative" in doc["cautions"], check["mean_net"] <= 0)
