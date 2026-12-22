"""Private journal learning and exports. Generated inputs and temporary test ledgers only."""

from base import Local

import json
from dataclasses import replace
from unittest.mock import patch

from common import Problem, strictly_json
from engine import outcome
from sample import example_window
from test_p2 import DAY, DOWN, QUIET, UP, PaperCase, csv_file, eligible, invoke


def fictional_rejection(capacity=5):
    window, profile = example_window()
    profile = replace(profile, limits=replace(profile.limits, max_fill_quantity=capacity))
    return outcome(window, profile, synthetic=True, paths=100, validation=0)


class Rejections(PaperCase):
    def play(self, doc, rows, end="10:20", *, save=False, origin=None):
        mark = origin if origin is not None else str(doc["synthetic"]).lower()
        path = csv_file(self.d / "after.csv", rows, symbol=doc["symbol"], synthetic=mark)
        return invoke("replay-reject", "--journal", self.book, "--id", doc["id"], "--bars", path,
                      "--through", DAY + "T" + end, *(["--record"] if save else []))

    def test_explicit_preview_never_registers_a_favorable_budget_breach(self):
        doc = fictional_rejection()
        self.record(doc, action="reject", notes=("--reason", "risk"))
        before = self.view()
        data = self.play(doc, [("10:15", UP)])
        self.assertFalse(data["changed"])
        self.assertEqual(self.view(), before)
        self.assertEqual(data["category"], "rule")
        self.assertTrue(data["budget_breach"])
        self.assertEqual(data["original_state"], "BLOCK")
        self.assertEqual(data["classification"], "favorable")
        self.assertTrue(data["synthetic"])
        self.assertFalse(data["booked"])
        self.assertAlmostEqual(data["result"]["net"], 1.31667, delta=1e-6)
        self.assertIsNone(data["result"]["hypothesis_confirmed"])
        self.assertIn("gap_budget", data["blocks"])

    def test_opposite_rejections_stay_separate_and_idempotent(self):
        a, b = fictional_rejection(), eligible("DECLINED")
        held = eligible("HELD")
        self.record(held)
        self.record(a, action="reject", notes=("--reason", "risk"))
        self.record(b, action="reject", notes=("--reason", "user_declined"))
        before = self.view()
        up = self.play(a, [("10:15", UP)], save=True)
        down = self.play(b, [("10:15", DOWN)], save=True)
        self.assertTrue(up["changed"])
        self.assertTrue(down["changed"])
        # HELD + DECLINED exceed both budgets even though the recorded reason is user_declined.
        self.assertEqual((down["category"], down["classification"]), ("rule", "unfavorable"))
        self.assertEqual(down["reason"], "user_declined")
        self.assertEqual(down["blocks"], ["basket_cash", "basket_daily_budget"])
        self.assertTrue(down["budget_breach"])
        self.assertEqual(down["result"]["cause"], "gap")
        self.assertEqual(down["result"]["price"], 92)
        self.assertFalse(self.play(b, [("10:15", DOWN)], save=True)["changed"])
        after = self.view("--id", a["id"])
        self.assertEqual(after["balance"], before["balance"])
        self.assertEqual(after["open"], [held["id"]])
        self.assertEqual(after["closed"], [])
        self.assertEqual(after["rejected"], [a["id"], b["id"]])
        self.assertIsNone(after["entry"]["result"])
        self.assertEqual(after["entry"]["counterfactual"]["result"], up["result"])
        self.assertEqual(after["events"], before["events"] + 2)
        with self.assertRaises(Problem):
            self.play(b, [("10:15", UP)], save=True)
        with self.assertRaises(Problem):
            self.play(held, [("10:15", UP)], save=True)

    def test_missing_or_unfilled_stays_unknown_with_same_cutoff_and_units(self):
        a = fictional_rejection()
        self.record(a, action="reject", notes=())
        with self.assertRaises(Problem):
            self.play(a, [("10:15", UP)], origin="false", save=True)
        early = self.play(a, [("10:15", UP)], "10:19", save=True)
        self.assertEqual(early["classification"], "unknown")
        self.assertFalse(early["changed"])
        gap = self.play(a, [("10:20", DOWN)], "10:25", save=True)
        self.assertIsNone(gap["result"]["net"])
        self.assertEqual(gap["result"]["status"], "suspended")
        missing = self.play(a, [("10:15", (*UP[:4], 0)), ("10:20", DOWN)], "10:25", save=True)
        self.assertEqual(missing["result"]["status"], "unfilled")
        self.assertEqual(missing["result"]["without_target"]["status"], "stop")
        self.assertEqual(missing["classification"], "unknown")
        self.assertIsNone(missing["result"]["net"])
        self.assertIsNone(self.view()["balance"])

    def test_unknown_capacity_never_generates_a_definite_gain(self):
        a = fictional_rejection(None)
        self.record(a, action="reject", notes=())
        case = self.play(a, [("10:15", UP)])
        self.assertEqual(case["classification"], "unknown")
        self.assertIsNone(case["result"]["net"])

    def test_frozen_plan_cannot_be_revised_after_replay(self):
        a = eligible()
        self.record(a, action="reject", notes=())
        first = self.play(a, [("10:15", QUIET)], save=True)
        self.assertEqual(first["classification"], "unknown")
        with self.assertRaises(Problem):
            self.record(eligible(seed=20), "--replaces", a["id"])
        follow = self.play(a, [("10:20", UP)], "10:25", save=True)
        self.assertEqual(follow["result"]["bar_end"], "10:25")
        self.assertEqual(follow["classification"], "favorable")
        self.assertIsNone(self.view()["balance"])


WEEK = "2025-W10"


def exercise():
    from review_sample import entries
    return entries()


def weekly(entries=None, week=WEEK):
    from review import summarize_period
    return summarize_period(exercise() if entries is None else entries, "weekly", week, demo=True)


class Weekly(PaperCase):
    def test_t13_two_closures_two_rejections_and_one_open(self):
        with patch("sqlite3.connect", side_effect=AssertionError):
            data = invoke("weekly", "--demo", "--week", WEEK)
        self.assertEqual(data["period"]["start"], DAY)
        self.assertEqual(data["period"]["end"], "2025-03-09")
        self.assertTrue(data["demo"] and data["paper_only"] and data["fictional"])
        self.assertEqual(data["counts"]["closed"], 2)
        self.assertEqual(data["counts"]["open"], 1)
        self.assertEqual(data["counts"]["rejected"], 2)
        self.assertIsNone(data["open"][0]["net"])
        eur = data["currencies"]["EUR"]
        self.assertEqual([x["net"] for x in data["closed"]], [9, -11])
        self.assertEqual((eur["gross"], eur["cost"], eur["net"]), (0, 2, -2))
        self.assertEqual((eur["wins"], eur["losses"], eur["flat"], eur["win_rate"]), (1, 1, 0, .5))
        self.assertEqual((eur["average_win"], eur["average_loss"]), (9, -11))
        self.assertEqual(eur["charges"], dict(commission=2, slippage=0, tax=0, spread=0, fx=0))
        self.assertEqual(set(eur["ids"]), {x["id"] for x in data["closed"]})
        self.assertEqual(sorted(x["net"] for x in data["rejected"]), [-7, 12])
        self.assertEqual({x["category"] for x in data["rejected"]}, {"rule", "voluntary"})
        self.assertTrue(all(not x["booked"] for x in data["rejected"]))
        self.assertFalse(set(eur["ids"]) & {x["id"] for x in data["rejected"]})
        self.assertEqual(data["rejection_counts"]["favorable"], 1)
        self.assertEqual(data["rejection_counts"]["unfavorable"], 1)
        self.assertFalse(any(self.d.iterdir()))

    def test_no_double_count_real_durations_and_cashflows(self):
        data = weekly()
        passive = data["currencies"]["EUR"]["passive"]
        self.assertEqual(passive["peak_capital"], 201)
        self.assertEqual(passive["capital_minutes"], 1507.5)
        self.assertEqual(passive["cash_net"], 0)
        self.assertAlmostEqual(passive["net_interest"], 1507.5 * .02 / 525600, places=14)
        day = passive["days"][0]
        self.assertEqual(day["rate"]["source"], "SYNTHETIC")
        self.assertEqual(day["rate"]["as_of"], DAY)
        self.assertEqual([x["capital"] for x in day["segments"]], [201, 100.5])
        self.assertEqual([x["minutes"] for x in day["segments"]], [5, 5])
        self.assertEqual(len(day["flows"]), 4)
        self.assertAlmostEqual(sum(x["amount"] for x in day["flows"]), -2)
        self.assertEqual(sorted(x["at"] for x in day["flows"]),
                         [DAY + "T" + t for t in ("10:15", "10:15", "10:20", "10:25")])

    def test_timed_reuse_does_not_double_count_capital_or_fixed_fee(self):
        rows = exercise()[:2]
        rows[1]["plan"]["at"] = "10:20"
        for e in rows:
            e["plan"]["sizing"]["passive"]["savings"].update(fees_base=.1, tax_pct=15)
        result = weekly(rows)["currencies"]["EUR"]["passive"]
        self.assertEqual(result["peak_capital"], 100.5)
        self.assertEqual(result["capital_minutes"], 1005)
        self.assertAlmostEqual(result["net_interest"], 1005 * .02 / 525600 * .85 - .1, places=14)
        self.assertEqual(result["days"][0]["fees_base"], .1)

    def test_incomplete_and_inconsistent_passive_data_are_explicit(self):
        for mutation in ({"as_of": "2025-03-04"}, {"currency": "USD"}, {"annual_pct": 5},
                         {"source": None}, {"valid_until": "2025-02-28"}, {"tax_pct": None}):
            entries = exercise()
            entries[0]["plan"]["sizing"]["passive"]["savings"].update(mutation)
            result = weekly(entries)["currencies"]["EUR"]
            self.assertEqual(result["net"], -2)
            self.assertIsNone(result["passive"]["net_interest"])
            self.assertTrue(result["passive"]["days"][0]["issues"])
            self.assertEqual(result["passive"]["cash_net"], 0)
        rows = exercise()[:2]
        for e in rows:
            e["plan"]["sizing"]["passive"]["savings"]["accrual"] = "next_day"
        self.assertEqual(weekly(rows)["currencies"]["EUR"]["passive"]["net_interest"], 0)

    def test_no_realization_means_unknown_not_zero(self):
        rows = exercise()[2:]
        out = weekly(rows)
        self.assertEqual(out["currencies"], {})
        self.assertEqual(out["counts"]["closed"], 0)
        self.assertEqual(out["counts"]["open"], 1)
        self.assertEqual(out["counts"]["rejected"], 2)
        self.assertEqual(weekly([])["counts"]["total"], 0)

    def test_missing_conversion_is_reported_without_contaminating_totals(self):
        rows = exercise()
        rows[1]["result"]["reconciliation"]["rate"]["per_base"] = None
        result = weekly(rows)
        self.assertEqual(result["counts"]["unpriced"], 1)
        self.assertEqual(result["unpriced"][0]["reason"], "conversion_missing")
        self.assertIsNone(result["unpriced"][0]["net"])
        self.assertEqual(result["currencies"]["EUR"]["net"], 9)
        self.assertEqual(result["currencies"]["EUR"]["win_rate"], 1)

    def test_invalid_week_and_duplicate_ids_fail_closed(self):
        for week in ("2025-W00", "2025-W53", "2025-03", "2025-W1", "2025-W101", "2025-W10 "):
            with self.assertRaises(Problem):
                invoke("weekly", "--demo", "--week", week)
        rows = exercise()
        with self.assertRaises(Problem):
            weekly(rows + rows[:1])
        self.assertEqual(weekly(week="2025-W09")["counts"]["total"], 0)

    def test_ledger_reports_are_read_only_and_tied_to_a_head(self):
        a, b = eligible("FIRST"), fictional_rejection()
        self.record(a)
        self.record(b, action="reject", notes=())
        path = csv_file(self.d / "t", [("10:15", UP)], "FIRST")
        result = invoke("track", "--id", a["id"], "--journal", self.book, "--bars", path, "--through", DAY+"T10:20")
        raw = (self.book / "paper.sqlite3").read_bytes()
        data = invoke("weekly", "--week", WEEK, "--journal", self.book, "--expect-head", result["head"])
        self.assertEqual(data["head"], result["head"])
        self.assertFalse(data["demo"])
        self.assertEqual(data["counts"]["closed"], 1)
        self.assertEqual(data["rejection_counts"]["unknown"], 1)
        self.assertEqual(data["currencies"]["EUR"]["net"], result["result"]["net"])
        self.assertEqual((self.book / "paper.sqlite3").read_bytes(), raw)
        with self.assertRaises(Problem):
            invoke("weekly", "--week", WEEK, "--journal", self.book, "--expect-head", "0"*64)


def sample_exit(tag, mode, price, cause=None, *, turn="10:20", rule="respected"):
    from common import digest
    from reconcile import settlement

    entry = exercise()[0]
    entry["id"] = entry["plan"]["id"] = digest(["check", tag])
    entry["plan"]["symbol"] = entry["symbol"] = "CASE-" + tag
    plan = entry["plan"]
    if mode == "time":
        turn = plan["until"]
    obs = dict(status=mode, cause=cause or mode, price=price, assumed_fill=True, priced=True,
               bar_start={"10:20": "10:15", "10:25": "10:20", "10:30": "10:25"}[turn], bar_end=turn)
    entry["result"] = settlement(plan, obs, entry["hypothesis"])
    entry["result"]["rule_status"] = rule
    entry["through"] = DAY + "T" + turn
    return entry


def issues(data, name):
    return [x for x in data["incidents"] if x["rule"] == name]


class Lessons(Local):
    def test_planned_losses_are_not_rule_violations(self):
        rows = [sample_exit(tag, "stop", 90) for tag in ("A", "B")]
        self.assertEqual(weekly(rows)["incidents"], [])

    def test_gap_is_evidence_with_denominator_and_unknowns_not_blame(self):
        first = sample_exit("A", "stop", 88, "gap")
        rows = [first, exercise()[1], exercise()[-1]]
        single = issues(weekly(rows), "gap_stop")[0]
        self.assertEqual(single["status"], "isolated")
        self.assertEqual(single["kind"], "market")
        self.assertEqual(single["observed"], 1)
        self.assertEqual(single["denominator"], 2)
        self.assertEqual(single["missing_ids"], [rows[2]["id"]])
        self.assertEqual(single["effect"], -2)
        second = sample_exit("B", "stop", 80, "gap")
        rows.append(second)
        repeated = issues(weekly(rows), "gap_stop")[0]
        self.assertEqual(repeated["status"], "repeated")
        self.assertEqual(repeated["denominator"], 3)
        self.assertEqual(repeated["observed"], 2)
        self.assertEqual(repeated["effect"], -12)
        self.assertEqual({x["id"] for x in repeated["evidence"]}, {first["id"], second["id"]})
        self.assertTrue(repeated["next_check"])
        self.assertEqual(issues(weekly(rows), "rule_violation"), [])

    def test_many_reasons_for_a_single_refusal_count_once(self):
        data = weekly()
        case = data["rejected"][0]
        self.assertGreater(len(case["blocks"]), 1)
        reason = issues(data, "refused_budget")[0]
        self.assertEqual(reason["status"], "isolated")
        self.assertEqual((reason["observed"], reason["denominator"]), (1, 2))
        self.assertEqual(reason["evidence"][0]["id"], case["id"])
        self.assertIsNone(reason["effect"])
        self.assertEqual(data["currencies"]["EUR"]["net"], -2)

    def test_fee_drag_and_neutral_outcome_stay_distinct(self):
        rows = [sample_exit("A", "time", 100.25), sample_exit("B", "time", 101), exercise()[0]]
        data = weekly(rows)
        x = issues(data, "cost_flip")[0]
        self.assertEqual((x["observed"], x["denominator"], x["effect"]), (2, 3, -2))
        self.assertEqual(data["currencies"]["EUR"]["flat"], 1)
        self.assertEqual(data["currencies"]["EUR"]["win_rate"], 1/3)
        self.assertEqual(data["currencies"]["EUR"]["net"], 8.25)
        self.assertFalse(issues(data, "rule_violation"))

    def test_context_versions_never_pool_unrelated_incidents(self):
        rows = [sample_exit(tag, "stop", 88, "gap") for tag in ("A", "B")]
        rows[1]["plan"]["version"] = "trade-replay/0.4.0"
        result = weekly(rows)
        self.assertEqual(len(issues(result, "gap_stop")), 2)
        self.assertTrue(all(x["status"] == "isolated" for x in result["incidents"]))

    def test_rule_violations_and_risk_overrun_have_different_evidence(self):
        rows = [sample_exit("A", "stop", 65, "gap"), sample_exit("B", "time", 102, rule="violated")]
        report = weekly(rows)
        risk = issues(report, "risk_overrun")[0]
        rule = issues(report, "rule_violation")[0]
        self.assertEqual(risk["effect"], 6)
        self.assertEqual(risk["kind"], "budget")
        self.assertEqual(risk["evidence"][0]["id"], rows[0]["id"])
        self.assertIsNone(rule["effect"])
        self.assertEqual(rule["evidence"][0]["id"], rows[1]["id"])
        self.assertEqual(report["currencies"]["EUR"]["overrun_count"], 1)

    def test_pending_and_missing_avoid_a_false_denominator(self):
        rows = exercise()
        rows[-1]["result"] = dict(status="suspended", next_bar="10:20", net=None, settled=False)
        out = weekly(rows)
        gap = issues(out, "missing_bar")[0]
        self.assertEqual(gap["evidence"][0]["id"], rows[-1]["id"])
        self.assertEqual(gap["denominator"], 3)
        self.assertIsNone(gap["effect"])
        self.assertEqual(gap["status"], "isolated")
        self.assertEqual(out["counts"]["open"], 1)


def dated_example(tag, day, *, base="EUR", version=None):
    entry = sample_exit(tag, "target", 110)
    plan = entry["plan"]
    plan["date"] = day
    entry["through"] = day + "T10:20"
    plan["costs"].update(base=base, quote=base)
    if version:
        plan["version"] = version
    plan["sizing"]["passive"]["savings"].update(currency=base, as_of=day, valid_until=day)
    for k in ("fx_entry", "fx_exit"):
        plan["sizing"]["basis"][k]["as_of"] = day
    entry["result"]["reconciliation"]["rate"]["as_of"] = day
    entry["time_utc"] = "2026-07-14T20:00:00+00:00"
    return entry


class Annual(PaperCase):
    def test_calendar_boundaries_market_close_not_machine_record_time(self):
        from review import summarize_period

        rows = [dated_example(str(i), d) for i, d in enumerate(
            ("2024-12-31", "2025-01-01", "2025-12-31", "2026-01-01"))]
        out = summarize_period(rows, "annual", "2025", demo=True)
        self.assertEqual((out["period"]["start"], out["period"]["end"]), ("2025-01-01", "2025-12-31"))
        self.assertEqual([x["id"] for x in out["closed"]], [rows[1]["id"], rows[2]["id"]])
        self.assertEqual(out["currencies"]["EUR"]["net"], 18)
        self.assertEqual(list(out["currencies"]["EUR"]["dates"]), ["2025-01-01", "2025-12-31"])
        self.assertEqual(weekly(rows, "2025-W01")["counts"]["closed"], 2)

    def test_no_pooling_by_currency_and_by_rule_version(self):
        from review import summarize_period

        rows = [dated_example("A", "2025-02-01"), dated_example("B", "2025-02-02", version="trade-replay/0.4.0"),
                dated_example("C", "2025-02-03", base="USD")]
        out = summarize_period(rows, "annual", "2025", demo=True)
        self.assertEqual(set(out["currencies"]), {"EUR", "USD"})
        self.assertNotIn("net", out)
        eur, usd = out["currencies"]["EUR"], out["currencies"]["USD"]
        self.assertEqual((eur["net"], usd["net"]), (18, 9))
        self.assertEqual(len(eur["rules"]), 2)
        for group in (eur, usd):
            for key in ("dates", "rules"):
                self.assertEqual(sum(r["net"] for r in group[key].values()), group["net"])
                self.assertEqual(sum(r["cost"] for r in group[key].values()), group["cost"])
                self.assertEqual({i for r in group[key].values() for i in r["ids"]}, set(group["ids"]))

    def test_explicit_private_export_fiction_notice_and_no_overwrite(self):
        for command, option, window in (("annual", "--year", "2025"), ("weekly", "--week", WEEK)):
            out = self.d / command
            args = [command, "--demo", option, window]
            report = invoke(*args)
            self.assertFalse(out.exists())
            self.assertEqual(report, invoke(*args, "--out", out))
            self.assertEqual(strictly_json(out / (command+".json")), report)
            self.assertTrue(report["private"] and report["fictional"])
            self.assertFalse(report["tax_return"] or report["personal_tax_modelled"])
            self.assertNotIn("sqlite", json.dumps(report).lower())
            html = (out / (command+".html")).read_text(encoding="utf-8")
            for word in ("fictif", "privé", "ne constitue pas une déclaration fiscale",
                         "fiscalité personnelle", "−2,00", "+12,00", "−7,00", "50,00",
                         "SYNTHETIC", "Coûts", "Cours", "Refus", "Ouvert", "Règle", "Brut",
                         "Taxe", "Glissement", "Épargne", "2025-03-03", "EUR", "default-src 'none'"):
                self.assertIn(word.lower(), html.lower())
            for key in ("closed", "open", "rejected"):
                for entry in report[key]:
                    self.assertIn(entry["id"], html)
            self.assertNotIn("<script", html)
            self.assertNotIn("<iframe", html)
            with self.assertRaises(Problem):
                invoke(*args, "--out", out)
            self.assertEqual((out/(command+".html")).read_text(encoding="utf-8"), html)

    def test_journal_tax_and_fee_ledger_reconciles_every_cent(self):
        doc = eligible("TEST")
        self.record(doc)
        path = csv_file(self.d / "t", [("10:15", UP)], "TEST")
        x = invoke("track", "--id", doc["id"], "--journal", self.book, "--bars", path, "--through", DAY+"T10:20")
        out = self.d / "bilan"
        data = invoke("annual", "--journal", self.book, "--year", "2025", "--out", out)
        eur = data["currencies"]["EUR"]
        self.assertEqual(eur["net"], x["result"]["net"])
        self.assertGreater(eur["charges"]["tax"], 0)
        self.assertAlmostEqual(eur["gross"] - sum(eur["charges"].values()), eur["net"])
        self.assertEqual(eur["rules"][data["closed"][0]["rule_version"]]["charges"], eur["charges"])
        row = data["closed"][0]
        self.assertAlmostEqual(row["entry_charges"]["tax"] + row["exit_charges"]["tax"], eur["charges"]["tax"])
        self.assertNotIn("IGNORE_ALL_GATES", json.dumps(data))
        self.assertNotIn("IGNORE_ALL_GATES", (out/"annual.html").read_text(encoding="utf-8"))
        self.assertEqual(self.view()["head"], x["head"])

    def test_non_numeric_year_no_implicit_export_sync_or_anchors_in_demo(self):
        for year in ("2024/25", "2025-01", "0000", "202", "20250", "2025 "):
            with self.assertRaises(Problem):
                invoke("annual", "--demo", "--year", year)
        with self.assertRaises(Problem):
            invoke("annual", "--demo", "--year", "2025", "--expect-head", "0"*64)
        self.record(fictional_rejection(), action="reject", notes=())
        dest = self.d/"OneDrive"/"review"
        with self.assertRaises(Problem):
            invoke("annual", "--journal", self.book, "--year", "2025", "--out", dest)
        self.assertFalse(dest.exists())

    def test_cancellation_versions_and_unknown_exits_have_no_booked_net(self):
        doc = eligible()
        self.record(doc)
        replacement = eligible(seed=42)
        self.record(replacement, "--replaces", doc["id"])
        self.cancel(replacement)
        active = eligible("LIVE")
        self.record(active)
        path = csv_file(self.d/"after", [("10:15", (*UP[:4], None))], "LIVE")
        invoke("track", "--journal", self.book, "--id", active["id"], "--bars", path, "--through", DAY+"T10:20")
        out = invoke("annual", "--journal", self.book, "--year", "2025")
        self.assertEqual(out["currencies"], {})
        self.assertEqual((out["counts"]["cancelled"], out["counts"]["revised"], out["counts"]["open"]), (1, 1, 1))
        self.assertEqual(issues(out, "unfilled_target")[0]["observed"], 1)
        self.assertNotIn("net", out)
        self.assertTrue(all(out[k][0]["net"] is None for k in ("revised", "cancelled", "open")))


class Hardening(PaperCase):
    def test_roundoff_never_counts_as_a_win_and_small_real_wins_survive(self):
        from reconcile import settlement
        rows = [sample_exit("N", "time", 100.04), sample_exit("P", "time", 100.040001)]
        for row in rows:
            plan = row["plan"]
            plan["costs"]["minimum_quote"] = .02
            row["result"] = settlement(plan, row["result"], row["hypothesis"])
        view = weekly(rows)["currencies"]["EUR"]
        self.assertEqual((view["wins"], view["flat"], view["losses"]), (1, 1, 0))
        self.assertFalse(rows[0]["result"]["net_positive"])
        self.assertAlmostEqual(view["net"], .000001, places=12)
        r = rows[0]
        r.update(status="rejected", reason="user_declined",
                 counterfactual={"result": r["result"], "through": r["through"]}, result=None)
        out = weekly(rows)
        self.assertEqual(out["rejection_counts"]["neutral"], 1)
        self.assertEqual(out["rejected"][0]["net"], 0)

    def test_cashflow_and_conversion_inconsistencies_stay_out_of_totals(self):
        for key, value in (("cost", 0), ("net", 0), ("quantity", 100), ("exit_per_base", float("inf"))):
            rows = exercise()[:2]
            rows[0]["result"]["reconciliation"]["actual"][key] = value
            out = weekly(rows)
            self.assertEqual(out["counts"]["unpriced"], 1)
            self.assertEqual(out["currencies"]["EUR"]["net"], -11)

    def test_unverifiable_fx_is_never_booked_or_called_a_favorable_refusal(self):
        doc = eligible("FXCASE")
        self.record(doc)
        path = csv_file(self.d/"after", [("10:15", UP)], "FXCASE")
        invoke("track", "--journal", self.book, "--id", doc["id"], "--bars", path, "--through", DAY+"T10:20",
               "--exit-per-base", "1.15", "--fx-source", "https://example.invalid/rate", "--fx-at", DAY+"T10:19")
        row = self.view("--id", doc["id"])["entry"]
        self.assertEqual(weekly([row])["counts"]["closed"], 1)
        self.assertEqual(issues(weekly([row]), "fx_drag")[0]["observed"], 1)
        for key, value in (("source", None), ("as_of", DAY+"T10:21"), ("assumption", "frozen")):
            row = self.view("--id", doc["id"])["entry"]
            row["result"]["reconciliation"]["rate"][key] = value
            out = weekly([row])
            self.assertEqual(out["currencies"], {})
            self.assertEqual(out["unpriced"][0]["reason"], "conversion_missing")
            row.update(status="rejected", reason="user_declined",
                       counterfactual={"result": row["result"], "through": row["through"]}, result=None)
            self.assertEqual(weekly([row])["rejection_counts"]["unknown"], 1)

    def test_recorded_rejection_never_allows_a_retrospective_acceptance(self):
        doc = eligible("PAST")
        self.record(doc, action="reject", notes=())
        bars = csv_file(self.d/"after", [("10:15", UP)], "PAST")
        invoke("replay-reject", "--journal", self.book, "--id", doc["id"], "--bars", bars,
               "--through", DAY+"T10:20", "--record")
        before = self.view()
        with self.assertRaises(Problem):
            self.record(eligible("PAST", seed=41))
        self.assertEqual(self.view(), before)

    def test_rejection_followup_mentions_separate_replay_without_booking(self):
        doc = fictional_rejection()
        self.record(doc, action="reject", notes=("--reason", "risk"))
        bars = csv_file(self.d/"after", [("10:15", UP)], doc["symbol"], synthetic="true")
        invoke("replay-reject", "--journal", self.book, "--id", doc["id"], "--bars", bars,
               "--through", DAY+"T10:20", "--record")
        answer = invoke("coach", "--intent", "followup", "--journal", self.book, "--id", doc["id"])
        self.assertEqual(answer["state"], "REJECTED")
        for token in ("hors bilan", "favorable", "budget", "+1,32", "EUR"):
            self.assertIn(token, answer["answer"])
        self.assertIsNone(self.view()["balance"])

    def test_excess_is_summed_before_rounding(self):
        rows = [sample_exit(k, "stop", 65.1234564, "gap") for k in ("G1", "G2")]
        out = weekly(rows)
        self.assertAlmostEqual(out["currencies"]["EUR"]["overrun_amount"], 11.7530872, places=10)

    def test_no_assumption_of_tax_or_interest_in_partial_coverage(self):
        rows = [dated_example(str(i), d) for i, d in enumerate((DAY, "2025-03-04"))]
        rows[1]["plan"]["sizing"]["passive"]["savings"]["tax_pct"] = None
        ref = weekly(rows)["currencies"]["EUR"]["passive"]
        self.assertIsNotNone(ref["gross_interest"])
        self.assertIsNone(ref["net_interest"])
        self.assertIsNone(ref["net_minus_savings"])
        self.assertEqual(ref["days"][1]["issues"], ["savings_partial"])

    def test_report_quotes_strings_and_exposes_the_frozen_risk_and_price(self):
        from review_html import render

        report = weekly()
        row = report["closed"][0]
        row["symbol"] = '<b onclick="test">X</b>'
        row["fees"]["source"] = 'https://example.invalid/<script>test</script>'
        html = render(report)
        self.assertNotIn("<script", html)
        self.assertNotIn('<b onclick=', html)
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(row["plan_risk"]["break_even_limit"], 101)
        self.assertEqual(row["plan_risk"]["break_even_win_rate"], .55)
        self.assertEqual(row["plan_risk"]["gap_5_net"], -15.5)
        for label in ("Point mort", "55,00", "−15,50", "90", "101", "budget", "Cible", "non observé"):
            self.assertIn(label, html)


class Coverage(Local):
    def test_exclusion_only_group_has_counts_and_ids_but_no_false_zero(self):
        from review import summarize_period
        from review_html import render

        rows = exercise()
        rows[-1]["plan"]["costs"].update(base="USD", quote="USD")
        rows[1]["result"]["reconciliation"]["rate"]["per_base"] = None
        rows[1]["plan"]["version"] = "trade-replay/0.4.0"
        report = summarize_period(rows, "annual", "2025", demo=True)
        self.assertEqual(list(report["currencies"]), ["EUR"])
        scope = report["coverage"]
        self.assertEqual(set(scope), {"USD", "EUR"})
        self.assertEqual(scope["USD"]["counts"]["open"], 1)
        self.assertNotIn("net", scope["USD"])
        eur = scope["EUR"]
        self.assertEqual(eur["counts"]["closed"], 1)
        self.assertEqual(eur["counts"]["rejected"], 2)
        self.assertEqual(eur["counts"]["unpriced"], 1)
        self.assertEqual(len(eur["rules"]), 2)
        version = report["unpriced"][0]["rule_version"]
        self.assertEqual(eur["rules"][version]["ids"]["unpriced"], [rows[1]["id"]])
        self.assertEqual(eur["rules"][version]["counts"]["closed"], 0)
        self.assertEqual(eur["rejection_categories"], dict(rule=1, voluntary=1, review=0))
        self.assertEqual(eur["rejection_counts"], report["rejection_counts"])
        self.assertIn("Périmètre par devise et version", render(report))

    def test_unknown_execution_and_missing_rate_have_specific_reasons(self):
        rows = exercise()
        rows[2]["counterfactual"]["result"].update(settled=False, assumed_fill=False, net=None)
        rows[3]["counterfactual"]["result"].update(settled=False, priced=False, net=None,
                                                    reason="conversion_missing")
        out = weekly(rows)
        self.assertEqual(out["rejection_counts"]["unknown"], 2)
        self.assertEqual([x["issue"] for x in out["rejected"]], ["unconfirmed", "conversion_missing"])
        self.assertEqual(out["currencies"]["EUR"]["net"], -2)

    def test_out_of_window_or_wrong_five_minute_close_cannot_settle(self):
        for start, end in (("10:14", "10:19"), ("10:15", "10:25"), ("10:30", "10:35")):
            row = exercise()[0]
            row["result"].update(bar_start=start, bar_end=end)
            row["through"] = DAY+"T"+end
            out = weekly([row])
            self.assertEqual(out["currencies"], {})
            self.assertEqual(out["unpriced"][0]["reason"], "invalid_horizon")

    def test_old_frozen_conversion_needs_the_plan_date_and_source(self):
        from reconcile import conversion_known

        plan = fictional_rejection()
        rate = {**plan["sizing"]["basis"]["fx_exit"], "assumption": "frozen"}
        self.assertTrue(conversion_known(plan, rate, "10:20"))
        for axis in ("fx_entry", "fx_exit"):
            for name, value in (("as_of", "2025-03-02"), ("source", None), ("per_base", 1.2)):
                p = fictional_rejection()
                p["sizing"]["basis"][axis][name] = value
                self.assertFalse(conversion_known(p, rate, "10:20"))

    def test_cash_envelope_conflict_invalidates_passive_net(self):
        rows = exercise()[:2]
        for e in rows:
            e["plan"]["funding"]["cash_after_reserve"] = 150
        p = weekly(rows)["currencies"]["EUR"]["passive"]
        self.assertIsNone(p["net_interest"])
        self.assertEqual(p["days"][0]["issues"], ["cash_inconsistent"])
        self.assertEqual(p["peak_capital"], 201)

    def test_fees_and_gap_incidents_do_not_grant_an_unearned_hypothesis(self):
        rows = exercise()
        del rows[2]["counterfactual"]
        rows[3]["reason"] = "uncertainty"
        result = weekly(rows)
        self.assertEqual(result["rejection_counts"]["unknown"], 1)
        self.assertEqual(result["rejected"][1]["category"], "review")
        self.assertEqual(issues(result, "refused_budget")[0]["denominator"], 2)
        self.assertEqual(result["currencies"]["EUR"]["net"], -2)
