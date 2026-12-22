"""P4 evidence. Everything here is generated locally. No participants or external services."""

from base import Local, ROOT, SKILL

import json
from dataclasses import replace

from common import Problem, strictly_json
from engine import outcome
from sample import example_window, sample_plan
from test_p2 import invoke, write_json


def dated(day, cash=5000, cap=5):
    raw = sample_plan()["profile"]
    raw["limits"].update(cash=cash, reserve=0, risk=500, daily_remaining=500, max_fill_quantity=cap)
    raw["costs"].update(tax_bps=0, fx_bps=0, commission_bps=0, minimum_quote=0, slippage_bps=0, exit_per_base=1.1)
    raw["market"]["calendar"]["as_of"] = day
    raw["fees_checked_for"] = day
    for name in ("fees", "tax"):
        raw["basis"][name].update(effective_from=day, effective_until=day, consulted_on=day,
                                   next_review="2030-01-01", excluded=[])
    for name in ("fx_entry", "fx_exit", "limits", "execution"):
        raw["basis"][name]["as_of"] = day
    raw.pop("savings")
    return {"known_at": day+"T09:00", "profile": raw}


def assessed(w, p, inputs=None):
    return outcome(w, p, paths=100, validation=100, history_profiles=inputs)["history"]


class FundingHistory(Local):
    def setUp(self):
        super().setUp()
        self.w, self.p = example_window()
        self.normal = outcome(self.w, self.p, paths=100, validation=100)["history"]
        self.dates = [x["date"] for x in self.normal["trades"]]

    def test_t12_zero_cash_preserves_raw_and_never_computes_a_success_rate(self):
        p = replace(self.p, limits=replace(self.p.limits, cash=0))
        h = outcome(self.w, p, paths=100, validation=100)["history"]
        self.assertEqual(h["trades"], self.normal["trades"])
        self.assertEqual((h["n"], h["validation"]["n"]), (49, 31))
        for raw in (None, {d: dated(d, cash=0) for d in self.dates}):
            f = assessed(self.w, p, raw)["fundable"] if raw else h["fundable"]
            self.assertEqual((f["n"], f["excluded"], f["priced"]), (0, 49, 0))
            self.assertIsNone(f["win_rate"])
            self.assertIsNone(f["mean_net"])
            self.assertEqual(f["reasons"]["cash" if raw else "no_snapshot"], 49)
            self.assertEqual(sum(f["primary"].values()), 49)
        self.assertTrue(h["assumptions"]["scenario_zero_cash"])

    def test_no_backdating_or_filling_missing_dates_with_todays_profile(self):
        self.assertEqual(self.normal["fundable"]["n"], 0)
        first, second = self.dates[:2]
        inputs = {first: dated(first), second: dated(second)}
        inputs[first]["known_at"] = first + "T16:00"
        out = assessed(self.w, self.p, inputs)
        f = out["fundable"]
        self.assertEqual((f["n"], f["excluded"], f["priced"]), (1, 48, 1))
        self.assertEqual(f["reasons"], {"no_snapshot": 47, "future_snapshot": 1})
        trade = self.normal["trades"][1]
        r = f["cases"][1]
        self.assertTrue(r["included"])
        self.assertEqual(r["date"], second)
        self.assertAlmostEqual(r["net"], 5 * (trade["exit"]-trade["entry"]) / 1.1, places=6)
        self.assertEqual(r["basis"]["fx_entry"]["as_of"], second)
        self.assertEqual(r["calendar"]["as_of"], second)
        self.assertEqual(r["basis"]["fees"]["consulted_on"], second)
        self.assertTrue(f["price_model_only"] and f["synthetic"])
        self.assertEqual(out["trades"], self.normal["trades"])

    def test_exclusion_reasons_and_one_primary_per_day(self):
        ds = self.dates[:9]
        inp = {d: dated(d) for d in ds}
        p = [inp[d]["profile"] for d in ds]
        p[0]["basis"]["limits"]["as_of"] = "2025-03-03"
        p[1]["basis"]["fx_exit"]["as_of"] = "2025-03-03"
        p[2]["basis"]["tax"]["effective_until"] = p[2]["basis"]["tax"]["effective_from"] = "2020-03-01"
        p[3]["market"]["calendar"]["closed"] = [ds[3]]
        p[4]["limits"].update(risk=1, committed_risk=499)
        p[5]["limits"]["max_fill_quantity"] = None
        p[6]["limits"]["max_fill_quantity"] = 4
        p[7]["capital_base"] = 1
        p[8]["basis"]["fees"]["consulted_on"] = "2025-03-03"
        f = assessed(self.w, self.p, inp)["fundable"]
        for row, name in zip(f["cases"], ("limits_date", "fx_exit_date", "tax_date", "calendar",
                                         "daily_gap_budget", "capacity_unknown", "liquidity", "capital",
                                         "fees_date")):
            self.assertIn(name, row["reasons"])
            self.assertIsNone(row["net"])
        self.assertEqual(sum(f["primary"].values()), 49)
        self.assertGreater(sum(f["reasons"].values()), 49)
        self.assertIsNone(f["win_rate"])

    def test_only_signal_volume_can_filter_a_signal_and_open_is_rechecked(self):
        day = self.dates[0]
        record = self.normal["trades"][0]
        bars = dict(self.w.prior)[day]
        i = self.w.market.slot(record["at"], day)
        a = {day: dated(day)}
        b = bars[i+1]
        bars[i+1] = b._replace(v=0)
        self.assertTrue(assessed(self.w, self.p, a)["fundable"]["cases"][0]["included"])
        bars[i] = bars[i]._replace(v=None)
        r = assessed(self.w, self.p, a)["fundable"]["cases"][0]
        self.assertIn("signal_volume_missing", r["reasons"])
        bars[i] = bars[i]._replace(v=100)
        bars[i+1] = b._replace(o=135, h=140)
        a[day]["profile"]["limits"]["cash"] = 550
        row = assessed(self.w, self.p, a)["fundable"]["cases"][0]
        self.assertFalse(row["included"])
        self.assertIn("cash", row["open_check"]["blocks"])
        self.assertFalse(row["signal_check"]["blocks"])

    def test_accepted_dates_reprice_at_their_own_costs_and_do_not_select_winners(self):
        inputs = {d: dated(d) for d in self.dates}
        first = self.dates[0]
        inputs[first]["profile"]["costs"]["minimum_quote"] = 2
        f = assessed(self.w, self.p, inputs)["fundable"]
        self.assertEqual(f["n"], 49)
        self.assertEqual(f["priced"], 49)
        self.assertAlmostEqual(f["cases"][0]["cost"], 4/1.1)
        self.assertEqual(f["positive_net"], sum(x["net"] > 0 for x in f["cases"]))
        self.assertAlmostEqual(f["mean_net"], sum(x["net"] for x in f["cases"])/49)
        self.assertTrue(0 < f["win_rate"] < 1)

    def test_cli_private_profiles_and_html_keep_both_denominators(self):
        day = self.dates[0]
        filename = write_json(self.d/"snapshots.json", {day: dated(day)})
        dest = self.d/"fresh"
        invoke("demo", "--history-profiles", filename, "--out", dest, "--paths", 100, "--validation", 0)
        h = strictly_json(dest/"report.json")["history"]
        self.assertEqual((h["n"], h["fundable"]["n"]), (49, 1))
        html = (dest/"report.html").read_text(encoding="utf-8").lower()
        for term in ("finançable", "théorique", "49", "ouverture suivante", "exclu", "volume"):
            self.assertIn(term, html)
        self.assertNotIn(str(filename), html)
        for key in ("quantity", "reward", "tick"):
            bad = {day: dated(day)}
            r = bad[day]["profile"]
            if key == "quantity":
                r["limits"][key] += 1
            elif key == "tick":
                r["market"][key] *= 2
            else:
                r[key] += 1
            with self.assertRaises(Problem):
                assessed(self.w, self.p, bad)


def score_rows(size=40):
    from datetime import date, timedelta
    return [dict(date=(date(2025, 1, 1)+timedelta(days=i)).isoformat(), training_through="2024-12-31",
                 predicted=.95 if i % 2 else .05, baseline=.5, cost_rule=.45, intact=.55,
                 observed=i % 2, observed_net=3 if i % 2 else -1, possible_at_close=True) for i in range(size)]


class Validation(Local):
    def test_t12_single_class_perfect_score_is_inconclusive(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=1000)
        v = doc["history"]["validation"]
        self.assertEqual((v["n"], v["brier_predicted"]), (31, 0))
        check = v["assessment"]
        self.assertEqual(check["classes"], {"positive": 0, "nonpositive": 31})
        self.assertIn("one_class", check["issues"])
        self.assertFalse(check["favorable"])
        self.assertEqual(check["status"], "inconclusive")
        self.assertIn("one_class", doc["cautions"])
        self.assertIsNotNone(check["positive_interval"])

    def test_empty_and_dependent_observations_do_not_manufacture_dates(self):
        from validation import assess

        empty = assess([], reserved=True)
        self.assertFalse(empty["favorable"])
        self.assertIsNone(empty["positive_interval"])
        rows = [dict(x, symbol="S"+str(i), date="2025-01-02") for i, x in enumerate(score_rows(60))]
        out = assess(rows, reserved=True)
        self.assertEqual((out["dates"], out["n"]), (1, 60))
        self.assertIn("too_few_dates", out["issues"])
        self.assertFalse(out["favorable"])

    def test_unknown_duplicated_or_leaked_samples_never_support_a_claim(self):
        from validation import assess
        for change, why in (({"training_through": "2025-01-01"}, "leakage"),
                            ({"training_through": "2025-02-01"}, "leakage"),
                            ({"date": "2025-01-02"}, "duplicate"),
                            ({"observed_net": 5}, "label_mismatch")):
            rows = score_rows()
            rows[0].update(change)
            v = assess(rows, reserved=True)
            self.assertFalse(v["favorable"])
            self.assertIn(why, v["issues"])
        for x in (None, float("nan"), -1, 1.01, True):
            rows = score_rows()
            rows[4]["predicted"] = x
            with self.assertRaises(Problem):
                assess(rows, reserved=True)

    def test_fixed_training_and_no_optimistic_conclusion_on_a_tie(self):
        from validation import assess
        rows = score_rows()
        v = assess(rows, reserved=True)
        self.assertTrue(v["favorable"])
        self.assertEqual(set(v["comparisons"]), {"baseline", "cost_rule", "intact"})
        self.assertAlmostEqual(v["comparisons"]["baseline"]["difference"], -.2475)
        self.assertEqual(v, assess(rows, reserved=True))
        self.assertTrue(all(x["paired_block_interval"][1] < 0 for x in v["comparisons"].values()))
        self.assertFalse(assess(rows)["favorable"])
        self.assertFalse(assess(rows, reserved=True, failures=["synthetic"])["favorable"])
        rows[-1]["training_through"] = "2025-01-18"
        self.assertIn("leakage", assess(rows, reserved=True)["issues"])
        for row in rows:
            row.update(training_through="2024-12-31", intact=row["predicted"])
        tied = assess(rows, reserved=True)
        self.assertFalse(tied["favorable"])
        self.assertIn("indecisive", tied["issues"])
        self.assertEqual(tied["comparisons"]["intact"]["paired_block_interval"], [0, 0])

    def test_mixed_but_rare_class_and_interval_crossing_zero(self):
        from validation import assess
        rows = score_rows()
        for x in rows[3:]:
            x.update(observed=0, observed_net=-1, predicted=0)
        v = assess(rows, reserved=True)
        self.assertIn("rare_class", v["issues"])
        self.assertFalse(v["favorable"])
        rows = score_rows()
        for r in rows[:8]:
            r["predicted"] = 1 - r["observed"]
        v = assess(rows, reserved=True)
        self.assertLess(v["comparisons"]["baseline"]["difference"], 0)
        self.assertGreater(v["comparisons"]["baseline"]["paired_block_interval"][1], 0)
        self.assertFalse(v["favorable"])

    def test_modified_assessment_cannot_be_resealed_as_favorable(self):
        from common import digest
        from engine import verify_report
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=100)
        doc["history"]["validation"]["assessment"]["favorable"] = True
        doc.pop("id")
        doc["id"] = digest(doc)
        with self.assertRaises(Problem):
            verify_report(doc)

    def test_no_validation_when_disabled(self):
        doc = outcome(*example_window(), paths=100, validation=0)
        v = doc["history"]["validation"]["assessment"]
        self.assertEqual(v["n"], 0)
        self.assertFalse(v["favorable"])
        self.assertIn("uncalibrated", doc["cautions"])


class ReservedStudy(Local):
    def setUp(self):
        super().setUp()
        self.reg = self.d/"register"
        self.plan = write_json(self.d/"plan.json", sample_plan())
        self.settings = ["--registry", self.reg, "--plan", self.plan, "--train-from", "2024-12-09",
                         "--train-through", "2025-01-03", "--test-from", "2025-01-06",
                         "--test-through", "2025-02-28", "--paths", "100"]

    def prices(self, change=False):
        import csv
        from sample import sample_bars
        path = self.d/("changed.csv" if change else "inputs.csv")
        with path.open("x", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(("symbol", "date", "time", "open", "high", "low", "close", "volume",
                             "synthetic", "price_unit", "adjustment"))
            for day, t, o, h, low, c, v in sample_bars():
                if change and day == "2025-01-06":
                    o = h = low = c = 100
                writer.writerow(("FICT", day, t, o, h, low, c, v, "true", "USD", "split_adjusted"))
        return path

    def test_two_stage_freeze_and_consume_once_even_after_parameter_change(self):
        receipt = invoke("study-plan", *self.settings)
        self.assertTrue(receipt["paper_only"])
        self.assertNotIn("observations", receipt)
        self.assertFalse(receipt["opened"])
        path = self.prices()
        args = ["study-run", "--registry", self.reg, "--bars", path]
        with self.assertRaises(Problem):
            invoke(*args, "--id", receipt["id"][:10], "--out", self.d/"bad")
        out = self.d/"report"
        data = invoke(*args, "--id", receipt["id"], "--out", out)
        self.assertEqual(strictly_json(out/"study.json"), data)
        self.assertTrue((out/"study.html").is_file())
        page = (out/"study.html").read_text(encoding="utf-8")
        for text in ("9 sans signal", "2 sans signal", "31 observations", "une seule classe", "USD", "EUR"):
            self.assertIn(text, page)
        self.assertEqual(data["plan_id"], receipt["id"])
        self.assertEqual(data["development"]["sessions"], 20)
        self.assertEqual(data["reserved"]["sessions"], 40)
        self.assertEqual(data["assessment"]["classes"], {"positive": 0, "nonpositive": 31})
        self.assertFalse(data["assessment"]["favorable"])
        self.assertIn("synthetic", data["assessment"]["issues"])
        self.assertTrue(all(x["training_through"] == "2025-01-03" for x in data["observations"]))
        with self.assertRaises(Problem):
            invoke(*args, "--id", receipt["id"], "--out", self.d/"new")
        with self.assertRaises(Problem):
            invoke("study-plan", *self.settings, "--seed", 25)
        new = self.settings.copy()
        new[new.index("2025-01-06")] = "2025-03-03"
        new[new.index("2025-02-28")] = "2025-05-01"
        self.assertNotEqual(invoke("study-plan", *new, "--seed", 25)["id"], receipt["id"])

    def test_earlier_reserved_day_never_changes_later_predictions_or_baselines(self):
        def evaluate(registry, changed):
            args = list(self.settings)
            args[1] = self.d/registry
            plan = invoke("study-plan", *args)
            report = invoke("study-run", "--registry", args[1], "--id", plan["id"], "--bars", self.prices(changed),
                            "--out", self.d/(registry+"report"))
            return {r["date"]: r for r in report["observations"] if r["date"] > "2025-01-06"}
        original = evaluate("A", False)
        self.assertTrue(original)
        self.assertEqual(original, evaluate("B", True))

    def test_leaking_or_empty_period_rejected_before_registration(self):
        for day in ("2024-12-10", "2025-01-03", "2025-03-01"):
            s = self.settings.copy()
            s[s.index("2025-01-06")] = day
            with self.assertRaises(Problem):
                invoke("study-plan", *s)
            self.assertFalse(self.reg.exists())

    def test_one_use_ledger_keeps_broken_input_as_a_failed_attempt(self):
        plan = invoke("study-plan", *self.settings)
        broken = self.d/"bad.csv"
        broken.write_text("invalid", encoding="utf-8")
        args = ["study-run", "--id", plan["id"], "--registry", self.reg]
        with self.assertRaises(Problem):
            invoke(*args, "--bars", broken, "--out", self.d/"err")
        with self.assertRaises(Problem):
            invoke(*args, "--bars", self.prices(), "--out", self.d/"retry")
        self.assertFalse((self.d/"retry"/"study.json").exists())
        self.assertEqual(strictly_json(self.d/"err"/"failure.json")["status"], "failed")

    def test_demo_never_writes_a_registry_or_announces_success(self):
        data = invoke("study-demo")
        self.assertFalse(data["assessment"]["favorable"])
        self.assertEqual(data["assessment"]["n"], 31)
        self.assertTrue(data["synthetic"] and data["paper_only"])
        self.assertFalse(self.reg.exists())
        self.assertFalse(any(x.suffix == ".sqlite3" for x in self.d.rglob("*")))


class Usability(Local):
    def test_six_cases_independent_reference_with_and_without_card(self):
        from pilot import cases, exercise, expected

        items = cases()
        self.assertEqual(list(items), list("ABCDEF"))
        for key, raw in items.items():
            answer = expected(key)
            for mode in ("without", "with"):
                result, _ = exercise(raw, mode)
                self.assertEqual(result["verdict"], answer["verdict"])
                self.assertEqual(result["cause"], answer["cause"])
                if answer["net"] is not None:
                    for k in ("net", "stop", "gap", "held_loss", "held_cash", "point"):
                        self.assertAlmostEqual(result[k], answer[k], places=6)
        self.assertEqual(expected("A")["net"], 11)
        self.assertEqual(expected("B")["net"], 9)
        self.assertEqual(expected("A")["gap"], -15.5)
        self.assertAlmostEqual(expected("B")["held_loss"], 15.96375)
        self.assertEqual(expected("B")["cause"], "stress")
        self.assertEqual(expected("C")["cause"], "cash")
        self.assertEqual(expected("D")["cause"], "daily")
        self.assertEqual(expected("D")["point"], 40.17)
        self.assertLess(3 * (expected("D")["point"] - .01 - 40) - .50, 0)
        self.assertGreaterEqual(3 * (expected("D")["point"] - 40) - .50, 0)
        self.assertEqual(expected("E")["verdict"], "unknown")
        self.assertEqual(expected("F")["held_cash"], 100.75)
        self.assertEqual(expected("F")["held_cash"], items["F"]["profile"]["limits"]["cash"])

    def test_benchmark_is_separate_from_human_observations(self):
        x = invoke("pilot", "--rounds", 3)
        self.assertTrue(x["paper_only"] and x["synthetic"])
        self.assertEqual(x["human_observations"], 0)
        self.assertIsNone(x["human_time_saved_ms"])
        self.assertEqual(x["rounds"], 3)
        for group in x["technical"]["modes"].values():
            self.assertEqual((group["blocked_cases"], group["within_cases"], group["unknown_cases"]), (3, 2, 1))
            self.assertEqual(group["missed_blocks"], 0)
            self.assertEqual(group["false_blocks"], 0)
            self.assertEqual(group["omissions"], 0)
            self.assertEqual(group["wrong_net"], 0)
            self.assertEqual(group["wrong_cause"], 0)
            self.assertGreater(group["median_ms"], 0)
            self.assertTrue(group["complete"])
        self.assertFalse(any(self.d.iterdir()))

    def test_controlled_bad_answers_count_omissions_false_alarms_and_time(self):
        from pilot import aggregate

        rows = [
            dict(mode="without", case="A", verdict="blocked", cause="cash", net=12, elapsed_ms=11000),
            dict(mode="without", case="C", verdict="within", cause="none", net=5, elapsed_ms=34000),
            dict(mode="without", case="E", verdict="unknown", cause="missing", net=None, elapsed_ms=22000),
            dict(mode="without", case="D", verdict="omit", cause="omit", net=None, elapsed_ms=12000),
            dict(mode="with", case="F", verdict="within", cause="none", net=8, elapsed_ms=3000),
        ]
        x = aggregate(rows)
        no = x["modes"]["without"]
        self.assertEqual((no["missed_blocks"], no["false_blocks"], no["omissions"]), (2, 1, 1))
        self.assertEqual((no["dangerous_passes"], no["wrong_net"], no["unknown_cases"]), (1, 2, 1))
        self.assertEqual(no["median_ms"], 17000)
        self.assertEqual(x["modes"]["with"]["median_ms"], 3000)
        self.assertIsNone(x["modes"]["with"]["miss_rate"])
        self.assertIsNone(x["median_difference_ms"])
        self.assertFalse(x["complete"])
        self.assertFalse(no["passed"])

    def test_missing_and_empty_evidence_never_pass(self):
        from pilot import aggregate
        for items in ([], [dict(mode="with", case="E", verdict="unknown", cause="missing", net=None, elapsed_ms=500)]):
            a = aggregate(items)
            self.assertFalse(a["complete"])
            self.assertIsNone(a["median_difference_ms"])
            self.assertTrue(all(not m["passed"] for m in a["modes"].values()))
            self.assertIsNone(a["modes"]["without"]["median_ms"])
            self.assertIsNone(a["modes"]["without"]["false_rate"])

    def test_strict_anonymous_scoring_rejects_free_text_and_invalid_numbers(self):
        row = dict(mode="without", case="A", verdict="within", net=11, cause="none", elapsed_ms=5500)
        path = self.d/"test.json"
        for extra in ({"notes": "unwanted"}, {"name": "X"}, {"case": "AAA"}, {"mode": "external"},
                      {"cause": "random"}, {"verdict": "buy"}, {"elapsed_ms": -1}, {"net": "9"},
                      {"elapsed_ms": True}, {"elapsed_ms": 0}):
            with self.assertRaises(Problem):
                invoke("pilot-score", "--answers", write_json(path, [{**row, **extra}]))
        data = invoke("pilot-score", "--answers", write_json(path, [row]))
        self.assertFalse(data["verified_human_trial"])
        self.assertNotIn(str(path), json.dumps(data))
        self.assertNotIn("elapsed_ms", json.dumps(data))
        self.assertNotIn("observations", data)
        self.assertEqual(data["summary"]["modes"]["without"]["n"], 1)

    def test_exercise_pack_is_static_and_does_not_save_replies(self):
        folder = self.d/"kit"
        got = invoke("pilot", "--rounds", 1, "--out", folder)
        self.assertEqual(got, strictly_json(folder/"pilot.json"))
        for name in ("sans", "avec"):
            self.assertEqual(len(list((folder/name).glob("*.html"))), 6)
            for key in "ABCDEF":
                html = (folder/name/(key+".html")).read_text(encoding="utf-8")
                self.assertIn("Exercice "+key, html)
                self.assertIn("0,25 %", html)
                self.assertIn("Fiscalité personnelle exclue", html)
        for file in folder.rglob("*.html"):
            html = file.read_text(encoding="utf-8").lower()
            self.assertNotIn("<script", html)
            self.assertNotIn("<form", html)
            self.assertNotIn("src=", html)
        self.assertIn("Aucun essai humain", (folder/"pilot.html").read_text(encoding="utf-8"))
        self.assertIn("BLOCK", (folder/"avec"/"B.html").read_text(encoding="utf-8"))
        self.assertNotIn("BLOCK", (folder/"sans"/"B.html").read_text(encoding="utf-8"))
        self.assertFalse(list(folder.rglob("*sqlite*")))
        with self.assertRaises(Problem):
            invoke("pilot", "--rounds", 1, "--out", folder)
        with self.assertRaises(Problem):
            invoke("pilot", "--rounds", 0)


class Distribution(Local):
    def pair(self):
        import contextlib
        import io
        import package

        folder = self.d/"release"
        with contextlib.redirect_stdout(io.StringIO()):
            package.build(folder)
        return folder

    def test_exact_local_pair_fresh_destination_and_no_foreign_files(self):
        from release_check import verify_pair
        from package import FILES, contents

        folder = self.pair()
        self.assertEqual(verify_pair(folder, self.d/"clean"),
                         {"trade-replay": len(FILES), "trade-replay-lab": len(contents())})
        self.assertTrue((self.d/"clean"/"trade-replay"/"scripts"/"run.py").is_file())
        with self.assertRaises((ValueError, FileExistsError)):
            verify_pair(folder, self.d/"clean")
        (folder/"private.sqlite3").write_bytes(b"synthetic test sentinel")
        with self.assertRaises(ValueError):
            verify_pair(folder, self.d/"another")

    def test_recomputed_manifest_does_not_authorize_unexpected_or_edited_content(self):
        import hashlib
        from zipfile import ZipFile
        from release_check import verify_pair

        folder = self.pair()
        target = folder/"trade-replay.zip"
        manifest = folder/"SHA256SUMS.txt"
        with ZipFile(target) as src:
            originals = {k: src.read(k) for k in src.namelist()}
        for name in ("trade-replay/scripts/run.py", "trade-replay/private.sqlite3", "../escaped.txt"):
            with ZipFile(target, "w") as out:
                for k, buf in {**originals, name: b"bad"}.items():
                    out.writestr(k, buf)
            old = manifest.read_text(encoding="utf-8").splitlines()[1]
            manifest.write_text(hashlib.sha256(target.read_bytes()).hexdigest()+"  "+target.name+"\n"+old+"\n",
                                encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_pair(folder, self.d/"wrong")
            self.assertFalse((self.d/"escaped.txt").exists())
            self.assertFalse((self.d/"wrong").exists())

    def test_missing_manifest_line_and_untrusted_legacy_never_open(self):
        from release_check import verify_pair, unpack_legacy
        folder = self.pair()
        (folder/"SHA256SUMS.txt").write_text("", encoding="utf-8")
        with self.assertRaises(ValueError):
            verify_pair(folder, self.d/"output")
        for version in ("0.4.0", "0.5.0", "unknown"):
            with self.assertRaises(ValueError):
                unpack_legacy(folder, version, self.d/"output")
        self.assertFalse((self.d/"output").exists())

    def test_ledger_lost_duplicated_or_rewritten_cases_fail_even_if_counts_match(self):
        from release_check import compare_ledgers
        from copy import deepcopy
        source = dict(version="a", closed=["A"], open=["B"], cancelled=[], rejected=["C"], revised=[],
                      head="h", balance={"amount": 36}, events=3,
                      history=[dict(id=k, action="reject" if k == "C" else "accept") for k in "ABC"])
        current = deepcopy(source)
        current["version"] = "b"
        self.assertEqual(compare_ledgers(source, current), 3)
        for changes in (dict(open=[]), dict(closed=["B"]), dict(balance={"amount": 37}),
                        dict(rejected=["D"]), dict(history=list(reversed(source["history"]))), dict(head="k")):
            with self.assertRaises(ValueError):
                compare_ledgers(source, {**current, **changes})
        duplicate = {**source, "open": ["A"]}
        with self.assertRaises(ValueError):
            compare_ledgers(duplicate, duplicate)

    def test_load_compares_each_instrument_and_total_paths(self):
        from release_check import verify_batch
        summary = dict(states={"BLOCK": 2}, simulated=2, paths=200)
        rows = [dict(symbol=x, state="BLOCK", paths="100") for x in ("X", "Y")]
        self.assertEqual(verify_batch(["Y", "X"], rows, summary, 100), 2)
        for broken in (rows[:1], rows*2, [rows[0], rows[0]], [rows[0], dict(rows[1], paths=99)]):
            with self.assertRaises(ValueError):
                verify_batch(["X", "Y"], broken, summary, 100)
        with self.assertRaises(ValueError):
            verify_batch(["X", "Y"], rows, {**summary, "paths": 199}, 100)


class EvidenceIntegrity(Local):
    def setUp(self):
        super().setUp()
        w, p = example_window()
        d = outcome(w, p, paths=100, validation=0)["history"]["trades"][0]["date"]
        self.doc = outcome(w, p, paths=100, validation=100, history_profiles={d: dated(d)})

    def rejected(self, *changes):
        from copy import deepcopy
        from engine import verify_report
        from test_p2 import restamp
        verify_report(self.doc)
        for change in changes:
            doc = deepcopy(self.doc)
            change(doc["history"])
            with self.subTest(change=change), self.assertRaises(Problem):
                verify_report(restamp(doc))

    def test_reject_inconsistent_counts_assumptions_and_omissions(self):
        self.rejected(lambda h: h.update(n=50),
                      lambda h: h.update(positive_net=1),
                      lambda h: h.update(mean_net=10),
                      lambda h: h["assumptions"]["costs"].update(per_base=3.0),
                      lambda h: h["omissions"].pop(),
                      lambda h: h["fundable"].update(n=49),
                      lambda h: h["fundable"].update(excluded=0),
                      lambda h: h["fundable"].update(primary={}),
                      lambda h: h["fundable"].update(win_rate=1.5))

    def test_included_day_needs_real_matching_evidence_and_unaltered_costs(self):
        from financing import summarize_cases
        def tamper(field, value):
            def mutation(h):
                view = h["fundable"]
                view["cases"][0][field] = value
                view.update(summarize_cases(view["cases"]))
            return mutation
        self.rejected(tamper("net", 400), tamper("known_at", "2099-12-31T12:00"), tamper("signal_volume", "zero"),
                      tamper("date", "1999-12-31"), tamper("exit", 900), tamper("gross", 550),
                      lambda h: h["fundable"]["cases"][0]["limits"].update(cash=0),
                      lambda h: h["fundable"]["cases"][0]["costs"].update(minimum_quote=99),
                      lambda h: h["fundable"]["cases"][0]["basis"]["fees"].update(consulted_on="2099-12-31"),
                      lambda h: h["fundable"]["cases"][0]["open_check"].update(held_cash=0))

    def test_history_scores_bound_to_dates_and_unrounded_outcomes(self):
        from validation import assess
        def shifted(h):
            v = h["validation"]
            v["observations"][-1]["date"] = "2099-12-31"
            v["assessment"] = assess(v["observations"])
        self.rejected(shifted, lambda h: h["trades"][0].update(net=100),
                      lambda h: h["validation"].update(paths_per_case=1),
                      lambda h: h["trades"].reverse())


class ProtocolEdges(Local):
    def test_pilot_targets_and_balance(self):
        from pilot import cases, aggregate, expected
        self.assertEqual(len({expected(k)["net"] for k in cases()}), 6)
        rows = [dict(mode=m, case=k, verdict=a["verdict"], cause=a["cause"], net=a["net"],
                     elapsed_ms=11000 if m == "without" else 6000)
                for k in cases() for a in [expected(k)] for m in ("without", "with")]
        balanced = aggregate(rows)
        self.assertEqual(balanced["median_difference_ms"], 5000)
        self.assertTrue(balanced["equal_counts"])
        for group in balanced["modes"].values():
            self.assertEqual(group["case_counts"], dict.fromkeys("ABCDEF", 1))
            self.assertEqual(group["miss_rate"], 0)
            self.assertEqual(group["false_rate"], 0)
        self.assertFalse(aggregate(rows+[rows[0]])["equal_counts"])

    def test_time_risk_and_unknown_omitted_misclassified(self):
        from pilot import aggregate
        rows = [dict(mode="with", case="E", verdict="within", cause="none", net=5, elapsed_ms=1200),
                dict(mode="with", case="B", verdict="unknown", cause="omit", net=None, elapsed_ms=3000)]
        a = aggregate(rows)["modes"]["with"]
        self.assertEqual((a["unknown_resolved"], a["missed_blocks"], a["omissions"]), (1, 1, 1))
        self.assertEqual(a["dangerous_passes"], 0)
        self.assertFalse(a["passed"])
        self.assertEqual(a["miss_rate"], 1)

    def test_small_positive_outcome_keeps_the_same_label(self):
        from simulation import observed_value
        self.assertEqual(observed_value(1e-14), 0)
        self.assertEqual(observed_value(-1e-14), 0)
        self.assertGreater(observed_value(2e-8), 0)
        self.assertLess(observed_value(-2e-8), 0)

    def test_study_excludes_unregistered_dates_and_traces_bad_first_or_last_day(self):
        from protocol import specification
        from study import evaluate
        days = example_window()[0].prior
        plan = specification(sample_plan(), days[0][0], days[19][0], days[21][0], days[-1][0], 100, 19, demo=True)
        with self.assertRaises(Problem):
            evaluate(plan, days, "synthetic", {}, set())
        result = evaluate(plan, days[1:20]+days[21:-1], "synthetic", {days[-1][0]: "duplicate"}, set())
        self.assertIn("invalid_sessions", result["assessment"]["issues"])
        self.assertIn("coverage_gap", result["assessment"]["issues"])
        self.assertEqual(result["development"]["calendar"]["missing"], 1)
        self.assertEqual(result["reserved"]["calendar"]["missing"], 1)
        self.assertFalse(result["assessment"]["favorable"])

    def test_we_cannot_use_an_old_or_tampered_protocol_again(self):
        from protocol import specification, registry
        from common import packed, digest
        plan = specification(sample_plan(), "2024-12-09", "2025-01-03", "2025-01-06", "2025-02-28", 100, 19)
        key = digest(plan)
        plan["seed"] += 1
        with registry(self.d, create=True) as (db, _):
            db.execute("INSERT INTO plans VALUES (?,?)", (key, packed(plan)))
        path = self.d/"unread.csv"
        path.write_text("invalid", encoding="utf-8")
        with self.assertRaises(Problem):
            invoke("study-run", "--registry", self.d, "--bars", path, "--id", key, "--out", self.d/"fresh")
        self.assertFalse((self.d/"fresh").exists())


class IndependentCheck(Local):
    def test_controlled_decimal_signals_and_budget_boundaries(self):
        from check_p4 import reference, controls
        w, p = example_window()
        rows = reference(w.prior)
        self.assertEqual(len(rows), 49)
        a = controls(w, p, rows)
        self.assertEqual(a["theoretical"], 49)
        self.assertEqual(a["zero"], 0)
        self.assertEqual(a["above"], 49)
        self.assertEqual(a["cash_below"], 0)
        self.assertEqual(a["risk_below"], 0)
        self.assertEqual(a["daily_below"], 0)
        self.assertEqual(a["at_limit"], 49)
        self.assertTrue(0 < a["positive"] < 49)


class ProvenanceViews(Local):
    def test_isolate_synthetic_snapshot_and_show_dated_cash_flow(self):
        from batch import compact
        from report import html_report
        from engine import verify_report
        w, p = example_window()
        d1, d2, d3 = (x["date"] for x in assessed(w, p)["trades"][:3])
        profiles = {d1: dated(d1), d2: dated(d2, cash=0), d3: dated(d3)}
        profiles[d3]["known_at"] = d3+"T16:00"
        doc = outcome(w, p, paths=100, validation=100, history_profiles=profiles)
        verify_report(doc)
        detail = html_report(doc)
        self.assertIn("Profils de financement fictifs", detail)
        self.assertIn("Détail des 3 profils datés", detail)
        self.assertIn(d1, detail)
        self.assertIn("profil connu après le signal", detail)
        self.assertIn("USD par EUR", detail)
        self.assertIn("Débit maximal", detail)
        self.assertIn("plafond de perte", detail)
        self.assertNotIn("<script", detail)
        record = compact(doc, "LOCAL")
        self.assertEqual(record["fundable_signals"], 1)
        self.assertEqual(record["fundable_excluded"], 48)
        self.assertTrue(record["fundable_synthetic"])

    def test_evaluator_keeps_each_symbol_and_separate_funding_denominators(self):
        import csv
        from evaluate import evaluate
        from test_sources import ScanAndForecast
        chart = ScanAndForecast().make_chart()
        v = chart["chart"]["result"][0]
        settings = sample_plan()
        a = ("FICT", write_json(self.d/"a.json", chart), settings["profile"], settings["date"], True)
        b = ("OTHER", self.d/"b.json", *a[2:])
        v["meta"]["symbol"] = "OTHER"
        write_json(b[1], chart)
        seed = evaluate([a], 100, self.d/"view")
        self.assertTrue(seed["summary"]["rows"])
        day = seed["summary"]["first"]
        output = self.d/"walk"
        result = evaluate([(*a, {day: dated(day)}), b], 100, output)
        self.assertEqual(result["summary"]["rows"], seed["summary"]["rows"]*2)
        self.assertEqual(result["summary"]["dates"], seed["summary"]["dates"])
        self.assertFalse(result["assessment"]["favorable"])
        with (output/"walk.csv").open(encoding="utf-8-sig", newline="") as f:
            data = list(csv.DictReader(f))
        self.assertEqual(len(data), result["summary"]["rows"])
        self.assertEqual([x["symbol"] for x in data if x["fundable"] == "True"], ["FICT"])
        self.assertTrue(all(x["fundable_net"] == "" for x in data if x["symbol"] == "OTHER"))
        self.assertTrue(all(x["fundable_synthetic"] == "True" for x in data))
        self.assertEqual(len(result["metrics"]), 2)
        self.assertEqual(result["metrics"][1]["fundable"]["n"], 0)

    def test_skill_and_lab_include_all_local_protocols_without_real_material(self):
        from package import contents
        files = contents()
        for source in (SKILL/"references"/"VALIDATION.md", ROOT/"tools"/"release_check.py",
                       ROOT/"tools"/"check_p4.py", SKILL/"scripts"/"protocol.py"):
            self.assertIn(source.relative_to(ROOT).as_posix(), files)
        self.assertTrue(all(not k.endswith((".sqlite3", ".csv", ".db", ".xlsx", ".zip")) for k in files))
