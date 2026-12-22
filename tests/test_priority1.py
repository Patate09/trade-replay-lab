"""T1 to T3. Generated prices and in-memory assumptions, temporary anonymous ledgers only."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D

from base import Local
from basket import assess_basket
from common import Problem, digest, strictly_json
from economics import Costs, Limits
from engine import outcome, parse_case, verify_report
from financing import budget
from funding import active_funding, envelope
from journal import DB, freeze, transaction
from sample import example_window, sample_plan
from test_p2 import DAY, UP, PaperCase, csv_file, eligible, invoke, write_json
from tracking import observe


def stepped(symbol="FICT", **limits):
    """Artificial jump at EUR 100, with no tax, execution drag or exchange cost in the base case."""
    raw = sample_plan()
    raw.update(symbol=symbol, levels=dict(entry=99, stop=98, target=130))
    p = raw["profile"]
    p["until"] = "10:20"
    p["market"].update(price_unit="EUR", quote="EUR")
    p["costs"].update(commission_bps=0, minimum_quote=0, quote="EUR", tax_bps=0,
                      tax_cap_base=0, fx_bps=0, slippage_bps=0, per_base=1,
                      brackets=[[100, 0, 0], [300, 25, 0]])
    p["limits"].update(quantity=1, risk=10, daily_remaining=10, max_fill_quantity=10)
    p["limits"].update(limits)
    return raw


class TimeExit(Local):
    def test_t1_one_cent_crosses_fee_band_before_target(self):
        path = write_json(self.d / "plan.json", stepped())
        cost = invoke("cost", "--plan", path)["cases"][0]
        card = invoke("card", "--plan", path, "--out", self.d / "card")
        coach = invoke("coach", "--plan", path)
        plan = {**card, "model": {"tick": .01}, "closes_after_cut": ["10:20"],
                "execution": {"entry_volume_state": "sufficient", "capacity": "sufficient"}}
        def close(x):
            return observe(plan, lambda _: (99, max(101, x), 98.5, x, 200), {"10:15": "10:20"})
        for x, net in ((100, 1), (100.01, -23.99), (123.99, -.01), (124, 0)):
            obs = close(x)
            self.assertEqual(obs["status"], "time")
            self.assertAlmostEqual(obs["net"], net)
        self.assertEqual((cost["target_net"], cost["stop_net"], cost["gap_5_net"]), (6, -1, -5.9))
        self.assertEqual(cost["break_even_market"], 99)
        self.assertEqual(cost["break_even_after_time"], 124)
        self.assertEqual([x["state"] for x in (cost, card, coach)], ["BLOCK"] * 3)
        self.assertEqual((cost["guard_price"], cost["guard_loss"]), (100.01, 23.99))
        self.assertEqual(cost["base_blocks"], ["time_budget", "daily_time_budget"])
        self.assertAlmostEqual(card["funding"]["held_loss"], 24.23815)
        self.assertAlmostEqual(card["funding"]["held_cash"], 99.2475)
        self.assertEqual((cost["guard_exit"], cost["gap_guard_loss"]), ("time", 5.9))
        self.assertEqual((cost["guard_overshoot"], cost["gap_overshoot"]), (13.99, 0))
        self.assertEqual((cost["affordable_at_stop"], cost["affordable_with_risk"],
                          cost["affordable_under_stress"]), (1, 0, 0))
        self.assertAlmostEqual(card["lines"]["time"]["net"], -23.99)
        for text in (coach["answer"], (self.d / "card/card.html").read_text(encoding="utf-8")):
            for marker in ("échéance", "100,01", "23,99", "13,99", "100,26", "24,238150", "124 EUR"):
                self.assertIn(marker, text)

    def test_t1_decimal_sweep_reservations_old_holds_basket_and_history(self):
        raw = stepped(risk=30, daily_remaining=40)
        p, _, day, _, levels = parse_case(raw, arithmetic=True)
        plan = p.limits.check(levels, p.costs, .01)
        for mode, debit, factor in (("base", "99", "1"), ("entry_slip", "99.2475", "1"),
                                    ("round_trip_slip", "99.2475", ".9975")):
            row = plan if mode == "base" else plan["budget_stress"][mode]
            def loss(k):
                value = D(k) / 100 * D(factor)
                return D(debit) - value + (25 if value > 100 else 0)
            worst, at = max((loss(k), k) for k in range(9310, 13000))
            self.assertEqual((row["guard_loss"], row["guard_price"]), (float(worst), at / 100))
        basket = assess_basket([raw, dict(raw, symbol="TWO")])
        self.assertEqual(basket["guard_loss"], 47.98)
        self.assertEqual(basket["gap_guard_loss"], 11.8)
        self.assertIn("basket_daily_budget", basket["blocks"])
        self.assertAlmostEqual(basket["reservation"]["held_loss"], 48.4763)
        self.assertEqual(basket["reservation"]["daily_overshoot"], 8.4763)
        self.assertTrue(all(x["state"] == "REVIEW" for x in basket["cases"]))
        p = replace(p, limits=replace(p.limits, risk=10))
        self.assertIn("time_budget", budget(p, levels, day)["failed_stresses"]["base"])
        frozen = dict(version="trade-replay/0.7.5", levels=raw["levels"], costs=raw["profile"]["costs"],
                      model={"tick": .01}, funding=dict(basket["cases"][0]["funding"], held_loss=6.38025))
        original = deepcopy(frozen)
        self.assertAlmostEqual(active_funding(frozen)["held_loss"], 24.23815)
        self.assertEqual(frozen, original)

    def test_t1_exact_target_is_a_limit_and_debit_at_a_time_exit_is_reserved(self):
        c = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0, brackets=((100, 0, 0), (500, 140, 0)))
        limits = Limits(120, 0, 100, 10, 10, 1)
        at_limit = limits.check((99, 98, 100.01), c, .01)
        self.assertEqual(at_limit["guard_exit"], "gap")
        self.assertEqual(at_limit["base_blocks"], ["costs_exceed_target"])
        self.assertNotIn("break_even_after_time", at_limit)
        no_recovery = limits.check((99, 98, 239), c, .01)
        self.assertIsNone(no_recovery["break_even_after_time"])
        time = limits.check((99, 98, 260), c, .01)
        self.assertEqual(time["break_even_after_time"], 239)
        self.assertEqual(time["guard_exit"], "time")
        self.assertEqual((time["exit_debit"], time["cash_required"]), (39.99, 138.99))
        self.assertEqual(time["cash_shortfall"], 18.99)
        self.assertEqual(time["base_blocks"], ["cash", "time_budget", "daily_time_budget"])

    def test_t1_report_tape_summary_and_batch_share_the_veto(self):
        from batch import compact
        from paper import redact
        from report import html_report
        from tape import capsule

        w, p = example_window()
        costs = Costs("EUR", "USD", 1.1, 0, 0, 0, 0, 0, 0, exit_per_base=1.1,
                      brackets=((105, 0, 0), (1000, 25, 0)))
        limits = replace(p.limits, quantity=1, risk=10, daily_remaining=10, max_fill_quantity=5)
        p = replace(p, costs=costs, limits=limits)
        levels = (101.5, 100.2, 140.5)
        report = outcome(w, p, levels, synthetic=True, paths=100, validation=0)
        path = write_json(self.d / "report", report)
        doc = verify_report(strictly_json(path))
        row = compact(doc, "TEST")
        self.assertIn("time_budget", row["reason"])
        self.assertEqual((row["guard_exit"], row["guard_price"], row["break_even_after_time"]),
                         ("time", 105.01, 126.5))
        self.assertIn("126,5 USD", html_report(doc))
        tape = capsule(w, p, levels, synthetic=True, report=doc)
        self.assertIn("loss_limit", tape["source_decision"]["blocks"])
        self.assertNotIn("guard_price", tape["source_decision"])
        self.assertEqual(redact(path, self.d / "summary")["budget_status"], "exceeded")
        doc["sizing"]["guard_exit"] = "gap"
        doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
        with self.assertRaises(Problem):
            verify_report(doc)

    def test_t1_equality_and_subcent_overrun_under_stress_only(self):
        for delta in (0, 1e-8, -1e-8):
            raw = stepped(risk=24.23815 + delta, daily_remaining=100)
            doc = invoke("card", "--plan", write_json(self.d / "plan", raw))
            row = doc["sizing"]["budget_stress"]["round_trip_slip"]
            self.assertEqual(doc["sizing"]["base_blocks"], [])
            self.assertEqual(row["blocks"], ["time_budget"] if delta < 0 else [])
            self.assertEqual(doc["state"] == "BLOCK", delta < 0)
            self.assertAlmostEqual(row["guard_overshoot"], max(0, -delta), delta=1e-12)

    def test_t1_discrete_tick_makes_four_fail_but_five_fit(self):
        c = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0, brackets=((35, 0, 0), (200, 36, 0)))
        for q, allowed in ((4, False), (5, True)):
            limits = Limits(200, 0, 200, 11.2, 11.2, q, max_fill_quantity=5)
            row = limits.check((3, 2, 20), c, 1)
            self.assertEqual(not row["blocks"], allowed)
            self.assertEqual(row["affordable_with_risk"], 5)
            self.assertEqual(row["affordable_under_stress"], 5)


class Decisions(PaperCase):
    def finish(self, doc, bar=UP, mode="track"):
        path = csv_file(self.d / "bars.csv", [("10:15", bar)], doc["symbol"])
        path.write_text(path.read_text().replace(DAY, doc["date"]))
        opts = ("--record",) if mode == "replay-reject" else ()
        return invoke(mode, "--journal", self.book, "--id", doc["id"], "--bars", path,
                      "--through", doc["date"] + "T10:20", *opts)

    def test_t2_exit_debit_leaves_shortfall_even_when_nothing_open(self):
        limits = dict(quantity=1, reserve=0, committed_risk=0, daily_remaining=100, risk=100)
        cash = eligible(cash=200, **limits)["funding"]["held_cash"]
        doc = eligible(cash=cash, **limits)
        self.record(doc)
        result = self.finish(doc, (.01, .02, .01, .01, 50))
        row = result["result"]["reconciliation"]["actual"]
        self.assertLess(row["exit"]["total"], 0)
        self.assertAlmostEqual(row["net"], row["exit"]["total"] - row["entry"]["total"])
        b = result["balance"]
        self.assertEqual(b, self.view()["balance"])
        self.assertAlmostEqual(b["realized_loss"], 93.26503123418182)
        self.assertEqual((b["held_cash"], b["available_cash"], b["daily_overshoot"]), (0, 0, 0))
        self.assertEqual(b["cash_shortfall"], .214643)
        self.assertEqual(b["blocks"], ["basket_cash"])
        self.assertEqual(b["realized_cash_shortfall"], .214643)
        answer = invoke("coach", "--intent", "followup", "--journal", self.book, "--id", doc["id"])
        self.assertIn("0,214643", answer["answer"])
        for cmd, opt, period in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            folder = self.d / cmd
            rep = invoke(cmd, opt, period, "--journal", self.book, "--out", folder)
            day = rep["currencies"]["EUR"]["dates"][DAY]["daily_risk"]
            for key in ("realized_cash_shortfall", "cash_shortfall", "available_cash", "daily_overshoot"):
                self.assertEqual(day[key], b[key])
            self.assertIn("0,214643", (folder / (cmd + ".html")).read_text(encoding="utf-8"))

    def test_t2_prior_losses_locks_unknown_and_subcent_amounts(self):
        wallet = dict(cash_after_reserve=200, capital_ceiling=100, capital_base=100,
                      daily_remaining=150, committed_risk=10, held_cash=2, held_loss=3)
        for delta in (0, 1e-8, -1e-8, .01, -.01, 4):
            value = envelope(wallet, [], 90 + delta, prior_loss=10)
            self.assertAlmostEqual(value["cash_shortfall"], max(0, delta), delta=1e-12)
            self.assertAlmostEqual(value["available_cash"], max(0, -delta), delta=1e-12)
            self.assertEqual(value["daily_overshoot"], 0)
            self.assertEqual("basket_cash" in value["blocks"], delta > 0)
        locked = dict(wallet, held_cash=4, held_loss=5)
        b = envelope(wallet, [wallet], 91, locked=[locked], prior_loss=10)
        self.assertEqual((b["realized_cash_shortfall"], b["cash_shortfall"], b["available_cash"]), (1, 7, 0))
        self.assertEqual(b["available_loss"], 41)
        unknown = envelope(wallet, [], 91, locked=[dict(locked, held_cash=None)], prior_loss=10)
        self.assertIsNone(unknown["cash_shortfall"])
        self.assertIsNone(unknown["available_cash"])
        self.assertEqual(unknown["realized_cash_shortfall"], 1)
        self.assertEqual(unknown["blocks"], ["stress_unpriced", "basket_cash"])

    def test_t2_late_loss_updates_cash_once_without_rebooking_in_the_new_week(self):
        a = eligible(quantity=1)
        self.record(a)
        args = ("--journal", self.book, "--id", a["id"])
        path = self.d / "first.csv"
        result = invoke("track", *args, "--bars", csv_file(path, []), "--through", DAY + "T10:30")
        invoke("close-unknown", *args, "--expect-head", result["head"])
        b = eligible("LATER", quantity=1, session="2025-03-10", cash=200, reserve=0)
        self.record(b)
        other = self.finish(b)
        resolved = invoke("resolve-unknown", *args, "--expect-head", other["head"],
                          "--bars", csv_file(path, [("10:15", (.01, .02, .01, .01, 50))]))
        prior = -resolved["result"]["net"]
        for cmd, opt, period in (("weekly", "--week", "2025-W11"), ("annual", "--year", "2025")):
            rep = invoke(cmd, opt, period, "--journal", self.book)
            day = rep["currencies"]["EUR"]["dates"][b["date"]]
            self.assertEqual(day["net"], other["result"]["net"])
            self.assertEqual(day["daily_risk"]["realized_loss"], 0)
            self.assertEqual(day["daily_risk"]["prior_loss"], prior)
            self.assertAlmostEqual(day["daily_risk"]["available_cash"], 200 - prior)
            self.assertEqual(day["daily_risk"]["available_cash"], resolved["balance"]["available_cash"])

    def test_t3_accept_after_refusal_requires_explicit_revision(self):
        a, b = eligible(seed=19), eligible(seed=20)
        first = self.record(a, action="reject", notes=())
        path = write_json(self.d / "candidate.json", b)
        card = invoke("card", "--report", path, "--journal", self.book)
        self.assertEqual(card["state"], "BLOCK")
        self.assertIn("revision_required", card["blocks"])
        self.assertEqual(card["projection"]["required_replacement"], a["id"])
        self.assertNotIn("_opportunity", card)
        self.assertIn("--replaces", invoke("coach", "--report", path, "--journal", self.book)["answer"])
        with self.assertRaisesRegex(Problem, "--replaces"):
            self.record(b)
        self.assertEqual((self.view()["events"], self.view()["head"]), (1, first["head"]))
        second = self.record(b, "--replaces", a["id"])
        for k in ("id", "rule_id"):
            self.assertEqual(first["opportunity"][k], second["opportunity"][k])
        self.assertEqual(self.view()["revised"], [a["id"]])
        self.assertEqual(self.view()["open"], [b["id"]])
        net = self.finish(b)["result"]["net"]
        for cmd, opt, period in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            rep = invoke(cmd, opt, period, "--journal", self.book)
            counts = rep["counts"]
            self.assertEqual((counts["closed"], counts["rejected"], counts["revised"]), (1, 0, 1))
            self.assertEqual(rep["currencies"]["EUR"]["net"], net)
            self.assertEqual(rep["rejection_counts"]["favorable"], 0)

    def test_t3_accept_first_later_refusal_is_an_unbooked_variant(self):
        a, b = eligible(seed=20), eligible(seed=19)
        first = self.record(a)
        rejected = self.record(b, action="reject", notes=())
        self.assertEqual(rejected["opportunity"]["role"], "variant")
        self.assertEqual(rejected["opportunity"]["initial_id"], a["id"])
        self.assertEqual(first["balance"], rejected["balance"])
        net = self.finish(a)["result"]["net"]
        replay = self.finish(b, mode="replay-reject")
        self.assertFalse(replay["counted"])
        self.assertFalse(replay["booked"])
        self.assertEqual(self.view()["variants"], [b["id"]])
        for cmd, opt, period in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            rep = invoke(cmd, opt, period, "--journal", self.book)
            self.assertEqual((rep["counts"]["total"], rep["variant_count"]), (1, 1))
            self.assertEqual(rep["currencies"]["EUR"]["net"], net)
            self.assertEqual(rep["rejection_counts"]["favorable"], 0)

    def test_t3_wrong_variant_and_post_observation_revisions_are_refused(self):
        a, b, c = (eligible(seed=i) for i in (19, 20, 21))
        self.record(a, action="reject", notes=())
        second = self.record(b, action="reject", notes=())
        with self.assertRaisesRegex(Problem, "--replaces " + a["id"]):
            self.record(c, "--replaces", b["id"])
        self.assertEqual(self.view()["head"], second["head"])
        old = self.finish(a, mode="replay-reject")
        for options in ((), ("--replaces", a["id"])):
            with self.assertRaises(Problem):
                self.record(c, *options)
        self.assertEqual(self.view()["head"], old["head"])
        self.assertIsNone(self.view()["balance"])

    def test_t3_distinct_session_and_rule_do_not_need_revision(self):
        first = eligible(seed=19)
        other = eligible(seed=20, until="10:35")
        later = eligible(seed=20, session="2025-03-04")
        a = self.record(first, action="reject", notes=())
        b = self.record(other)
        self.assertEqual(a["opportunity"]["id"], b["opportunity"]["id"])
        self.assertNotEqual(a["opportunity"]["rule_id"], b["opportunity"]["rule_id"])
        self.finish(other)
        c = self.record(later)
        self.assertNotEqual(a["opportunity"]["id"], c["opportunity"]["id"])
        self.assertEqual(a["opportunity"]["rule_id"], c["opportunity"]["rule_id"])
        self.finish(later)
        self.assertEqual(self.view()["rejected"], [first["id"]])
        self.assertEqual(self.view()["closed"], [other["id"], later["id"]])

    def test_t3_mixed_cases_without_a_journal_index_are_order_independent(self):
        from review import summarize_period
        from review_sample import entries

        accepted, _, refused, *_ = entries()
        refused["plan"]["symbol"] = refused["symbol"] = accepted["symbol"]
        for cases in ((accepted, refused), (refused, accepted)):
            result = summarize_period(iter(cases), "weekly", "2025-W10", demo=True)
            self.assertEqual((result["counts"]["total"], result["counts"]["rejected"]), (1, 0))
            self.assertEqual(result["currencies"]["EUR"]["net"], 9)
            shadow, = result["variants"]
            self.assertEqual(shadow["opportunity"]["initial_id"], accepted["id"])
            self.assertFalse(shadow["counted"])
            self.assertFalse(shadow["booked"])

    def test_t3_only_one_concurrent_revision_can_consume_a_refusal(self):
        from concurrent.futures import ThreadPoolExecutor

        first = eligible(seed=19)
        self.record(first, action="reject", notes=())

        def attempt(doc):
            try:
                return self.record(doc, "--replaces", first["id"])["id"]
            except Problem:
                return None

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(attempt, [eligible(seed=20), eligible(seed=21)]))
        self.assertEqual(results.count(None), 1)
        ledger = self.view()
        self.assertEqual(ledger["events"], 2)
        self.assertEqual(ledger["revised"], [first["id"]])
        self.assertEqual(ledger["open"], [x for x in results if x])

    def test_t3_preexisting_double_initial_is_read_once_without_rewriting(self):
        a, b = eligible(seed=19), eligible(seed=20)
        self.record(a, action="reject", notes=())
        # Construct the exact pre-fix event shape in the temporary SQLite fixture.
        plan = dict(freeze(b), version="trade-replay/0.7.5")
        event = dict(id=b["id"], symbol=b["symbol"], plan=plan, action="accept", revision=1,
                     replaces=None, hypothesis="target_before_stop", invalidation="stop_or_expiry", reason="rule_test")
        with transaction(self.book, write=True) as book:
            book.append({**event, "opportunity": book.opportunity(event)})
        net = self.finish(b)["result"]["net"]
        self.finish(a, mode="replay-reject")
        snapshot = (self.book / DB).read_bytes()
        ledger = self.view("--id", a["id"])
        self.assertEqual((ledger["events"], ledger["variants"], ledger["rejected"]), (4, [a["id"]], []))
        self.assertEqual(ledger["entry"]["recorded_opportunity"]["role"], "initial")
        self.assertEqual(ledger["entry"]["opportunity"]["initial_id"], b["id"])
        self.assertIn("counterfactual", ledger["entry"])
        for cmd, opt, period in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            view = invoke(cmd, opt, period, "--journal", self.book, "--expect-head", ledger["head"])
            self.assertEqual(view["counts"]["total"], 1)
            self.assertEqual(view["variant_count"], 1)
            self.assertEqual(view["rejection_counts"]["favorable"], 0)
            self.assertEqual(view["currencies"]["EUR"]["net"], net)
        self.assertEqual((self.book / DB).read_bytes(), snapshot)
