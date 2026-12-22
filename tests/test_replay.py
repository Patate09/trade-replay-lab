import json
import math
from dataclasses import replace

from base import Local
from common import Problem
from economics import Costs, Limits
from engine import Profile, outcome, parse_case, verify_report
from market import Market, Bar, prepare, bar, yahoo_window
from sample import sample_plan, example_window, sample_bars
from simulation import resolve, simulate, make_blocks, summarize, opening_signal, orb_levels, wilson


class CostsAndRisk(Local):
    def setUp(self):
        super().setUp()
        self.f = Costs("EUR", "USD", 1.1253, 8, 1, 35, 1600, 25, 0)
        self.l = Limits(1000, 0, 500, 35, 60, 1)
        self.prices = (364.18, 358.32, 370.04)

    def test_limit_target_costs_more_than_gross_gain(self):
        a = self.l.check(self.prices, self.f, 0.01)
        self.assertAlmostEqual(a["target_net"], -0.4846, 5)
        self.assertAlmostEqual(a["entry_cost"], 326.459682, 5)
        self.assertAlmostEqual(a["stop_net"], -10.83711, 5)
        self.assertIn("costs_exceed_target", a["blocks"])
        self.assertAlmostEqual(sum(a["target_fees"].values()), a["target_friction"], 5)
        self.assertLess(a["gap_5_net"], a["stop_net"])

    def test_limit_is_lowest_profitable_tick(self):
        for q in (1, 2, 5, 50, 10000):
            for tick in (0.01, 0.05, 0.1):
                level = self.f.break_even(self.prices[0], q, tick)
                self.assertGreaterEqual(self.f.profit(self.prices[0], level, q, "target"), -1e-8)
                self.assertLess(self.f.profit(self.prices[0], level - tick, q, "target"), 0)
        self.assertEqual(self.f.break_even(364.18, 1, 0.01), 370.59)

    def test_minimum_and_cap_are_per_side(self):
        self.assertAlmostEqual(self.f.components(1, 1, True)["commission"], 1 / 1.1253)
        self.assertEqual(self.f.components(500, 5000, False)["tax"], 1600)
        self.assertGreater(self.f.components(500, 5000, True)["commission"], 1000)

    def test_slip_excludes_limit_fill(self):
        other = replace(self.f, slippage_bps=5)
        self.assertEqual(self.f.amount(100, 10, False, True), other.amount(100, 10, False, True))
        self.assertGreater(other.amount(100, 10, True), self.f.amount(100, 10, True))
        self.assertLess(other.amount(100, 10, False), self.f.amount(100, 10, False))

    def test_whole_share_budget_matches_enumeration(self):
        for cash in (0, 10, 350, 732, 1550):
            for risk in (0, 10, 20, 60):
                lim = Limits(cash, 5, 1100, risk, 42, 3)
                found = lim.check(self.prices, self.f, 0.01)
                possible = [
                    q
                    for q in range(1, 20)
                    if self.f.amount(364.18, q, True) <= lim.ceiling
                    and -self.f.profit(364.18, 358.32, q, "stop") <= min(risk, 42)
                ]
                self.assertEqual(found["affordable_at_stop"], max(possible, default=0))
                stressed = [
                    q for q in possible
                    if -self.f.profit(364.18, 358.32 * .95, q, "stop") <= min(risk, 42)
                ]
                self.assertEqual(found["affordable_with_risk"], max(stressed, default=0))

    def test_cash_exposure_and_risk_separate(self):
        stats = Limits(850, 760, 25, 2, 8, 1).check(self.prices, self.f, 0.01)
        self.assertTrue({"cash", "exposure", "stop_budget", "daily_budget"} <= set(stats["blocks"]))
        self.assertEqual(stats["affordable_with_risk"], 0)

    def test_no_fx_charge_same_currency(self):
        spec = sample_plan()
        spec["profile"]["costs"]["base"] = "USD"
        with self.assertRaises(Problem):
            parse_case(spec)

    def test_bad_params_never_silently_fall_back(self):
        for key, value in (
            ("reward", 0),
            ("block", 0),
            ("opening_bars", 76),
            ("lookback", True),
            ("lookback", 4),
            ("until", "10:10"),
            ("typo", 1),
        ):
            spec = sample_plan()
            spec["profile"][key] = value
            with self.subTest(key=key), self.assertRaises(Problem):
                parse_case(spec)
        for q in (True, 0, 0.5, -2, math.inf, math.nan):
            spec = sample_plan()
            spec["profile"]["limits"]["quantity"] = q
            with self.assertRaises(Problem):
                parse_case(spec)


class DataQuality(Local):
    def setUp(self):
        super().setUp()
        self.m = Profile.parse(sample_plan()["profile"]).market
        self.raw = list(sample_bars(0, 20))

    def cut(self, data, at="10:15", m=None):
        return prepare("FICT", m or self.m, "2025-03-03", at, data)

    def test_no_future_price_can_alter_input(self):
        w = self.cut(self.raw)
        future = [("2025-03-03", "10:15", 0, 0, 0, math.nan, 0), ("2025-03-04", "09:30", 4, 5, 1, 3, 200)]
        self.assertEqual(w, self.cut(self.raw + future))
        self.assertTrue(all(d < w.date for d, _ in w.prior))

    def test_order_does_not_change_results(self):
        self.assertEqual(self.cut(self.raw), self.cut(list(reversed(self.raw))))

    def test_current_gap_or_duplicate_is_fatal(self):
        for rows in (self.raw[:-1], self.raw + [self.raw[-1]], self.raw[:-8] + self.raw[-7:]):
            with self.assertRaises(Problem):
                self.cut(rows)

    def test_insufficient_data_is_fatal(self):
        with self.assertRaises(Problem):
            self.cut(list(sample_bars(0, 14)))

    def test_earlier_duplicate_excludes_day(self):
        w = self.cut(self.raw + [self.raw[60]])
        self.assertEqual(len(w.prior), 19)
        self.assertEqual(w.skipped[self.raw[0][0]], "duplicate")

    def test_rejects_bad_ohlc_and_infinite_numbers(self):
        for values in (
            (1, 1, 2, 1, 1),
            (1, 3, 1, 4, 0),
            (1, 1, 1, float("nan"), 1),
            (1, 1, 1, 1, -1),
            (0, 1, 0, 1, 1),
            (1, 1, 1, 1, math.inf),
        ):
            with self.assertRaises(Problem):
                bar(*values)

    def test_reject_level_mismatch_and_fractional_tick(self):
        raw = sample_plan()
        for levels in ((10.0, 11.0, 12.0), (10.0, 9.33, 9.0), (10.123, 9.0, 12.0)):
            raw["levels"] = dict(zip(("entry", "stop", "target"), levels))
            with self.assertRaises(Problem):
                parse_case(raw)

    def test_early_close(self):
        m = replace(self.m, early=(("2025-03-03", 780), (self.raw[0][0], 780)))
        self.assertEqual(len(self.cut(self.raw, m=m).prior), 19)
        with self.assertRaises(Problem):
            m.slot("15:55", "2025-03-03")

    def test_lunch_is_not_a_gap(self):
        m = Market.from_dict(
            dict(hours=[["09:00", "11:30"], ["12:30", "15:30"]], timezone="Asia/Tokyo", quote="JPY", tick=1)
        )
        self.assertEqual(len(m.starts), 66)
        self.assertEqual(m.slot("12:35", "2025-03-03"), 30)
        with self.assertRaises(Problem):
            m.slot("12:05", "2025-03-03")

    def test_sources_must_match(self):
        path = self.d / "chart.json"
        for k, value in (
            ("currency", "EUR"),
            ("symbol", "ELSE"),
            ("dataGranularity", "1d"),
            ("exchangeTimezoneName", "Europe/Brussels"),
        ):
            meta = dict(
                currency="USD", symbol="FICT", dataGranularity="5m", exchangeTimezoneName=self.m.timezone
            )
            meta[k] = value
            path.write_text(json.dumps({"chart": {"result": [{"meta": meta}]}}))
            with self.assertRaises(Problem):
                yahoo_window(path, "FICT", self.m, "2025-03-03", "10:15")


class Replay(Local):
    def setUp(self):
        super().setUp()
        self.w, self.p = example_window()
        self.plan = orb_levels(opening_signal(self.w.current), self.w.current[-1].c, 0.01, 1.5)

    def test_both_hit_stop_wins_if_open_in_band(self):
        self.assertEqual(resolve(100, 104, 96, 98, 102), (1, 98))

    def test_open_gap_past_stop(self):
        self.assertEqual(resolve(94, 103, 91, 98, 102), (1, 94))

    def test_open_above_target_first(self):
        self.assertEqual(resolve(105, 106, 92, 98, 102), (0, 102))

    def test_can_end_positive_without_touching_target(self):
        r = summarize([(2, 101), (2, 99)], (100, 90, 110), Costs("USD", "USD", 1, 0, 0, 0, 0, 0, 0), 1)
        self.assertEqual(r["counts"]["time"], 2)
        self.assertEqual(r["positive_net"], 1)
        self.assertEqual(r["mean_net"], 0)

    def test_block_optimization_matches_slow_bar_replay(self):
        for length in (1, 2, 6, 40, 78):
            k, last, seed = 8, 76, 551
            results = simulate(make_blocks(self.w.prior, k, last, length), self.plan, 800, seed)
            expected = []
            state = seed + 1
            for _ in range(800):
                p, s, t = self.plan
                anchor, scale = p, 1
                found = None
                for i in range(k + 1, last + 1, length):
                    state = state * 48271 % 2147483647
                    session = self.w.prior[(state * len(self.w.prior)) // 2147483647][1]
                    prev = session[i - 1].c
                    if prev != anchor:
                        scale = p / prev
                    for b in session[i : min(last + 1, i + length)]:
                        found = resolve(b.o * scale, b.h * scale, b.low * scale, s, t)
                        if found:
                            break
                    if found:
                        break
                    anchor = b.c
                    p = scale * anchor
                expected.append(found or (2, p))
            self.assertEqual(results, expected)

    def test_seed_reproducibility_and_exact_denominator(self):
        a = outcome(self.w, self.p, paths=1300, validation=0)
        b = outcome(self.w, self.p, paths=1300, validation=0)
        self.assertEqual(a, b)
        self.assertEqual(a["until"], "15:55")
        self.assertEqual(sum(a["sim"]["counts"].values()), 1300)
        self.assertEqual(sum(a["intact"]["counts"].values()), len(self.w.prior))
        self.assertLessEqual(a["sim"]["positive_net"], a["sim"]["positive_gross"])
        self.assertEqual(a["id"], verify_report(a)["id"])
        # A financing shortfall is shown in private results. No input balance is stored.
        self.assertNotIn('"cash":', json.dumps(a["sizing"]))
        self.assertNotIn('"reserve":', json.dumps(a["sizing"]))
        self.assertTrue(a["paper_only"])

    def test_inconsistent_manual_entry_rejected(self):
        with self.assertRaises(Problem):
            outcome(self.w, self.p, (85.0, 83.0, 87.0))

    def test_expired_signal_does_not_repeat(self):
        self.w.current.append(Bar(102, 103, 101, 102))
        with self.assertRaisesRegex(Problem, "déjà"):
            outcome(self.w, self.p)

    def test_no_signal(self):
        self.w.current[-1] = Bar(100, 100, 100, 100)
        with self.assertRaisesRegex(Problem, "Aucun"):
            outcome(self.w, self.p)

    def test_manual_plan_not_backfilled_by_different_strategy(self):
        d = outcome(self.w, self.p, self.plan, paths=400)
        self.assertIsNone(d["history"])
        self.assertIn("manual", d["cautions"])

    def test_walk_forward_holdouts_and_scores(self):
        r = outcome(self.w, self.p, paths=800, validation=250)
        h = r["history"]
        v = h["validation"]
        self.assertGreater(v["n"], 0)
        self.assertEqual(h["n"], sum(h["counts"].values()))
        self.assertTrue(all(x["training_through"] < x["date"] for x in v["observations"]))
        for key in ("predicted", "baseline", "cost_rule", "intact"):
            self.assertTrue(0 <= v["brier_" + key] <= 1)
        self.assertIsNone(wilson(0, 0))
        self.assertAlmostEqual(wilson(0, 10)[0], 0.0)

    def test_time_exit_checked_in_history(self):
        foo = outcome(self.w, self.p, paths=500, validation=0)
        self.assertTrue(all(t["at"] < foo["until"] for t in foo["history"]["trades"]))
