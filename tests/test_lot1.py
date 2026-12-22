"""Lot 1. Independent, anonymous regressions for negative sale credits, FX, days and ORB."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from math import fsum

from base import Local
from basket import assess_basket
from batch import compact
from card import assemble, card_html, from_plan
from coach import explain
from common import Problem, digest
from economics import Costs, Limits
from engine import Profile, outcome, verify_report
from funding import active_funding, envelope
from journal import transaction
from report import html_report
from review import summarize_period
from review_sample import entries
from sample import example_window, sample_plan
from simulation import historical
from test_p2 import DAY, PaperCase, csv_file, eligible, invoke, scenario, write_json
from test_p4 import dated


def small(rate=None, cash=12.03, risk=20):
    raw = scenario(limits=Limits(cash, 0, 50, risk, 45, 1, 0, 5), capital=cash)
    raw["levels"].update(entry=10, stop=1, target=15)
    p = raw["profile"]
    if rate is None:
        p["market"].update(quote="EUR", price_unit="EUR")
        p["costs"]["quote"] = "EUR"
    p["costs"].update(minimum_quote=2, exit_per_base=rate)
    return raw


class SaleRisk(Local):
    def test_r01_debit_and_negative_proceeds_must_both_be_funded(self):
        raw = small()
        card = assemble(from_plan(raw))
        p, wallet, projected = card["sizing"], card["funding"], card["projection"]
        self.assertEqual(card["state"], "BLOCK")
        self.assertIn("cash", p["base_blocks"])
        self.assertEqual((p["entry_cost"], p["cash_required"], p["exit_debit"]), (12, 13.05, 1.05))
        self.assertEqual(p["cash_shortfall"], 1.02)
        self.assertAlmostEqual(wallet["held_cash"], 13.077375)
        self.assertAlmostEqual(projected["cash_shortfall"], 1.047375)
        self.assertEqual(projected["available_cash"], 0)
        self.assertEqual(p["affordable_at_stop"], 0)
        self.assertEqual(p["affordable_under_stress"], 0)
        self.assertEqual(p["passive"]["capital"], 12)
        plan = write_json(self.d/"entry.json", raw)
        page = self.d/"card"
        self.assertEqual(invoke("card", "--plan", plan, "--out", page)["state"], "BLOCK")
        self.assertEqual(invoke("coach", "--plan", plan)["state"], "BLOCK")
        for text in ((page/"card.html").read_text(encoding="utf-8"), invoke("coach", "--plan", plan)["answer"]):
            self.assertIn("1,047375", text)
            self.assertIn("13,077375", text)

    def test_r01_equality_tiny_shortfall_and_max_purchase(self):
        for delta, blocked in ((0, False), (-2e-8, True), (.01, False)):
            raw = small(cash=13.077375 + delta)
            raw["profile"]["limits"]["max_investment"] = 12.025
            p = assemble(from_plan(raw))
            self.assertEqual(p["state"] == "BLOCK", blocked)
            self.assertEqual(p["sizing"]["affordable_under_stress"], int(not blocked))
            self.assertEqual(bool(p["projection"]["cash_shortfall"]), blocked)
            self.assertNotIn("exposure", p["sizing"]["budget_stress"]["round_trip_slip"]["blocks"])

    def test_r01_tiny_debit_is_not_shown_as_zero(self):
        raw = small(cash=100)
        raw["profile"]["costs"]["minimum_quote"] = .95000002
        result = from_plan(raw)["sizing"]
        self.assertAlmostEqual(result["exit_debit"], 2e-8, places=14)
        self.assertIn("exit_debit", result["cautions"])
        basket = assess_basket([raw, dict(raw, symbol="TWO")])
        self.assertAlmostEqual(basket["exit_debit"], 4e-8, places=14)

    def test_r01_upgrade_does_not_release_or_rewrite_a_legacy_hold(self):
        plan = assemble(from_plan(small(.95, cash=100)))
        expected = deepcopy(plan["funding"])
        plan.update(version="trade-replay/0.7.0", model={"tick": .01})
        plan["funding"].update(held_cash=12.025, held_loss=13.077375)
        frozen = deepcopy(plan)
        self.assertEqual(active_funding(plan), expected)
        self.assertEqual(plan, frozen)
        plan["funding"].update(held_cash=20, held_loss=25)
        hold = active_funding(plan)
        self.assertEqual((hold["held_cash"], hold["held_loss"]), (20, 25))
        del plan["model"]["tick"]
        unknown = envelope(plan["funding"], [active_funding(plan)])
        self.assertIn("stress_unpriced", unknown["blocks"])
        self.assertIsNone(unknown["available_cash"])

    def test_r01_two_individually_affordable_lines_need_both_exit_debits(self):
        raw = small(cash=25)
        b = assess_basket([raw, dict(raw, symbol="TWO")])
        self.assertEqual([x["state"] for x in b["cases"]], ["REVIEW", "REVIEW"])
        self.assertEqual(b["state"], "BLOCK")
        self.assertEqual(b["entry_cost"], 24)
        self.assertEqual(b["cash_required"], 26.1)
        self.assertEqual(b["cash_shortfall"], 1.1)
        self.assertEqual(b["reservation"]["cash_shortfall"], 1.15475)
        self.assertEqual(b["budget_stress"]["round_trip_slip"]["cash_shortfall"], 1.15475)

    def test_r01_basket_cash_cannot_exceed_declared_capital_with_a_daily_breach(self):
        raw = scenario(limits=Limits(1000, 0, 500, 40, 10, 1, 0, 5), capital=150)
        b = assess_basket([raw, dict(raw, symbol="TWO")])
        self.assertEqual((b["cash_shortfall"], b["reservation"]["cash_shortfall"]), (50, 50.5))
        self.assertEqual(b["budget_stress"]["round_trip_slip"]["cash_shortfall"], 50.5)
        for group in (b, b["reservation"]):
            self.assertIn("basket_cash", group["blocks"])
            self.assertIn("basket_daily_budget", group["blocks"])

    def test_r02_fx_must_cover_the_actual_debit(self):
        card = assemble(from_plan(small(.95, cash=100, risk=13.09)))
        p = card["sizing"]
        self.assertEqual(card["state"], "BLOCK")
        self.assertEqual(p["budget_exit_per_base"], .95)
        for text in (card_html(card), explain(card)["answer"]):
            self.assertIn("0,95 USD par EUR", text)
            self.assertIn("13,132763", text)
        self.assertEqual((p["guard_loss"], p["stop_loss"]), (13.105263, 13.052632))
        self.assertEqual(p["gap_overshoot"], .015263)
        self.assertIn("gap_budget", p["blocks"])
        self.assertEqual(p["affordable_under_stress"], 0)
        self.assertEqual(p["budget_stress"]["round_trip_slip"]["guard_loss"], 13.132763)
        self.assertAlmostEqual(card["funding"]["held_loss"], float(D(12)+D(".025")+D("1.052375")/D(".95")))
        self.assertEqual(card["funding"]["held_cash"], card["funding"]["held_loss"])

    def test_r02_debit_and_rate_can_change_at_an_interior_commission_step(self):
        raw = small(.95, cash=100)
        raw["profile"]["costs"].update(minimum_quote=0, brackets=[[.97, 0, 0], [100, 2, 0]])
        p = from_plan(raw)["sizing"]
        self.assertEqual(p["guard_price"], .98)
        self.assertEqual(p["guard_loss"], round(12+1.02/.95, 6))
        self.assertEqual(p["gap_5_loss"], 11.05)
        self.assertEqual(p["stop_loss"], round(12+1/.95, 6))
        self.assertEqual(p["budget_exit_per_base"], .95)

    def test_r02_grid_independent_decimal_bounds_on_every_stress(self):
        for rate in map(D, (".70", ".80", ".90", ".95", ".99", "1.00", "1.10")):
            for fee in (0, 1, 2, 3, 5, 8):
                for stop in (1, 2, 4, 6, 8):
                    raw = small(float(rate), cash=100, risk=100)
                    raw["profile"]["costs"]["minimum_quote"] = fee
                    raw["levels"].update(stop=stop, target=40)
                    entry = D("10.025") + fee
                    exit_before_fx = stop*D(".95")*D(".9975") - fee
                    expected = entry - min(exit_before_fx/r for r in (1, rate, rate*D("1.0025")))
                    card = assemble(from_plan(raw))
                    self.assertAlmostEqual(card["funding"]["held_loss"], float(expected), places=11)
                    self.assertAlmostEqual(card["funding"]["held_cash"], float(max(entry, expected)), places=11)
                    raw["profile"]["limits"]["risk"] = float(expected-D(".000001"))
                    denied = from_plan(raw)["sizing"]
                    self.assertTrue(denied["blocks"])
                    self.assertEqual(denied["affordable_under_stress"], 0)

    def test_r02_nonmonotone_capacity_and_zero_credit(self):
        c = Costs("EUR", "USD", 1, 0, 19, 0, 0, 0, 0, exit_per_base=.1)
        limit = Limits(50, 0, 50, 50, 50, 1)
        p = limit.check((10, 9, 60), c, .01)
        self.assertIn("cash", p["blocks"])
        self.assertEqual(p["affordable_under_stress"], 3)
        self.assertFalse(replace(limit, quantity=3).check((10, 9, 60), c, .01)["blocks"])
        zero = limit.check((10, 1, 20), replace(c, minimum_quote=.95), .01)
        self.assertEqual(zero["exit_debit"], 0)
        self.assertEqual(zero["cash_required"], zero["entry_cost"])


class DailyRisk(PaperCase):
    def test_r03_gap_is_a_daily_overrun_without_a_line_overrun_or_violation(self):
        doc = eligible("TESTLOSS", risk=80, daily_remaining=56, committed_risk=0)
        self.record(doc)
        path = csv_file(self.d/"prices", [("10:15", (85, 87, 83, 86, 120))], "TESTLOSS")
        args = ("--journal", self.book, "--id", doc["id"])
        tracked = invoke("track", *args, "--bars", path, "--through", DAY+"T10:20")
        x = tracked["balance"]
        self.assertAlmostEqual(x["realized_loss"], 76.75683618181819)
        self.assertEqual(x["daily_overshoot"], 20.756836)
        self.assertEqual(x["realized_overshoot"], 20.756836)
        self.assertEqual((x["held_loss"], x["reserved_overshoot"], x["available_loss"]), (0, 0, 0))
        self.assertEqual(self.view()["balance"], x)
        self.assertEqual(tracked["result"]["risk_overrun"], 0)
        self.assertEqual(tracked["result"]["rule_status"], "respected")
        answer = invoke("coach", "--intent", "followup", *args)["answer"]
        self.assertIn("20,756836", answer)
        self.assertIn("ligne", answer)
        for cmd, span in (("weekly", "2025-W10"), ("annual", "2025")):
            folder = self.d/cmd
            period = "--week" if cmd == "weekly" else "--year"
            report = invoke(cmd, period, span, "--journal", self.book, "--out", folder)
            eur = report["currencies"]["EUR"]
            self.assertEqual(eur["overrun_count"], 0)
            self.assertEqual(eur["daily_overrun_count"], 1)
            self.assertAlmostEqual(eur["daily_overrun_amount"], 20.756836, places=6)
            self.assertEqual(eur["dates"][DAY]["daily_risk"]["realized_overshoot"], 20.756836)
            self.assertIn("20,756836", next(folder.glob("*.html")).read_text(encoding="utf-8"))
        raw = scenario("NEXT", limits=Limits(900, 100, 500, 80, 56, 1, 0, 10), capital=1000)
        raw["at"] = "10:20"
        card = invoke("card", "--plan", write_json(self.d/"next", raw), "--journal", self.book)
        self.assertIn("basket_daily_budget", card["blocks"])
        self.assertGreater(card["projection"]["daily_overshoot"], x["daily_overshoot"])
        self.assertIn("20,756836", explain(card)["answer"])
        self.assertIn("Dépassement total projeté", card_html(card))

    def test_r03_closed_day_stays_separate_from_a_later_session(self):
        # Exercise only the in-memory balance calculation. No journal events are written.
        _, loss, _, _, later = entries()
        loss["plan"]["funding"].update(daily_remaining=8, committed_risk=1)
        later["plan"]["date"] = "2025-03-04"
        with transaction(self.book, create=True, write=True) as book:
            book.entries = {e["id"]: dict(e, action="accept") for e in (loss, later)}
            book.latest_day = later["plan"]["date"]
            old = book.portfolio(day=DAY)
            self.assertEqual((old["daily_limit"], old["realized_loss"], old["daily_overshoot"]), (7, 11, 4))
            self.assertEqual(old["held_loss"], 0)
            new = book.portfolio()
            self.assertEqual((new["date"], new["realized_loss"], new["daily_overshoot"]), ("2025-03-04", 0, 0))
            self.assertEqual(new["held_loss"], later["plan"]["funding"]["held_loss"])

    def test_r03_multi_close_winner_and_open_hold_do_not_change_realized_overrun(self):
        cases = entries()
        extra = deepcopy(cases[1])
        extra["id"] = extra["plan"]["id"] = digest("SECOND LOSS")
        cases.append(extra)
        for item in cases:
            item["plan"]["funding"].update(daily_remaining=20, committed_risk=2)
        held = cases[4]["plan"]["funding"]["held_loss"]
        for kind, label in (("weekly", "2025-W10"), ("annual", "2025")):
            totals = summarize_period(cases, kind, label, demo=True)["currencies"]["EUR"]
            day = totals["dates"][DAY]["daily_risk"]
            self.assertEqual((totals["net"], day["realized_loss"], day["daily_limit"]), (-13, 22, 18))
            self.assertEqual((totals["daily_overrun_count"], totals["daily_overrun_amount"]), (1, 4))
            self.assertEqual((day["realized_overshoot"], day["held_loss"]), (4, held))
            self.assertAlmostEqual(day["daily_overshoot"], 4+held, places=6)
        cases[4]["plan"]["funding"]["daily_remaining"] += 1
        totals = summarize_period(cases, "annual", "2025", demo=True)["currencies"]["EUR"]
        self.assertIsNone(totals["dates"][DAY]["daily_risk"])
        self.assertEqual(totals["daily_unknown"], [DAY])

    def test_r03_external_risk_and_reservations_are_consumed_once(self):
        hold = from_plan(small(cash=100))["funding"]
        hold.update(committed_risk=4, daily_remaining=60, held_loss=12)
        for spent, actual, reserved, total, free in (
                (0, 0, 0, 0, 44), (44, 0, 0, 0, 0), (50, 0, 6, 6, 0),
                (56, 0, 12, 12, 0), (60, 4, 12, 16, 0)):
            p = envelope(hold, [hold], spent)
            self.assertEqual((p["realized_overshoot"], p["reserved_overshoot"],
                              p["daily_overshoot"], p["available_loss"]), (actual, reserved, total, free))
        small_excess = envelope(hold, [], 56.000000002)
        self.assertGreater(small_excess["realized_overshoot"], 0)


class DatedSignals(Local):
    def setUp(self):
        super().setUp()
        self.w, _ = example_window()
        self.inputs = {day: dated(day) for day, _ in self.w.prior}
        for item in self.inputs.values():
            item["profile"]["costs"]["minimum_quote"] = .05

    def replay(self, cap, raw):
        p = sample_plan()["profile"]
        p["costs"].update(minimum_quote=0, commission_bps=0, brackets=[[cap, 1, 8]])
        return verify_report(outcome(self.w, Profile.parse(p), paths=100, validation=100, history_profiles=raw))

    def test_r04_dated_sample_is_independent_of_current_fee_ceiling(self):
        first = self.replay(2000, self.inputs)["history"]
        report = self.replay(517.25, self.inputs)
        second = report["history"]
        self.assertEqual((first["n"], second["n"], second["omitted"]["unpriced"]), (49, 36, 13))
        self.assertEqual(second["fundable"]["considered"], 49)
        self.assertEqual(first["fundable"], second["fundable"])
        self.assertEqual(first["signals"], second["signals"])
        f = second["fundable"]
        self.assertEqual((f["priced"], f["positive_net"], f["excluded"]), (49, 22, 0))
        self.assertAlmostEqual(fsum(item["net"] for item in f["cases"]), 3.09090909090909)
        self.assertIn("49 sur 49", html_report(report))
        self.assertNotIn("49 sur 36", html_report(report))
        summary = compact(report, "fixture")
        self.assertEqual((summary["signals"], summary["history_priced"], summary["history_unpriced"]),
                         (49, 36, 13))
        self.assertEqual((summary["fundable_considered"], summary["fundable_priced"]), (49, 49))

    def test_r04_dated_view_survives_even_if_every_current_trade_is_unpriced(self):
        raw = sample_plan()["profile"]
        raw["costs"].update(minimum_quote=0, commission_bps=0, brackets=[[100, 1, 8]])
        p = Profile.parse(raw)
        last = p.market.slot(p.until, self.w.date)
        h = historical(self.w.prior, p.market, last, p.opening_bars, p.reward, p.costs, p.limits.quantity,
                       19, p.block, profile=p, history_profiles=self.inputs, price_origin="synthetic")
        self.assertEqual((h["n"], h["omitted"]["unpriced"], len(h["signals"])), (0, 49, 49))
        self.assertEqual((h["fundable"]["considered"], h["fundable"]["priced"]), (49, 49))

    def test_r04_unpriced_signal_still_has_its_own_dated_exclusion(self):
        report = self.replay(517.25, None)
        h = report["history"]
        self.assertEqual(h["fundable"]["primary"], {"no_snapshot": 49})
        missing = next(x["date"] for x in h["omissions"] if x["reason"] == "unpriced")
        raw = deepcopy(self.inputs)
        raw[missing]["profile"]["limits"]["cash"] = 0
        h = self.replay(517.25, raw)["history"]
        self.assertEqual(h["fundable"]["primary"], {"cash": 1})
        self.assertNotIn(missing, h["fundable"]["unused_snapshots"])

    def test_r04_reload_checks_even_the_signals_not_priced_today(self):
        report = self.replay(517.25, self.inputs)
        h = report["history"]
        missing = next(x["date"] for x in h["omissions"] if x["reason"] == "unpriced")
        index = next(i for i, t in enumerate(h["signals"]) if t["date"] == missing)
        for field in ("signals", "cases", "net", "price", "omission"):
            bad = deepcopy(report)
            history = bad["history"]
            if field == "signals":
                history["signals"].pop(index)
            elif field == "cases":
                history["fundable"]["cases"].pop(index)
            elif field == "net":
                history["fundable"]["cases"][index]["net"] += 1
            elif field == "price":
                history["signals"][index]["entry"] += .01
            else:
                next(x for x in history["omissions"] if x["date"] == missing)["reason"] = "no_signal"
            bad["id"] = digest({k: v for k, v in bad.items() if k != "id"})
            with self.assertRaises(Problem, msg=field):
                verify_report(bad)
