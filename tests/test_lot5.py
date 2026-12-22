"""Lot 5. Anonymous, generated controls for the final four audit findings."""

from base import Local

import csv
from copy import deepcopy

from common import Problem, minutes
from engine import outcome, verify_report
from sample import example_window, sample_plan
from test_p2 import invoke, restamp, write_json
from test_p4 import dated


def history_inputs():
    w, p = example_window()
    profiles = {day: dated(day) for day, _ in w.prior}
    for item in profiles.values():
        item["profile"]["costs"]["minimum_quote"] = .05
    return w, p, profiles


def replay(w, p, profiles):
    return verify_report(outcome(w, p, paths=100, validation=100, history_profiles=profiles))


class HistoricalExecution(Local):
    @classmethod
    def setUpClass(cls):
        cls.w, cls.p, cls.profiles = history_inputs()
        cls.base = replay(cls.w, cls.p, cls.profiles)
        cls.h = cls.base["history"]
        cls.x = cls.h["fundable_execution"]

    def test_r20_zero_future_volume_preserves_every_price_result_and_all_losses(self):
        from batch import compact
        from report import html_report
        w = deepcopy(self.w)
        for t in self.h["signals"]:
            bars = dict(w.prior)[t["date"]]
            start = w.market.slot(t["at"], t["date"]) + 1
            for i in range(start, len(bars)):
                bars[i] = bars[i]._replace(v=0)
        doc = replay(w, self.p, self.profiles)
        h = doc["history"]
        f, x = h["fundable"], h["fundable_execution"]
        self.assertEqual((self.x["assumed"], self.x["positive_net"], self.x["negative_net"]), (49, 22, 27))
        self.assertEqual(self.x["mean_net"], f["mean_net"])
        self.assertEqual((f["n"], f["priced"], f["positive_net"], f["negative_net"]), (49, 49, 22, 27))
        for key in ("signals", "trades", "fundable", "validation"):
            self.assertEqual(self.h[key], h[key])
        self.assertEqual((x["considered"], x["assumed"], x["unconfirmed"], x["without_liquidity"]),
                         (49, 0, 49, 49))
        self.assertEqual((x["missed_target"], x["target_touches"], x["unpriced"]), (22, 22, 0))
        for side in ("entry_volume", "exit_volume"):
            self.assertEqual(x[side]["zero"], 49)
        self.assertTrue(all(r["net"] is None for r in x["cases"]))
        for key in ("mean_net", "win_rate"):
            self.assertIsNone(x[key])
        note = doc["method_evidence"]
        self.assertEqual((note["fundable_assumed"], note["fundable_unconfirmed"], note["fundable_missed_target"]),
                         (0, 49, 22))
        self.assertIn("0 sur 49", note["notice"])
        view = html_report(doc)
        for label in ("0 sorties chiffrées compatibles sur 49", "22 sur 22 cibles", "Moyenne et fréquence"):
            self.assertIn(label, view)
        export = compact(doc, "PAPER")
        self.assertEqual(export["fundable_assumed"], 0)
        self.assertEqual(export["fundable_missed_target"], 22)
        self.assertEqual(export["fundable_mean_net"], f["mean_net"])
        self.assertIsNone(export["fundable_execution_mean_net"])

    def test_r20_missing_small_zero_or_exact_volume_at_first_contact_only(self):
        w = deepcopy(self.w)
        changes = ((None, 5), (5, 4), (0, None), (5, 5))
        for x, (a, b) in zip(self.x["cases"], changes):
            bars = dict(w.prior)[x["date"]]
            i, j = (w.market.index[minutes(x[k])] for k in ("entry_bar", "exit_bar"))
            self.assertLess(i, j)
            bars[i], bars[j] = bars[i]._replace(v=a), bars[j]._replace(v=b)
        doc = replay(w, self.p, self.profiles)
        h = doc["history"]
        self.assertEqual(h["fundable"], self.h["fundable"])
        x = h["fundable_execution"]
        self.assertEqual((x["assumed"], x["unconfirmed"], x["missed_target"]), (46, 3, 1))
        self.assertEqual(x["entry_volume"], dict(missing=1, zero=1, insufficient=0, sufficient=47))
        self.assertEqual(x["exit_volume"], dict(missing=1, zero=0, insufficient=1, sufficient=47))
        self.assertEqual([row["assumed"] for row in x["cases"][:4]], [False, False, False, True])
        self.assertEqual(x["cases"][1]["exit_bar"], "10:15")
        self.assertEqual(x["counts"], dict(target=21, stop=25, time=0))
        self.assertAlmostEqual(x["mean_net"], sum(r["net"] for r in self.h["fundable"]["cases"][3:])/46)
        self.assertAlmostEqual(x["win_rate"], 21/46)

    def test_r20_same_bar_needs_two_quantities_and_stop_wins_ambiguity(self):
        t = self.h["signals"][0]
        day = t["date"]
        for v in (5, 9.99, 10):
            w = deepcopy(self.w)
            candles = dict(w.prior)[day]
            i = w.market.index[minutes(t["at"])]
            candles[i] = candles[i]._replace(low=t["stop"]-.01, h=t["target"]+.01, v=v)
            h = replay(w, self.p, {day: self.profiles[day]})["history"]
            x = h["fundable_execution"]
            row = x["cases"][0]
            self.assertEqual((row["entry_bar"], row["exit_bar"], row["outcome"]), (t["at"], t["at"], "stop"))
            self.assertEqual((x["assumed"], x["shared_volume_shortfall"], x["missed_target"]),
                             (int(v >= 10), int(v < 10), 0))
            self.assertEqual(h["fundable"]["negative_net"], 1)

    def test_r20_time_exit_uses_last_bar_before_cut_and_gap_uses_first_open(self):
        t = self.h["signals"][0]
        day = t["date"]
        for gap in (False, True):
            w = deepcopy(self.w)
            candles = dict(w.prior)[day]
            i = w.market.index[minutes(t["at"])]
            j = w.market.slot(self.p.until, day)
            e = t["entry"]
            for k in range(i, j+1):
                candles[k] = candles[k]._replace(o=e, h=e, low=e, c=e, v=None if k == j else 20)
            if gap:
                z = t["stop"] - .10
                candles[i+1] = candles[i+1]._replace(o=z, h=e, low=z, v=5)
            h = replay(w, self.p, {day: self.profiles[day]})["history"]
            x = h["fundable_execution"]
            row = x["cases"][0]
            self.assertEqual(row["outcome"], "stop" if gap else "time")
            self.assertEqual(row["assumed"], gap)
            self.assertEqual(minutes(row["exit_bar"]), w.market.starts[i+1 if gap else j])
            self.assertAlmostEqual(h["signals"][0]["exit"], z if gap else e)

    def test_r20_only_winners_have_volume_without_erasing_unknown_losses_from_reports(self):
        from report import html_report
        w = deepcopy(self.w)
        for row in self.x["cases"]:
            if row["net"] < 0:
                i = w.market.index[minutes(row["exit_bar"])]
                bars = dict(w.prior)[row["date"]]
                bars[i] = bars[i]._replace(v=None)
        doc = replay(w, self.p, self.profiles)
        self.assertEqual(self.h["fundable"], doc["history"]["fundable"])
        x = doc["history"]["fundable_execution"]
        self.assertEqual((x["assumed"], x["positive_net"], x["win_rate"]), (22, 22, 1))
        other = x["unsupported_price_results"]
        self.assertEqual((other["negative_net"], other["priced"], other["positive_net"]), (27, 27, 0))
        self.assertTrue(other["price_model_only"])
        self.assertAlmostEqual(other["total_net"], -42/1.1)
        self.assertAlmostEqual(x["mean_net"] * 22 + other["total_net"], self.h["fundable"]["mean_net"] * 49)
        self.assertIn("27 pertes", html_report(doc))
        path = write_json(self.d/"plan.json", doc)
        note = doc["method_evidence"]
        self.assertEqual(note["unsupported_price_losses"], 27)
        self.assertEqual(invoke("card", "--report", path)["method_evidence"], note)
        self.assertIn(note["notice"], invoke("coach", "--report", path)["answer"])
        folder = self.d/"closed"
        receipt = invoke("decide", "--report", path, "--id", doc["id"], "--action", "reject", "--journal", folder)
        self.assertEqual(receipt["plan"]["method_evidence"], note)
        self.assertNotIn("fundable_execution", receipt["plan"])
        for command, period, date in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            view = invoke(command, "--journal", folder, period, date)
            self.assertEqual(view["rejected"][0]["method_evidence"], note)

    def test_r20_outside_scenario_tariff_does_not_remove_dated_volume_evidence(self):
        from engine import Profile
        raw = sample_plan()["profile"]
        raw["costs"].update(minimum_quote=0, commission_bps=0, brackets=[[517.25, 1, 8]])
        h = replay(self.w, Profile.parse(raw), self.profiles)["history"]
        self.assertEqual((h["n"], h["omitted"]["unpriced"]), (36, 13))
        self.assertEqual(h["fundable_execution"], self.x)
        self.assertEqual(h["fundable_execution"]["assumed"], 49)

    def test_r20_each_funded_day_has_exactly_one_first_contact_reading(self):
        from check_p4 import reference
        facts = reference(self.w.prior)
        for row in self.x["cases"]:
            bars = dict(self.w.prior)[row["date"]]
            t = facts[row["date"]]
            self.assertEqual(self.w.market.starts[t["first"]], minutes(row["entry_bar"]))
            self.assertEqual(self.w.market.starts[t["last"]], minutes(row["exit_bar"]))
            self.assertEqual(row["outcome"], t["outcome"])
            self.assertEqual(row["entry_volume"], bars[t["first"]].v)
            self.assertEqual(row["exit_volume"], bars[t["last"]].v)

    def test_r20_unknown_price_is_separate_from_volume_failure(self):
        from financing import execution_diagnostic
        h = deepcopy(self.h)
        h["fundable"]["cases"][0].update(net=None, unpriced="exit_tariff")
        x = execution_diagnostic(h, self.x["cases"])
        self.assertEqual((x["unpriced"], x["assumed"], x["without_liquidity"]), (1, 48, 0))
        self.assertIsNone(x["cases"][0]["net"])
        empty = replay(self.w, self.p, None)["history"]["fundable_execution"]
        self.assertEqual((empty["considered"], empty["unconfirmed"], empty["cases"]), (0, 0, []))
        self.assertIsNone(empty["mean_net"])

    def test_r20_rejects_restamped_derived_evidence_and_impossible_readings(self):
        for mutate in (lambda x: x.update(assumed=50), lambda x: x.update(missed_target=True),
                       lambda x: x["cases"].reverse(), lambda x: x["cases"].pop(),
                       lambda x: x["cases"][0].update(net=0), lambda x: x["cases"][1].update(exit_volume=0),
                       lambda x: x["cases"][0].update(exit_bar="08:00"),
                       lambda x: x["cases"][0].update(exit_bar="10:11"),
                       lambda x: x["cases"][0].update(exit_volume=-1),
                       lambda x: x["cases"][0].update(entry_volume="5000"),
                       lambda x: x["cases"][0].update(entry_volume=True)):
            doc = deepcopy(self.base)
            mutate(doc["history"]["fundable_execution"])
            with self.assertRaises(Problem):
                verify_report(restamp(doc))

    def test_r20_evaluator_never_treats_an_absent_profile_as_a_missed_fill(self):
        from evaluate import evaluate
        from test_sources import ScanAndForecast
        s = sample_plan()
        item = ("FICT", write_json(self.d/"a.json", ScanAndForecast().make_chart()), s["profile"], s["date"], True)
        day = evaluate([item], 100, self.d/"seed")["summary"]["first"]
        view = self.d/"local"
        data = evaluate([(*item, {day: dated(day)})], 100, view)
        x = data["metrics"][0]["fundable_execution"]
        self.assertEqual(x["considered"], 1)
        with (view/"walk.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["fundable_assumed"] for r in rows if r["date"] == day],
                         [str(x["cases"][0]["assumed"])])
        self.assertTrue(all(r["fundable_assumed"] == "" for r in rows if r["date"] != day))


def exercise_rows():
    from pilot import expected
    rows = []
    for mode, extra in (("without", "F"), ("with", "A")):
        for label in "ABCDEF" + extra*6:
            answer = expected(label)
            rows.append(dict(mode=mode, case=label, elapsed_ms=(ord(label)-64)*1000,
                             **{k: answer[k] for k in ("verdict", "cause", "net")}))
    return rows


class CaseBalance(Local):
    def test_r21_zero_artificial_difference_with_unequal_repetitions(self):
        rows = exercise_rows()
        score = invoke("pilot-score", "--answers", write_json(self.d/"artificial.json", rows))
        self.assertFalse(score["verified_human_trial"])
        self.assertIsNone(score["human_time_saved_ms"])
        self.assertEqual(score["measurement"], "anonymous_unverified")
        self.assertNotIn("elapsed_ms", str(score))
        summary = score["summary"]
        self.assertFalse(summary["equal_counts"])
        self.assertTrue(summary["complete"])
        self.assertEqual(summary["comparison_basis"], "equal_case_medians")
        self.assertEqual(summary["median_difference_ms"], 0)
        for k, pooled in (("without", 6000), ("with", 1000)):
            mode = summary["modes"][k]
            self.assertEqual((mode["median_ms"], mode["balanced_median_ms"]), (pooled, 3500))
            self.assertTrue(mode["passed"])

    def test_r21_each_case_has_one_vote_even_with_a_large_extreme_value(self):
        from pilot import aggregate
        rows = exercise_rows()
        for r in rows:
            if r["mode"] == "with":
                r["elapsed_ms"] += 125
        rows[-1]["elapsed_ms"] = 86400000
        full = aggregate(rows)
        self.assertEqual(full["median_difference_ms"], -125)
        self.assertEqual(aggregate(rows[::-1]), full)
        self.assertEqual(aggregate(rows + rows)["median_difference_ms"], -125)
        partial = aggregate([r for r in rows if (r["mode"], r["case"]) != ("with", "D")])
        self.assertFalse(partial["complete"])
        self.assertEqual(partial["modes"]["with"]["missing_cases"], ["D"])
        self.assertIsNone(partial["modes"]["with"]["balanced_median_ms"])
        self.assertIsNone(partial["median_difference_ms"])

    def test_r21_time_weights_never_hide_missed_blocks_omissions_or_unknowns(self):
        from pilot import aggregate
        rows = exercise_rows()
        rows[0].update(verdict="blocked")
        rows[2].update(verdict="within")
        rows[3].update(verdict="omit", cause="omit", net=None)
        rows[4].update(verdict="within")
        result = aggregate(rows)
        self.assertEqual(result["median_difference_ms"], 0)
        m = result["modes"]["without"]
        self.assertEqual((m["unknown_cases"], m["unknown_resolved"], m["omissions"]), (1, 1, 1))
        self.assertEqual((m["dangerous_passes"], m["missed_blocks"], m["false_blocks"]), (1, 2, 1))
        self.assertEqual(m["miss_rate"], 2/m["blocked_cases"])
        self.assertEqual(m["false_rate"], 1/m["within_cases"])
        self.assertFalse(m["passed"])

    def test_r21_software_timings_never_imply_a_human_saving(self):
        result = invoke("pilot", "--rounds", 2, "--out", self.d/"pilot")
        self.assertEqual((result["measurement"], result["human_observations"]), ("software_only", 0))
        self.assertTrue(result["technical_passed"])
        self.assertIsNone(result["human_time_saved_ms"])
        for m in result["technical"]["modes"].values():
            self.assertEqual(m["median_ms"], m["balanced_median_ms"])
        page = (self.d/"pilot"/"pilot.html").read_text(encoding="utf-8")
        self.assertIn("Aucun essai humain", page)
        self.assertIn("même poids par cas", page)


class ReviewClocks(Local):
    def test_r22_every_spot_tier_matches_the_review_list_before_on_and_after(self):
        from basis import REVIEW_FIELDS
        from common import digest
        from maintenance import review
        from pricing import BOOK, catalogue, spot
        book = catalogue()
        prior = BOOK.read_bytes()
        for day, state, days, due in (("2027-01-19", "soon", 1, 0), ("2027-01-20", "due", 0, 22),
                                      ("2027-01-21", "due", -1, 22)):
            listing = review(day)
            self.assertEqual(listing["counts"]["due"], due)
            self.assertEqual(listing["active_digest"], digest(book))
            checked = set()
            for row in book["spot"]:
                quote = next(iter(row["quotes"]), "USD")
                calc = spot(row["id"], quote, 1, 100, 103, ".01", day=day)
                view, admin = calc["schedule"], listing["sources"][row["source"]]
                self.assertEqual(calc["state"], "REVIEW")
                for field in (*REVIEW_FIELDS, "consulted_on", "next_review", "effective_from", "effective_until"):
                    self.assertEqual(view[field], admin[field], (field, row["id"]))
                self.assertEqual((view["status"], view["days_left"], view["due_source"]), (state, days, "cadence"))
                self.assertEqual(view["deadline_as_of"], day)
                self.assertEqual(view["due"], "2027-01-20")
                self.assertEqual(view["next_review"], "2027-03-21")
                self.assertIn("unknown_effect", view["issues"])
                self.assertIn("unknown_end", view["issues"])
                self.assertEqual("review_due" in admin["issues"], days <= 0)
                self.assertNotIn("expired", view["issues"])
                checked.add(row["id"])
            self.assertEqual(len(checked), 185)
        self.assertEqual(prior, BOOK.read_bytes())

    def test_r22_search_and_equity_reports_preserve_tied_dates_and_source_scope(self):
        from dataclasses import replace
        from batch import compact
        from journal import frozen_basis
        from pricing import apply_equity, search
        from report import html_report
        data = search("all")
        self.assertEqual((data["count"], len(data["sources"])), (394, 37))
        for row in data["schedules"]:
            item = data["sources"][row["source"]]
            expected = ["cadence", "next_review"] if row["type"] == "equity" else ["cadence"]
            self.assertEqual(item["due_sources"], expected)
            self.assertIn("scenario_undated", item["issues"])
        w, p = example_window()
        p = replace(p, costs=apply_equity(p.costs, "SAXO-BE-NASDAQ-BRONZE"))
        doc = replay(w, p, None)
        plan = doc["sizing"]
        fee = plan["basis"]["fees"]
        self.assertEqual(fee, plan["schedule"])
        self.assertEqual(fee["due"], "2027-03-21")
        self.assertIn("future", fee["issues"])
        self.assertIn("retrospective", fee["issues"])
        self.assertIn("cadence interne + catalogue", html_report(doc))
        self.assertEqual(compact(doc, "TEST")["fee_due_sources"], "cadence|next_review")
        self.assertEqual(frozen_basis(plan["basis"])["fees"]["due_sources"], fee["due_sources"])
        for field in ("policy_due", "due", "next_review", "due_sources", "deadline_as_of", "status"):
            bad = deepcopy(doc)
            for record in (bad["sizing"]["schedule"], bad["sizing"]["basis"]["fees"]):
                record[field] = "incorrect"
            with self.assertRaises(Problem):
                verify_report(restamp(bad))

    def test_r22_explicit_custom_rates_do_not_inherit_a_catalogue_date(self):
        from pricing import spot
        a = spot("CUSTOM", "EUR", 1, 100, 105, ".01", maker=0, taker=10)
        self.assertIsNone(a["schedule"]["next_review"])
        self.assertNotIn("due", a["schedule"])
        self.assertIn("review_missing", a["schedule"]["issues"])
        self.assertIsNone(a["checked"])
        b = spot("BINANCE-1", "USD", 1, 100, 105, ".01")
        self.assertIn("scenario_undated", b["schedule"]["issues"])
        self.assertEqual(b["schedule"]["review_as_of"], b["schedule"]["deadline_as_of"])

    def test_r22_candidate_end_and_override_are_isolated_and_never_delay_catalogue(self):
        from maintenance import review, render
        from pricing import catalogue, schedule_for
        proposed = deepcopy(catalogue())
        proposed["sources"]["BINANCE"]["effective_until"] = "2027-01-10"
        stamp = "2027-01-10"
        audit = review(stamp, proposed, policy={"BINANCE": 365})
        x, y = (audit[k]["BINANCE"] for k in ("sources", "candidate_sources"))
        self.assertEqual((x["due"], x["due_source"], x["policy_origin"]),
                         ("2027-03-21", "next_review", "override"))
        self.assertEqual((y["due"], y["due_source"], y["status"]), (stamp, "effective_until", "due"))
        self.assertNotIn("expired", y["issues"])
        self.assertIn("review_due", y["issues"])
        self.assertIn("expired", review("2027-01-11", proposed)["candidate_sources"]["BINANCE"]["issues"])
        for item in audit["replays"]:
            self.assertEqual(item["source_before"]["due"], x["due"])
            self.assertEqual(item["source_after"]["due"], y["due"])
        self.assertEqual(schedule_for("BINANCE", stamp)["due"], "2027-01-20")
        self.assertIn("fin d’effet", render(audit))
        with self.assertRaises(Problem):
            review(stamp, policy={"BINANCE": None})

    def test_r22_cli_spot_and_html_mention_both_dates_and_the_review_origin(self):
        when = "2027-01-21"
        out = self.d/"maintenance"
        data = invoke("fee-review", "--as-of", when, "--out", out)
        single = invoke("spot", "--tariff", "BINANCE-1", "--quote", "USD", "--quantity", 1,
                        "--entry", 100, "--exit", 104, "--tick", ".01", "--date", when)
        for key in ("due", "next_review", "due_source", "policy_due", "days_left", "status"):
            self.assertEqual(data["sources"]["BINANCE"][key], single["schedule"][key])
        self.assertIn("review_due", single["schedule"]["issues"])
        page = (out/"review.html").read_text(encoding="utf-8")
        for term in ("2027-01-20", "2027-03-21", "cadence interne", "Catalogue", "Origine", "Fin inconnue"):
            self.assertIn(term, page)

    def test_r22_days_seven_and_eight_and_earlier_catalogue_or_expiry(self):
        from basis import review_dates
        from pricing import catalogue, schedule_for
        src = catalogue()["sources"]["BINANCE"]
        values = {**src, "effective_until": "2027-01-20", "next_review": "2027-01-20"}
        for day, status in (("2027-01-12", "pending"), ("2027-01-13", "soon")):
            x = review_dates(values, day, has_spot=True)
            self.assertEqual(x["due_sources"], ["cadence", "next_review", "effective_until"])
            self.assertEqual(x["status"], status)
        old = schedule_for("BINANCE", "2027-01-19", today="2027-01-23")
        self.assertEqual((old["deadline_as_of"], old["review_as_of"]), ("2027-01-19", "2027-01-23"))
        self.assertEqual(old["status"], "soon")
        self.assertIn("review_due", old["issues"])
        with self.assertRaises(Problem):
            review_dates(dict(values, consulted_on="9999-12-31"), "9999-12-31", has_spot=True)


def tiny_history(minimum=0, *, mixed=False, with_profiles=False):
    """Fifteen identical contacts, or one contact followed by fourteen time exits."""
    from economics import Limits
    from engine import Profile
    from market import prepare
    from sample import days_before
    from tape import capsule
    from test_p2 import DAY, scenario
    raw = scenario(limits=Limits(1000, 0, 500, 40, 120, 1, 0, 5), capital=500)["profile"]
    raw["costs"].update(per_base=1_000_000 if mixed else 10_000_000, minimum_quote=minimum)
    raw["market"]["hours"] = [["09:30", "10:00"]]
    raw.update(until="10:00", lookback=15)
    p = Profile.parse(raw)

    def series():
        for i, d in enumerate(days_before(DAY, 15) + [DAY]):
            for at in ("09:30", "09:35", "09:40"):
                yield (d, at, 99, 99.5, 98.5, 99, 100)
            yield (d, "09:45", 99, 100, 99, 100, 100)
            if d != DAY:
                if mixed and i:
                    yield (d, "09:50", 100, 100, 100, 100, 100)
                    yield (d, "09:55", 100, 100.46, 100, 100.46, 100)
                else:
                    yield (d, "09:50", 100, 102, 100, 101.5, 100)
                    yield (d, "09:55", 101, 102, 100, 101, 100)

    w = prepare("FICT", p.market, DAY, "09:50", series())
    w.price_origin = "synthetic"
    profiles = None
    if with_profiles:
        profiles = {day: dated(day) for day, _ in w.prior}
        for item in profiles.values():
            snapshot = item["profile"]
            snapshot["limits"]["quantity"] = 1
            snapshot["market"]["hours"] = raw["market"]["hours"]
            snapshot["costs"].update(per_base=10_000_000, exit_per_base=10_000_000, minimum_quote=minimum)
            snapshot.update(until="10:00", lookback=15)
    doc = verify_report(outcome(w, p, paths=100, validation=0, history_profiles=profiles))
    return capsule(w, p), doc


def sign_cases():
    for fee in (0, .749, .7495, .75, .7505, .751, 1.5, .005):
        mixed = fee == .005
        tape, doc = tiny_history(fee, mixed=mixed)
        yield {"fee": fee, "tape": tape, "expected": {
            name: {k: doc[name][k] for k in ("positive_net", "negative_net", "zero_net", "mean_net", "counts")}
            for name in ("history", "sim", "intact", "intact_no_fill")
        }}


def sign_sweep():
    """Independent decimal signs on both sides of 0.75 quote units of commission per leg."""
    from decimal import Decimal as D
    for scale in range(1, 10):
        for mantissa in (1, 2, 3, 4, 5, 6, 8, 9):
            for side in (-1, 1):
                fee = D("0.75") + D(side*mantissa).scaleb(-scale)
                if fee < 0:
                    continue
                tape, doc = tiny_history(float(fee))
                delta = (D("1.50") - 2*fee)/10_000_000
                key = "positive_net" if delta > D("1e-10") else "negative_net" if delta < -D("1e-10") else "zero_net"
                yield {"tape": tape, "expected": key, "python_count": doc["history"][key]}


class NetSign(Local):
    def test_r23_both_exact_decimal_edges_including_subtraction_noise_on_dated_cash_flows(self):
        for fee, label in ((.74949999, "positive_net"), (.7495, "zero_net"),
                           (.7505, "zero_net"), (.75050001, "negative_net")):
            _, doc = tiny_history(fee, with_profiles=True)
            h = doc["history"]
            for row in (h, h["fundable"], h["fundable_execution"]):
                self.assertEqual(row[label], 15, (fee, label))
            for key in ("sim", "intact"):
                self.assertEqual(doc[key][label], doc[key]["n"])
            self.assertEqual(doc["execution"][label], 15)
            self.assertEqual(doc["execution"]["volume_only"][label], 15)
            self.assertEqual(doc["state"], "BLOCK")
            self.assertIn("negative_net", doc["blocks"])

    def test_r23_all_fifteen_retain_their_sign_even_when_mean_displays_zero(self):
        for fee, sign in ((0, 1), (.749, 1), (.7499, 0), (.75, 0), (.7501, 0), (.751, -1), (1.5, -1)):
            with self.subTest(fee=fee):
                _, doc = tiny_history(fee)
                history = doc["history"]
                self.assertEqual((history["n"], history["counts"]["target"]), (15, 15))
                self.assertEqual(history["mean_net"], 0)
                for name, value in (("positive_net", 1), ("zero_net", 0), ("negative_net", -1)):
                    self.assertEqual(history[name], 15 if sign == value else 0)
                expected = (1.5-2*fee)/10_000_000 if sign else 0
                for trade in history["trades"]:
                    self.assertAlmostEqual(trade["net"], expected, delta=1e-19)

    def test_r23_average_uses_full_precision_before_six_decimal_display(self):
        _, doc = tiny_history(.005, mixed=True)
        h = doc["history"]
        self.assertEqual(h["counts"], dict(target=1, time=14, stop=0))
        self.assertEqual((h["positive_net"], h["negative_net"], h["zero_net"]), (15, 0, 0))
        self.assertAlmostEqual(h["trades"][0]["net"], 1.49e-6, delta=1e-18)
        self.assertAlmostEqual(h["trades"][1]["net"], .45e-6, delta=1e-18)
        self.assertEqual(h["mean_net"], round((1.49e-6 + 14*.45e-6)/15, 6))
        self.assertEqual(h["mean_net"], .000001)

    def test_r23_tolerance_is_symmetric_inclusive_and_shared_with_dated_cases(self):
        from math import inf, nextafter
        from economics import NET_EPSILON
        from financing import net_summary
        from simulation import observed_value, sign_counts
        self.assertEqual(NET_EPSILON, 1e-10)
        boundary = nextafter(NET_EPSILON, inf)
        values = [-boundary, -NET_EPSILON, 0, NET_EPSILON, boundary]
        self.assertEqual([observed_value(x) for x in values], [-boundary, 0, 0, 0, boundary])
        self.assertEqual(sign_counts(values), dict(positive_net=1, negative_net=1, zero_net=3))
        self.assertEqual(net_summary(values)["win_rate"], .2)

    def test_r23_simulation_signs_also_have_to_match_the_denominator_after_reload(self):
        _, doc = tiny_history()
        for section in ("sim", "intact", "intact_no_fill"):
            for change in (dict(positive_net=True), dict(negative_net=-1), dict(zero_net=101),
                           dict(n=0), dict(positive_net=0, negative_net=0, zero_net=0)):
                bad = deepcopy(doc)
                bad[section].update(change)
                with self.assertRaises(Problem):
                    verify_report(restamp(bad))
        _, tie = tiny_history(.75)
        tie["history"]["trades"][0]["net"] = False
        with self.assertRaises(Problem):
            verify_report(restamp(tie))

    def test_r23_restamping_cannot_change_the_sign_or_discard_negative_counts(self):
        _, doc = tiny_history(1.5)
        for mutate in (lambda d: d["history"].update(negative_net=0, zero_net=15),
                       lambda d: d["history"]["trades"][0].update(net=0),
                       lambda d: d["execution"].update(negative_net=False),
                       lambda d: d["execution"]["volume_only"].update(zero_net=100)):
            bad = deepcopy(doc)
            mutate(bad)
            with self.assertRaises(Problem):
                verify_report(restamp(bad))
