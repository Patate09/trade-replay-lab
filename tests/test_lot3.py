"""Lot 3. No live data, user records, network activity or real orders."""
import json
from copy import deepcopy
from dataclasses import replace

from base import Local
from basket import assess_basket
from common import Problem, strictly_json
from economics import Limits
from engine import outcome, parse_case, verify_report
from financing import budget
from sample import example_window
from test_p2 import DAY, UP, DOWN, QUIET, PaperCase, csv_file, eligible, invoke, scenario, write_json


class CommonCash(Local):
    def duo(self, capital, *, cash=1000, reserve=0, daily=120, committed=0):
        limits = Limits(cash, reserve, 500, 40, daily, 1, committed, 5)
        return [scenario(symbol, limits, capital) for symbol in ("A", "B")]

    def test_r09_all_views_use_same_net_cash_and_keep_both_reasons(self):
        for capital, cash, reserve, cap in ((150, 1000, 0, 150), (300, 225, 75, 150),
                                            (None, 210, 60, 150), (0, 1000, 0, 0), (200, 50, 90, 0)):
            inputs = self.duo(capital, cash=cash, reserve=reserve, daily=10)
            basket = assess_basket(inputs)
            self.assertEqual(basket["cash_limit"], cap)
            self.assertEqual(basket["cash_shortfall"], 200-cap)
            self.assertEqual(basket["reservation"]["cash_limit"], cap)
            self.assertEqual(basket["reservation"]["cash_shortfall"], 200.5-cap)
            for view in (basket, basket["reservation"], *basket["budget_stress"].values()):
                self.assertEqual(view["cash_limit"], cap)
                self.assertTrue({"basket_cash", "basket_daily_budget"}.issubset(view["blocks"]))
                self.assertEqual(len(view["blocks"]), len(set(view["blocks"])))
            for key, row in basket["budget_stress"].items():
                self.assertEqual(row["cash_shortfall"], (200 if key == "fx" else 200.5)-cap)
            self.assertEqual(assess_basket(inputs[::-1])["blocks"], basket["blocks"])

    def test_r09_stress_only_capital_shortfall_also_explains_historical_exclusion(self):
        for capital, short in ((100.25, 0), (100.2499999, .0000001), (100.1, .15)):
            raw = self.duo(capital)[0]
            p, _, day, at, levels = parse_case(raw)
            hist = budget(p, levels, day)
            line = p.assess(levels, day, at)
            self.assertEqual(hist["cash_limit"], capital)
            self.assertEqual(bool(short), "capital" in hist["blocks"])
            self.assertNotIn("base", hist["failed_stresses"])
            self.assertAlmostEqual(line["budget_stress"]["entry_slip"]["cash_shortfall"], short, places=9)
            if short:
                self.assertIn("capital", hist["failed_stresses"]["entry_slip"])
                self.assertEqual(line["state"], "BLOCK")

    def test_r09_external_excess_counted_once_and_stress_holds_not_rounded(self):
        basket = assess_basket(self.duo(200.4999999, daily=5, committed=7))
        self.assertAlmostEqual(basket["reservation"]["cash_shortfall"], 1e-7, places=9)
        self.assertIn("basket_cash", basket["blocks"])
        for row in (basket, *basket["budget_stress"].values()):
            self.assertAlmostEqual(row["daily_overshoot"], row["guard_loss"]+2, places=6)
        self.assertEqual(basket["budget_stress"]["round_trip_slip_fx"]["daily_overshoot"],
                         basket["reservation"]["daily_overshoot"])


class OneOpportunity(PaperCase):
    def draft(self, seed, *, day=DAY, **changes):
        w, p = example_window()
        basis = deepcopy(p.basis)
        for key in ("fx_entry", "fx_exit"):
            basis[key]["as_of"] = day
        p = replace(p, basis=basis, limits=replace(p.limits, max_fill_quantity=5), **changes)
        return outcome(replace(w, date=day), p, paths=100, validation=0, seed=seed, synthetic=True)

    def decline(self, doc):
        return self.record(doc, action="reject", notes=("--reason", "risk"))

    def replay(self, doc, bar=UP):
        path = csv_file(self.d/"after", [("10:15", bar)], doc["symbol"], synthetic="true")
        path.write_text(path.read_text().replace(DAY, doc["date"]))
        return invoke("replay-reject", "--journal", self.book, "--id", doc["id"],
                      "--bars", path, "--through", doc["date"]+"T10:20", "--record")

    def test_r10_two_seeds_one_observation_keep_both_replays_and_proof(self):
        a, b = self.draft(19), self.draft(20)
        first = self.decline(a)
        self.replay(a)
        second = self.decline(b)
        other = self.replay(b)
        self.assertNotEqual(a["id"], b["id"])
        self.assertFalse(self.replay(b)["changed"])
        self.assertEqual(second["opportunity"]["id"], first["opportunity"]["id"])
        self.assertEqual(second["opportunity"]["initial_id"], a["id"])
        self.assertEqual(second["opportunity"]["role"], "retrospective")
        self.assertFalse(other["counted"])
        self.assertIsNone(self.view()["balance"])
        self.assertEqual(self.view()["rejected"], [a["id"]])
        self.assertEqual(self.view()["variants"], [b["id"]])
        for doc in (a, b):
            item = self.view("--id", doc["id"])["entry"]
            self.assertAlmostEqual(item["counterfactual"]["result"]["net"], 1.31667, delta=1e-6)
        for cmd, opt, val in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            folder = self.d/cmd
            result = invoke(cmd, opt, val, "--journal", self.book, "--out", folder)
            self.assertEqual(result["counts"]["rejected"], 1)
            self.assertEqual(result["rejection_counts"]["favorable"], 1)
            self.assertEqual(result["coverage"]["EUR"]["ids"]["rejected"], [a["id"]])
            self.assertEqual(result["currencies"], {})
            row, = result["variants"]
            self.assertEqual((row["id"], row["counted"], row["booked"]), (b["id"], False, False))
            self.assertEqual(row["opportunity"]["initial_id"], a["id"])
            alert, = result["incidents"]
            self.assertEqual((alert["observed"], alert["denominator"], alert["status"]), (1, 1, "isolated"))
            self.assertEqual(alert["eligible_ids"], [a["id"]])
            html = next(folder.glob("*.html")).read_text(encoding="utf-8")
            self.assertIn("rétrospective", html)
            self.assertIn(b["id"], html)
        self.assertIn("rétrospective", invoke("coach", "--intent", "followup", "--journal",
                                             self.book, "--id", b["id"])["answer"])

    def test_r10_before_observation_do_not_pick_the_better_or_more_complete_result(self):
        a, b = self.draft(19), self.draft(100)
        self.decline(a)
        row = self.decline(b)
        self.assertEqual(row["opportunity"]["role"], "variant")
        self.replay(b)
        info = invoke("annual", "--year", "2025", "--journal", self.book)
        self.assertEqual(info["rejection_counts"]["unknown"], 1)
        self.assertEqual(info["rejection_counts"]["favorable"], 0)
        self.replay(a, DOWN)
        info = invoke("annual", "--year", "2025", "--journal", self.book)
        self.assertEqual(info["rejection_counts"]["unfavorable"], 1)
        self.assertEqual(info["variants"][0]["classification"], "favorable")

    def test_r10_real_second_day_is_independent_and_late_change_of_rule_is_a_note(self):
        a = self.draft(19)
        self.decline(a)
        self.replay(a)
        note = self.decline(self.draft(22, reward=2))
        self.assertEqual(note["opportunity"]["role"], "retrospective")
        later = self.draft(20, day="2025-03-04")
        self.decline(later)
        self.replay(later)
        result = invoke("weekly", "--week", "2025-W10", "--journal", self.book)
        self.assertEqual(result["counts"]["rejected"], 2)
        self.assertEqual(result["rejection_counts"]["favorable"], 2)
        self.assertEqual(len(result["variants"]), 1)
        item, = result["incidents"]
        self.assertEqual((item["observed"], item["status"]), (2, "repeated"))

    def test_r10_explicit_revision_before_observation_becomes_the_active_case(self):
        a, b = self.draft(19), self.draft(22)
        self.decline(a)
        self.record(b, "--replaces", a["id"], action="reject", notes=("--reason", "risk"))
        self.replay(b)
        state = self.view()
        self.assertEqual(state["revised"], [a["id"]])
        self.assertEqual(state["rejected"], [b["id"]])
        self.assertEqual(state["variants"], [])
        self.assertEqual(self.view("--id", b["id"])["entry"]["opportunity"]["initial_id"], b["id"])


class ExecutionScope(PaperCase):
    def compare(self, capacity, bar=UP):
        from test_p3 import fictional_rejection
        doc = fictional_rejection(capacity)
        self.record(doc, action="reject", notes=())
        path = write_json(self.d/"plan", doc)
        inputs = csv_file(self.d/"after", [("10:15", bar)], doc["symbol"], synthetic="true")
        args = ("--bars", inputs, "--through", DAY+"T10:20")
        check = invoke("check", "--report", path, *args)
        preview = invoke("replay-reject", "--journal", self.book, "--id", doc["id"], *args)
        self.assertIsNone(self.view()["balance"])
        return doc, check, preview

    def test_r11_unknown_capacity_only_prices_explicit_full_fill_scenario(self):
        from report import html_report
        doc, check, preview = self.compare(None)
        x = doc["execution"]
        self.assertEqual((x["assumed"], x["unconfirmed"], x["mean_net"]), (0, 60, None))
        self.assertEqual(x["volume_only"]["assumed"], 60)
        self.assertEqual(x["volume_only"]["basis"], "volume_only")
        self.assertEqual(x["basis"], "paper_supported")
        self.assertIn("fill_unknown", doc["cautions"])
        page = html_report(doc)
        self.assertIn("0 sorties papier étayées", page)
        self.assertIn("volume seul", page)
        self.assertEqual(preview["classification"], "unknown")
        for item in (check, preview["result"]):
            self.assertEqual((item["status"], item["fill_status"]), ("unfilled", "capacity_unknown"))
            self.assertIsNone(item["net"])
            self.assertFalse(item["assumed_fill"])
            self.assertEqual(item["touch"]["status"], "target")
            self.assertEqual(item["full_fill"]["net"], 1.31667)
            self.assertFalse(item["full_fill"]["booked"])
            self.assertEqual(item["full_fill"]["assumption"], "full_fill")

    def test_r11_sufficient_capacity_reconciles_check_and_replay(self):
        doc, check, preview = self.compare(5)
        self.assertEqual(doc["execution"]["assumed"], 60)
        self.assertEqual(doc["execution"]["mean_net"], doc["execution"]["volume_only"]["mean_net"])
        for item in (check, preview["result"]):
            self.assertEqual(item["fill_status"], "paper_supported")
            self.assertEqual(item["status"], "target")
            self.assertTrue(item["assumed_fill"])
            self.assertAlmostEqual(item["net"], 1.31667, delta=1e-6)
        self.assertFalse(preview["booked"])

    def test_r11_insufficient_capacity_and_zero_volume_are_never_confirmed(self):
        for cap, bar, expected in ((4, DOWN, "capacity_insufficient"), (5, (*UP[:4], 0), "exit_volume_zero")):
            _, check, preview = self.compare(cap, bar)
            for x in (check, preview["result"]):
                self.assertEqual(x["fill_status"], expected)
                self.assertIsNone(x["net"])
                self.assertFalse(x["assumed_fill"])
                self.assertIsNotNone(x["full_fill"]["net"])
            self.assertFalse(preview["result"]["settled"])

    def test_r11_reloading_a_report_cannot_promote_the_volume_only_hypothesis(self):
        from common import digest
        from test_p3 import fictional_rejection
        original = fictional_rejection(None)
        for field in ("capacity", "assumed", "volume_only", "basis"):
            doc = deepcopy(original)
            ex = doc["execution"]
            if field == "capacity":
                ex[field] = "sufficient"
            elif field == "basis":
                ex[field] = "volume_only"
            elif field == "assumed":
                ex.update(assumed=60, unconfirmed=0)
            else:
                ex["volume_only"]["counts"]["target"] += 1
            doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
            with self.assertRaises(Problem):
                verify_report(doc)

    def test_r11_unknown_capacity_label_visible_but_no_booked_net_in_review_or_coach(self):
        doc, _, _ = self.compare(None)
        args = ("--journal", self.book, "--id", doc["id"])
        invoke("replay-reject", *args, "--bars", self.d/"after", "--through", DAY+"T10:20", "--record")
        answer = invoke("coach", "--intent", "followup", *args)["answer"]
        out = self.d/"annual"
        report = invoke("annual", "--year", "2025", "--journal", self.book, "--out", out)
        row, = report["rejected"]
        self.assertEqual(row["classification"], "unknown")
        self.assertIsNone(row["net"])
        self.assertEqual(row["fill_status"], "capacity_unknown")
        self.assertEqual(row["full_fill"]["net"], 1.31667)
        self.assertEqual(report["currencies"], {})
        for text in (answer, (out/"annual.html").read_text(encoding="utf-8")):
            self.assertIn("capacité inconnue", text.lower())
            self.assertIn("hypothèse de remplissage intégral", text.lower())
            self.assertIn("+1,316670", text)


class AdministrativeHold(PaperCase):
    def setUp(self):
        super().setUp()
        self.a = eligible(quantity=5)
        self.key = self.a["id"]
        self.first = self.record(self.a)
        self.args = ("--journal", self.book, "--id", self.key)
        self.path = self.d/"proof.csv"
        self.unsupported = [("10:15", (*UP[:4], 0)), ("10:20", DOWN)]

    def track(self, bars, end="10:30"):
        return invoke("track", *self.args, "--bars", csv_file(self.path, bars), "--through", DAY+"T"+end)

    def archive(self, anchor):
        return invoke("close-unknown", *self.args, "--expect-head", anchor)

    def resolve(self, anchor, bars, *args, **kw):
        return invoke("resolve-unknown", *self.args, "--expect-head", anchor,
                      "--bars", csv_file(self.path, bars, **kw), *args)

    def test_r12_no_early_implicit_or_double_closure(self):
        early = self.track(self.unsupported, "10:25")
        self.assertAlmostEqual(early["result"]["without_target"]["net"], -44.970465)
        with self.assertRaises(Problem):
            self.archive(early["head"])
        with self.assertRaises(Problem):
            self.record(eligible("LATER", session="2025-03-04", quantity=2))
        end = self.track(self.unsupported)
        self.assertTrue(end["changed"])
        self.assertFalse(self.track(self.unsupported)["changed"])
        with self.assertRaises(Problem):
            self.archive(early["head"])
        closing = self.archive(end["head"])
        self.assertEqual(closing["status"], "unresolved")
        self.assertFalse(self.archive(end["head"])["changed"])
        self.assertEqual(closing["balance"]["count"], 1)
        self.assertEqual(closing["balance"]["available_cash"], early["balance"]["available_cash"])
        ledger = self.view("--id", self.key)
        self.assertEqual(ledger["unresolved"], [self.key])
        self.assertEqual(ledger["open"] + ledger["closed"], [])
        self.assertEqual(ledger["entry"]["administrative"]["head_before"], end["head"])
        self.assertIsNone(ledger["entry"]["result"]["net"])
        for attempt in (lambda: self.cancel(self.a), lambda: self.track(self.unsupported),
                        lambda: self.resolve(closing["head"], [("10:15", UP)]),
                        lambda: self.resolve(closing["head"], self.unsupported + [("10:25", DOWN)])):
            with self.assertRaises(Problem):
                attempt()
        self.assertEqual(self.view()["head"], closing["head"])

    def test_r12_only_the_unencumbered_part_survives_across_days(self):
        closing = self.archive(self.track(self.unsupported)["head"])
        old = self.a["funding"]
        b = eligible("LARGE", session="2025-03-04", quantity=5)
        card = invoke("card", "--report", write_json(self.d/"b", b), "--journal", self.book)
        self.assertEqual(card["state"], "BLOCK")
        self.assertTrue({"basket_cash", "basket_daily_budget"} <= set(card["blocks"]))
        self.assertAlmostEqual(card["projection"]["cash_shortfall"], old["held_cash"]*2 - 800, places=6)
        self.assertAlmostEqual(card["projection"]["daily_overshoot"], old["held_loss"]*2 - 56, places=6)
        with self.assertRaises(Problem):
            self.record(b)
        self.assertEqual(self.view()["head"], closing["head"])
        small = eligible("SMALL", session="2025-03-04", quantity=2)
        bal = self.record(small)["balance"]
        self.assertEqual((bal["count"], bal["locked_count"]), (2, 1))
        self.assertEqual((bal["locked_cash"], bal["locked_loss"]), (old["held_cash"], old["held_loss"]))
        self.assertAlmostEqual(bal["available_cash"], 800 - old["held_cash"] - small["funding"]["held_cash"])
        self.assertAlmostEqual(bal["available_loss"], 56 - old["held_loss"] - small["funding"]["held_loss"])
        self.cancel(small)
        self.assertEqual(self.view()["balance"]["held_cash"], old["held_cash"])
        answer = invoke("coach", "--intent", "followup", *self.args)
        self.assertEqual(answer["state"], "UNRESOLVED")
        self.assertIn("réserv", answer["answer"])

    def test_r12_both_reports_isolate_unknown_from_money_and_later_period_counts(self):
        self.archive(self.track(self.unsupported)["head"])
        for command, option, key in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            out = self.d/command
            report = invoke(command, option, key, "--journal", self.book, "--out", out)
            self.assertEqual((report["counts"]["unresolved"], report["counts"]["total"]), (1, 1))
            self.assertEqual(report["currencies"], {})
            row, = report["unresolved"]
            self.assertIsNone(row["net"])
            self.assertFalse(row["booked"])
            self.assertAlmostEqual(row["plan_risk"]["held_cash"], 463.433757, places=6)
            self.assertEqual(report["carried"], [])
            html = (out/(command+".html")).read_text(encoding="utf-8")
            self.assertIn("Indéterminé", html)
            self.assertIn("463,433757", html)
        later = invoke("weekly", "--week", "2025-W11", "--journal", self.book)
        self.assertEqual(later["counts"]["total"], 0)
        self.assertEqual([x["id"] for x in later["carried"]], [self.key])

    def test_r12_only_a_missing_primary_observation_can_be_completed_once(self):
        missing = self.track([("10:15", QUIET)])
        self.assertEqual(missing["result"]["status"], "suspended")
        old = self.archive(missing["head"])["head"]
        for bars, kw in (([("10:20", UP)], {"unit": "EUR"}), ([("10:20", UP)], {"synthetic": "true"}),
                         ([("10:25", DOWN)], {}), ([("10:15", UP)], {}), ([("10:20", (*UP[:4], 0))], {})):
            with self.assertRaises(Problem):
                self.resolve(old, bars, **kw)
        self.assertEqual(self.view()["head"], old)
        new = self.resolve(old, [("10:20", UP)])
        self.assertEqual(new["status"], "closed")
        self.assertAlmostEqual(new["result"]["net"], 7.210935, places=6)
        self.assertEqual(new["balance"]["held_cash"], 0)
        self.assertEqual(new["balance"]["available_cash"], 800)
        self.assertFalse(self.resolve(old, [("10:20", UP)])["changed"])
        with self.assertRaises(Problem):
            self.resolve(new["head"], [("10:20", DOWN)])
        snap = self.view("--id", self.key)
        self.assertEqual(snap["events"], 4)
        self.assertEqual(snap["unresolved"], [])
        self.assertEqual(snap["entry"]["administrative"]["result"], missing["result"])
        self.assertEqual(snap["entry"]["resolution"]["head_before"], old)
        self.assertEqual(snap["entry"]["through"], DAY+"T10:25")
        self.assertEqual(set(snap["entry"]["bars"]), {"10:15", "10:20"})
        for cmd, opt, label in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            report = invoke(cmd, opt, label, "--journal", self.book)
            self.assertEqual(report["counts"]["unresolved"], 0)
            self.assertEqual(report["counts"]["closed"], 1)
            self.assertAlmostEqual(report["currencies"]["EUR"]["net"], new["result"]["net"])
            self.assertEqual(report["closed"][0]["resolution"]["stamp"], new["head"])

    def test_r12_late_loss_does_not_inflate_todays_cash_or_rewind_clock(self):
        old = self.archive(self.track([])["head"])["head"]
        b = eligible("SMALL", session="2025-03-10", quantity=2)
        current = self.record(b)
        with self.assertRaises(Problem):
            self.resolve(old, [("10:15", DOWN)])
        closed = self.resolve(current["head"], [("10:15", DOWN)])
        loss = -closed["result"]["net"]
        bal = closed["balance"]
        self.assertEqual(bal["date"], b["date"])
        self.assertEqual(bal["prior_loss"], loss)
        self.assertAlmostEqual(bal["available_cash"], 800 - loss - b["funding"]["held_cash"])
        self.assertEqual(bal["realized_loss"], 0)
        self.assertEqual(self.view("--id", self.key)["session_balance"]["realized_loss"], loss)
        previous = invoke("weekly", "--week", "2025-W10", "--journal", self.book)
        now = invoke("weekly", "--week", "2025-W11", "--journal", self.book)
        self.assertEqual(previous["currencies"]["EUR"]["net"], -loss)
        self.assertEqual(now["currencies"], {})
        self.assertEqual(now["carried"], [])
        with self.assertRaises(Problem):
            self.record(eligible("PAST", session="2025-03-04", quantity=1))

    def test_r12_resolving_on_day_three_preserves_the_unavailable_day_two_balance(self):
        self.archive(self.track([])["head"])
        day = "2025-03-04"
        b = eligible("OTHER", session=day, quantity=2, cash=760, daily_remaining=70)
        self.record(b)
        path = csv_file(self.d/"two.csv", [("10:15", UP)], b["symbol"])
        path.write_text(path.read_text().replace(DAY, day))
        second = invoke("track", "--journal", self.book, "--id", b["id"], "--bars", path,
                        "--through", day+"T10:20")
        self.assertEqual(second["balance"]["locked_count"], 1)
        third = self.record(eligible("LAST", session="2025-03-05", quantity=1))
        completed = self.resolve(third["head"], [("10:15", DOWN)])
        self.assertEqual(completed["balance"]["locked_count"], 0)
        self.assertEqual(self.view("--id", b["id"])["session_balance"], second["balance"])
        for cmd, opt, label in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            view = invoke(cmd, opt, label, "--journal", self.book)
            days = view["currencies"]["EUR"]["dates"]
            self.assertEqual(days[DAY]["daily_risk"]["held_loss"], 0)
            risk = days[day]["daily_risk"]
            self.assertEqual(risk["held_loss"], self.a["funding"]["held_loss"])
            self.assertEqual(risk["available_loss"], second["balance"]["available_loss"])
            self.assertEqual(risk["carried_ids"], [self.key])
            self.assertEqual(view["counts"]["total"], 3)
            self.assertAlmostEqual(view["currencies"]["EUR"]["net"],
                                   second["result"]["net"]+completed["result"]["net"])

    def test_r12_concurrent_proofs_release_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from tracking import resolve_unknown

        anchor = self.archive(self.track([])["head"])["head"]
        path = csv_file(self.path, [("10:15", DOWN)])
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(resolve_unknown, self.book, self.key, anchor, path) for _ in range(2)]
            receipts = [call.result() for call in calls]
        self.assertEqual(sorted(x["changed"] for x in receipts), [False, True])
        self.assertEqual(receipts[0]["head"], receipts[1]["head"])
        view = self.view()
        self.assertEqual((view["events"], view["closed"]), (4, [self.key]))
        self.assertAlmostEqual(view["balance"]["available_cash"], 800+receipts[0]["result"]["net"])
        self.assertEqual(view["balance"]["held_cash"], 0)
        with self.assertRaises(Problem):
            self.archive(view["head"])

    def test_r12_session_with_pending_position_cannot_reserve_the_same_symbol_again(self):
        self.archive(self.track(self.unsupported)["head"])
        same = eligible(session="2025-03-04", quantity=1)
        card = invoke("card", "--report", write_json(self.d/"same", same), "--journal", self.book)
        self.assertIn("already_open", card["blocks"])
        with self.assertRaises(Problem):
            self.record(same)
        self.assertEqual(self.view()["balance"]["locked_count"], 1)


class SessionGate(Local):
    def plan(self, **kw):
        raw = scenario(limits=Limits(1000, 0, 500, 40, 120, 1, 0, 5))
        raw["profile"].update(until="10:45")
        raw["profile"]["market"].update(kw)
        return raw

    def routes(self, raw):
        a = write_json(self.d/"plan", raw)
        b = write_json(self.d/"second", {**raw, "symbol": "SECOND"})
        cost = invoke("cost", "--plan", a)["cases"][0]
        card = invoke("card", "--plan", a)
        coach = invoke("coach", "--plan", a)
        basket = invoke("basket", "--plans", a, b)
        return cost, card, coach, basket

    def verify_closed(self, raw, code, phrase):
        with self.assertRaises(Problem):
            parse_case(raw)
        cost, card, coach, basket = self.routes(raw)
        for item in (cost, card, coach, basket, *basket["cases"]):
            self.assertEqual(item["state"], "BLOCK")
            self.assertIn(code, item["blocks"])
        self.assertIn(code, basket["base_blocks"])
        self.assertEqual(cost["session"]["status"], "outside_session")
        self.assertEqual(cost["session"]["reason"], code)
        self.assertEqual(cost["target_net"], 2)
        for label in (card["verdict"], coach["answer"], basket["notice"], cost["session"]["notice"]):
            self.assertIn("hors séance", label.lower())
            self.assertIn(phrase, label.lower())

    def test_r13_closed_day_excluded_weekday_and_early_close_in_all_four_routes(self):
        raw = self.plan()
        raw["profile"]["market"]["calendar"]["closed"] = [DAY]
        self.verify_closed(raw, "market_closed", "fermé")
        raw = self.plan()
        raw["profile"]["market"]["calendar"]["weekdays"] = [1, 2, 3, 4, 5]
        self.verify_closed(raw, "weekday_closed", "semaine")
        self.verify_closed(self.plan(early={DAY: "10:40"}), "early_close", "anticipée")
        for item in self.routes(self.plan(early={DAY: "10:45"})):
            self.assertEqual(item["state"], "REVIEW")

    def test_r13_break_close_allowed_as_exit_only_and_invalid_grid_still_rejected(self):
        raw = self.plan(hours=[["09:30", "10:20"], ["10:35", "16:00"]])
        for at in ("10:20", "10:25", "10:35"):
            self.verify_closed({**raw, "at": at}, "session_break", "pause")
        self.verify_closed({**raw, "at": "09:25"}, "off_session", "plage")
        for end in ("10:25", "10:35"):
            draft = deepcopy(raw)
            draft["profile"]["until"] = end
            self.verify_closed(draft, "session_break", "pause")
        raw["profile"]["until"] = "10:20"
        self.assertEqual(self.routes(raw)[0]["session"]["status"], "within_hours")
        for at in ("10:12", "10:22", "09:63", "10:20"):
            with self.assertRaises(Problem):
                self.routes({**raw, "at": at})

    def test_r13_weekend_override_and_calendar_with_no_usable_knowledge(self):
        raw = self.plan()
        raw["date"] = "2025-03-02"
        cal = raw["profile"]["market"]["calendar"]
        cal.update(as_of=raw["date"], weekdays=[6])
        parse_case(raw)
        for item in self.routes(raw):
            self.assertEqual(item["state"], "REVIEW")
        cal.update(weekdays=[0, 1, 2, 3, 4])
        self.verify_closed(raw, "weekday_closed", "semaine")
        cal.update(as_of=DAY, closed=[raw["date"]])
        for calendar in (cal, {**cal, "as_of": "2025-02-20", "through": "2025-02-28", "closed": []}, None):
            raw["profile"]["market"]["calendar"] = calendar
            cost, card, coach, basket = self.routes(raw)
            self.assertEqual(cost["session"]["status"], "unverified")
            for row in (cost, card, coach, *basket["cases"]):
                self.assertIn("calendar_unknown", row["cautions"])
                self.assertNotIn("market_closed", row["blocks"])

    def test_r13_a_single_closed_market_blocks_the_whole_basket_and_keeps_cost_reasons(self):
        a, b = self.plan(), self.plan()
        b["symbol"] = "SECOND"
        b["profile"]["market"]["calendar"]["closed"] = [DAY]
        for x in (a, b):
            x["profile"]["capital_base"] = 150
        basket = assess_basket([a, b])
        self.assertEqual(basket["cases"][0]["state"], "REVIEW")
        self.assertTrue({"basket_cash", "market_closed"} <= set(basket["blocks"]))
        self.assertEqual(basket["reservation"]["cash_shortfall"], 50.5)
        self.assertIn("SECOND", basket["notice"])

    def test_r13_reloading_cannot_replace_the_session_evidence_or_hide_a_closure(self):
        from common import digest
        doc = eligible()
        verify_report(doc)
        for changes in ({"reason": "early_close"}, {"status": "outside_session"},
                        {"status": "unverified"}, {"source": "SYNTHETIC"}, {"as_of": "2025-03-04"}):
            edited = deepcopy(doc)
            edited["sizing"]["session"].update(changes)
            edited.pop("id")
            edited["id"] = digest(edited)
            with self.assertRaises(Problem):
                verify_report(edited)
