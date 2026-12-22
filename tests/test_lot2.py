"""Lot 2. Generated inputs only. No account, external request or user journal."""
import csv
import json
from dataclasses import replace
from copy import deepcopy

from base import Local
from batch import run as run_batch
from common import Problem, digest
from engine import Profile, load_window, outcome, verify_report
from evidence import events
from report import html_report
from market import BAR_COLS, csv_window
from sample import days_before, example_window, sample_bars, sample_plan
from test_p2 import DAY, UP, PaperCase, csv_file, eligible, invoke, write_json
from tape import capsule
from test_p5 import notice, schedule
from tracking import rejection_details


class RejectionContext(PaperCase):
    def test_r05_collective_veto_and_amounts_survive_a_release_and_a_favorable_replay(self):
        first, next_plan = eligible("FIRST"), eligible("SECOND")
        hold = self.record(first)
        path = write_json(self.d/"next.json", next_plan)
        card = invoke("card", "--report", path, "--journal", self.book)
        self.assertEqual(card["blocks"], ["basket_cash", "basket_daily_budget"])
        with self.assertRaises(Problem):
            self.record(next_plan)
        refused = self.record(next_plan, action="reject", notes=("--reason", "risk"))
        self.assertEqual(refused["balance"], hold["balance"])
        self.assertEqual((refused["plan"]["state"], refused["plan"]["blocks"]), ("BLOCK", card["blocks"]))
        context = refused["plan"]["decision_context"]
        self.assertEqual((context["head"], context["events"]), (hold["head"], 1))
        self.assertEqual((context["individual_state"], context["individual_blocks"]), ("PAPER", []))
        self.assertEqual(context["state_with_journal"], "BLOCK")
        self.assertEqual(context["projection"], card["projection"])
        self.assertEqual(context["projection"]["cash_shortfall"], 126.867515)
        self.assertEqual(context["projection"]["daily_overshoot"], 11.588434)
        self.cancel(first)
        args = ("--journal", self.book, "--id", next_plan["id"])
        bars = csv_file(self.d/"after", [("10:15", UP)], "SECOND")
        for extra in ((), ("--record",)):
            replay = invoke("replay-reject", *args, "--bars", bars, "--through", DAY+"T10:20", *extra)
            self.assertEqual((replay["category"], replay["classification"]), ("rule", "favorable"))
            self.assertEqual(replay["decision_context"], context)
            self.assertTrue(replay["budget_breach"])
            self.assertFalse(replay["booked"])
            self.assertEqual(replay["balance"]["held_cash"], 0)
        coach = invoke("coach", "--intent", "followup", *args)["answer"]
        for cmd, opt, period in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
            folder = self.d/cmd
            report = invoke(cmd, opt, period, "--journal", self.book, "--out", folder)
            row, = report["rejected"]
            self.assertEqual(row["decision_context"], context)
            self.assertEqual((row["category"], row["blocks"], row["booked"]), ("rule", card["blocks"], False))
            self.assertEqual(report["currencies"], {})
            self.assertEqual(report["rejection_categories"]["rule"], 1)
            self.assertEqual(report["incidents"][0]["rule"], "refused_budget")
            for text in (next(folder.glob("*.html")).read_text(encoding="utf-8"), coach):
                self.assertIn("126,867515", text)
                self.assertIn("11,588434", text)

    def test_r05_use_record_time_not_previous_preview_and_exclude_replaced_hold(self):
        a, b = eligible("FIRST"), eligible("SECOND")
        self.record(a)
        path = write_json(self.d/"next.json", b)
        self.assertEqual(invoke("card", "--report", path, "--journal", self.book)["state"], "BLOCK")
        released = self.cancel(a)
        entry = self.record(b, action="reject", notes=("--reason", "user_declined"))
        detail = rejection_details(entry, None)
        self.assertEqual(detail["decision_context"]["head"], released["head"])
        self.assertEqual((detail["category"], detail["budget_breach"]), ("voluntary", False))
        other = eligible("OTHER")
        self.record(other)
        row = self.record(eligible("OTHER", seed=29), "--replaces", other["id"], action="reject", notes=())
        self.assertEqual(row["plan"]["decision_context"]["projection"]["count"], 1)
        self.assertEqual(row["plan"]["blocks"], [])
        self.assertEqual(row["balance"]["held_cash"], 0)

    def test_r05_unknown_old_or_incompatible_context_never_invents_a_choice(self):
        a = eligible("A")
        self.record(a)
        row = self.record(eligible("B", cash=800), action="reject", notes=())
        self.assertEqual(row["plan"]["decision_context"]["status"], "unavailable")
        self.assertEqual(rejection_details(row, None)["category"], "unknown")
        legacy = deepcopy(row)
        legacy["plan"].update(version="trade-replay/0.7.1", state="PAPER", blocks=[])
        del legacy["plan"]["decision_context"]
        detail = rejection_details(legacy, None)
        self.assertEqual(detail["decision_context"]["status"], "legacy_unknown")
        self.assertIsNone(detail["decision_context"]["projection"])
        self.assertIsNone(detail["budget_breach"])
        self.assertEqual(detail["category"], "unknown")
        legacy["plan"].update(state="BLOCK", blocks=["gap_budget"])
        detail = rejection_details(legacy, None)
        self.assertEqual((detail["category"], detail["budget_breach"]), ("rule", True))


class SelectedOrigins(Local):
    def setUp(self):
        super().setUp()
        self.w, self.profile = example_window()
        self.src = self.d/"bars.csv"
        self.series = list(sample_bars(size=16))
        self.raw = sample_plan()
        self.raw.pop("synthetic")
        self.raw["profile"]["lookback"] = 15

    def write(self, marker, rows=None):
        with self.src.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(BAR_COLS + ["volume", "synthetic"])
            for i, row in enumerate(self.series if rows is None else rows):
                out.writerow(("FICT", *row, marker(i, row)))

    def window(self):
        return csv_window(self.src, "FICT", self.profile.market, DAY, "10:15", 15)

    def test_r06_only_used_rows_count_and_missing_flags_require_a_declaration(self):
        self.write(lambda i, r: "false" if i == 0 else "")
        window = self.window()
        self.assertEqual(len(window.current) + sum(len(x) for _, x in window.prior), 1179)
        orig = outcome(window, self.profile, paths=100, validation=0)
        self.assertEqual(orig["provenance"], {"prices": "unknown", "assumptions": "synthetic"})
        self.write(lambda i, r: "true" if not i else "")
        again = outcome(self.window(), self.profile, paths=100, validation=0)
        self.assertEqual(again["id"], orig["id"])
        self.write(lambda i, r: "false" if i else "true")
        self.assertEqual(self.window().price_origin, "historical")
        self.write(lambda i, r: "false" if i == 100 else "")
        self.assertIn(self.window().price_origin, ("unknown", None))
        raw = dict(self.raw, synthetic=False)
        self.assertEqual(load_window(raw, self.src, "csv")[0].price_origin, "historical")
        raw["synthetic"] = True
        with self.assertRaises(Problem):
            load_window(raw, self.src, "csv")

    def test_r06_skipped_sessions_and_future_rows_cannot_supply_or_contradict_origin(self):
        rows = self.series[1:] + [(DAY, "10:15", 1, 1, 1, 1, 1)]
        first = self.series[0][0]
        self.write(lambda i, r: "true" if r[0] == first or r[1:] == rows[-1][1:] else "false", rows)
        w = self.window()
        self.assertEqual(w.price_origin, "historical")
        self.assertIn(first, w.skipped)
        self.write(lambda i, r: "true" if i == 100 else "false")
        with self.assertRaises(Problem):
            self.window()

    def test_r06_batch_uses_same_window_even_when_no_signal_is_replayed(self):
        manifest = self.d/"manifest.csv"
        profiles = write_json(self.d/"profiles", {"demo": self.raw["profile"]})
        for i, at in enumerate(("10:15", "10:05")):
            manifest.write_text(f"symbol,profile,date,at\nFICT,demo,{DAY},{at}\n", encoding="utf-8")
            self.write(lambda j, row: "false" if j == 0 else "")
            folder = self.d/str(i)
            data = run_batch(self.src, manifest, profiles, folder, paths=100)
            self.assertEqual(data["price_origins"], {"unknown": 1})
            self.assertEqual(data["assumption_origins"], {"synthetic": 1})
            with (folder/"results.csv").open(encoding="utf-8-sig") as src:
                row, = csv.DictReader(src)
            self.assertEqual((row["price_origin"], row["assumption_origin"]), ("unknown", "synthetic"))
            self.assertEqual(row["state"], "WAIT" if i else "BLOCK")

    def test_r06_study_uses_metadata_from_complete_sessions_only(self):
        from study import read_sessions
        dates = sorted({row[0] for row in self.series})
        plan = dict(symbol="FICT", train_from=dates[0], train_through=dates[7],
                    test_from=dates[8], test_through=DAY, profile_input=self.raw)
        with self.src.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(BAR_COLS + ["volume", "synthetic", "price_unit", "adjustment"])
            for i, row in enumerate(self.series[1:]):
                if row[0] in (dates[0], DAY):
                    out.writerow(("FICT", *row, "true", "GBP", ""))
                else:
                    out.writerow(("FICT", *row, "" if i == 125 else "false", "USD", "split_adjusted"))
        rows, origin, bad, issues = read_sessions(self.src, plan, self.profile)
        self.assertEqual(len(rows), 15)
        self.assertEqual(bad, {dates[0]: "incomplete", DAY: "incomplete"})
        self.assertEqual((origin, issues), ("unknown", {"origin_unknown"}))
        self.raw["synthetic"] = False
        self.assertEqual(read_sessions(self.src, plan, self.profile)[1::2], ("historical", set()))
        self.raw["synthetic"] = True
        with self.assertRaises(Problem):
            read_sessions(self.src, plan, self.profile)

    def test_r06_batch_invalid_symbol_cannot_silently_truncate_a_group(self):
        manifest = self.d/"manifest.csv"
        profiles = write_json(self.d/"profiles", {"demo": self.raw["profile"]})
        manifest.write_text(f"symbol,profile,date,at\nFICT,demo,{DAY},10:15\n", encoding="utf-8")
        self.write(lambda i, r: "false")
        with self.src.open("a", encoding="utf-8") as stream:
            stream.write(f",{DAY},10:16,1,1,1,1,1,false\n")
        with self.assertRaises(Problem):
            run_batch(self.src, manifest, profiles, self.d/"bad", paths=100)

    def daily(self, mode, *flags, source="https://example.invalid/calendar", start="2025-01-01"):
        dates = days_before(DAY, 24) + [DAY]
        with self.src.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream)
            out.writerow("symbol date open high low close volume price_unit adjustment synthetic".split())
            for i, d in enumerate(dates):
                value = 102 if d == DAY else 100
                mark = "true" if i == 0 else mode
                if mode == "mixed":
                    mark = "true" if i % 2 else "false"
                if mode == "partial":
                    mark = "false" if i == 3 else ""
                out.writerow(("FICT", d, *([value]*4), 200 if d == DAY else 100, "USD", "split_adjusted", mark))
        cal = write_json(self.d/"calendar", dict(source=source, as_of="2025-01-01",
                                                start=start, through=DAY, closed=[]))
        target = self.d/("result-"+mode+"".join(flags))
        data = invoke("daily", "--bars", self.src, "--through", DAY, "--calendar", cal, "--out", target, *flags)
        with (target/"daily.csv").open(encoding="utf-8-sig") as src:
            row, = csv.DictReader(src)
        return row, data

    def test_r06_synthetic_calendar_is_disclosed_even_if_incomplete(self):
        row, summary = self.daily("false", source="SYNTHETIC", start=DAY)
        self.assertEqual(row["calendar_status"], "partial")
        self.assertEqual((row["price_origin"], row["assumption_origin"]), ("historical", "synthetic"))
        self.assertEqual(row["status"], "EXERCISE")
        self.assertTrue(summary["synthetic"])

    def test_r06_daily_exercises_unknown_and_contradictions_never_issue_ordinary_watch(self):
        for mode, status, origin in (("true", "EXERCISE", "synthetic"), ("false", "WATCH", "historical"),
                                     ("mixed", "INVALID", "conflict"), ("partial", "REVIEW", "unknown")):
            with self.subTest(mode=mode):
                row, summary = self.daily(mode)
                self.assertEqual((row["status"], row["price_origin"]), (status, origin))
                self.assertEqual(summary["status"], {status: 1})
                self.assertEqual(summary["price_origins"], {origin: 1})
                self.assertTrue(summary["paper_only"])
                if mode in ("true", "false"):
                    self.assertEqual(row["assumption_origin"], "declared")
                    self.assertEqual(summary["synthetic"], mode == "true")
                    self.assertEqual(row["patterns"], "breakout")
        self.assertEqual(self.daily("partial", "--historical")[0]["status"], "WATCH")
        self.assertEqual(self.daily("false", "--synthetic")[0]["status"], "INVALID")


class Cutoff(Local):
    def feed(self, rows, columns="symbol published collected_at kind title source timezone"):
        path = self.d/"news.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(columns.split())
            out.writerows(rows)
        return path

    @staticmethod
    def line(pub="10:00", collected="10:01", kind="halt", zone="America/New_York", title="Example"):
        def time(value):
            return value if not value or value.startswith(DAY) else DAY+" "+value
        return ["FICT", time(pub), time(collected), kind, title, "https://example.invalid/test", zone]

    def replay(self, rows):
        doc = outcome(*example_window(), event_path=self.feed(rows), paths=100, validation=0)
        return verify_report(doc)

    def test_r07_publication_and_collection_before_cut_in_both_timezones(self):
        for zone, start, end in (("America/New_York", "10:00", "10:15"),
                                 ("Europe/Brussels", DAY+"T16:00+01:00", DAY+"T16:15+01:00")):
            visible = self.replay([self.line(start, end, zone=zone)])
            self.assertIn("halt", visible["blocks"])
            self.assertEqual(visible["evidence"]["items"][0]["published"], DAY+" 10:00")
            late = self.replay([self.line(start, end.replace(":15", ":45"), zone=zone)])
            self.assertNotIn("halt", late["blocks"])
            self.assertIn("no_feed", late["cautions"])
            self.assertEqual(late["evidence"]["items"], [])
            self.assertIsNone(late["evidence"]["halt_on_date"])

    def test_r07_csv_and_calendar_use_the_same_inclusive_cutoff(self):
        from test_p5 import cut
        for zone, hour, offset in (("America/New_York", "10", "-05:00"), ("Europe/Brussels", "16", "+01:00")):
            published = f"{DAY}T{hour}:00{offset}"
            for minute in ("00", "14", "15", "16", "45"):
                collected = f"{DAY}T{hour}:{minute}{offset}"
                doc = self.replay([self.line(published, collected, zone=zone)])
                agenda = cut(schedule(notice(status="published", kind="halt", timezone=zone, scheduled_for=None,
                                             published_at=published, announced_at=published, collected_at=collected)))
                self.assertEqual(doc["evidence"]["halt_on_date"], agenda["halt_on_date"])
                self.assertEqual("halt" in doc["blocks"], minute <= "15")

    def test_r07_first_collection_is_stable_across_order_duplicates_and_late_copies(self):
        first = self.line("10:03", "10:04", kind="news")
        again = self.line("10:03", "10:12", kind="news")
        late = self.line("10:03", "10:16", kind="news")
        two = self.line("10:03", "10:05", title="Different")
        a = self.replay([first, two])
        self.assertEqual(a["evidence"]["by_kind"], {"news": 1, "halt": 1})
        self.assertEqual(a, self.replay([late, again, two, first, first]))
        self.assertEqual(a, self.replay([two, first, again, late]))

    def test_r07_hidden_rows_change_neither_sealed_evidence_nor_id(self):
        for visible in ([], [self.line(kind="news")]):
            before = self.replay(visible)
            for hidden in (self.line("10:16", "10:17"), self.line("10:00", "10:45"),
                           self.line("11:00", "", title="FUTURE")):
                after = self.replay([hidden, *visible])
                self.assertEqual(before, after)
                self.assertIsNone(after["evidence"].get("excluded_future"))
                self.assertNotIn("FUTURE", html_report(after))
        diagnostic = invoke("events", "--events", self.feed([self.line(collected="10:45")]),
                            "--plan", write_json(self.d/"plan", sample_plan()))
        self.assertEqual(diagnostic["excluded_future"], 1)
        self.assertEqual(diagnostic["status"], "future_only")

    def test_r07_missing_collection_is_explicit_and_never_proves_a_halt(self):
        x = self.replay([self.line(collected="")])
        self.assertIn("collection_unknown", x["cautions"])
        self.assertIn("no_feed", x["cautions"])
        self.assertNotIn("halt", x["blocks"])
        self.assertEqual(x["evidence"]["items"], [])
        self.assertIsNone(x["evidence"]["halt_on_date"])
        mixed = self.replay([self.line(kind="news"), self.line(collected="")])
        self.assertEqual(len(mixed["evidence"]["items"]), 1)
        self.assertIn("collection_unknown", mixed["cautions"])
        self.assertIn("collecte", html_report(mixed).lower())

    def test_r07_invalid_time_offset_order_and_unrecognized_columns_rejected(self):
        for bad in (self.line("10:10", "10:09"), self.line(DAY+"T10:00+01:00", "10:10"),
                    self.line("10:00", "10:10", zone="Not/A_Zone")):
            with self.assertRaises(Problem):
                self.replay([bad])
        path = self.feed([], columns="symbol published received_at kind title source")
        with self.assertRaises(Problem):
            events(path, "FICT", DAY, "10:15")
        for day in ("2025-03-09", "2025-11-02"):
            at = "02:30" if day.endswith("03-09") else "01:30"
            line = self.line()
            line[1] = day+" "+at
            with self.assertRaises(Problem):
                events(self.feed([line]), "FICT", DAY, "10:15", "America/New_York")

    def test_r07_sealed_collection_and_hidden_halt_are_checked_on_reload(self):
        rows = [self.line(title="HALT_EARLIER_IN_FEED")]
        rows.extend(self.line("10:02", "10:03", kind="news", title=str(i)) for i in range(25))
        doc = self.replay(rows)
        self.assertIn("halt", doc["blocks"])
        self.assertEqual(len(doc["evidence"]["items"]), 20)
        page = html_report(doc)
        self.assertEqual(page.count("HALT_EARLIER_IN_FEED"), 1)
        self.assertIn(DAY+"T10:01-05:00", page)
        doc["evidence"]["items"][0]["collected_at"] = DAY+"T10:45-05:00"
        doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
        with self.assertRaises(Problem):
            verify_report(doc)


class PortableDecision(Local):
    def test_r08_enforce_public_categories_and_no_budget_or_report_identity(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=0)
        tape = capsule(w, p, report=doc)
        self.assertEqual(tape["schema"], "trade-bars/4")
        self.assertEqual(tape["source_decision"], {"blocks": ["loss_limit", "stress_budget", "negative_net"],
                                                   "paths": 100, "seed": doc["model"]["seed"]})
        self.assertIsNone(capsule(w, p)["source_decision"])
        payload = json.dumps(tape)
        for key in ("quantity", "cash", "limits", "funding", "capital_base", "risk", "reserve", "exposure",
                    "price_origin", "journal", "evidence", "state", "id", "account", "daily_remaining"):
            self.assertNotIn('"'+key+'"', payload)
        self.assertNotIn(doc["id"], payload)
        self.assertNotIn("https:", payload)

    def test_r08_no_attaching_unrelated_or_modified_decision(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=0)
        with self.assertRaises(Problem):
            capsule(replace(w, symbol="OTHER"), p, report=doc)
        with self.assertRaises(Problem):
            capsule(w, replace(p, capital_base=1), report=doc)
        doc["blocks"].append("UNTRUSTED")
        with self.assertRaises(Problem):
            capsule(w, p, report=doc)

    def test_r08_tape_cannot_relabel_source_clock_or_skipped_sessions(self):
        w, p = example_window()
        doc = outcome(w, p, paths=100, validation=0)
        for change in (dict(timing="stale"), dict(last_closed="10:20"), dict(skipped={"2025-01-01":"duplicate"})):
            with self.subTest(change=change), self.assertRaises(Problem):
                capsule(replace(w, **change), p, report=doc)

    def test_r08_tape_preserves_calendar_origin_without_exporting_its_sources(self):
        raw = sample_plan()["profile"]
        raw["synthetic"] = False
        for key in ("savings", "basis"):
            raw.pop(key, None)
        raw["market"].pop("calendar", None)
        p = Profile.parse(raw)
        w = replace(example_window()[0], market=p.market, price_origin="historical")
        doc = outcome(w, p, paths=100, validation=0, event_calendar=schedule(notice()))
        self.assertTrue(doc["synthetic"])
        tape = capsule(w, p, report=doc)
        self.assertEqual(tape["provenance"], {"prices": "historical", "assumptions": "synthetic"})
        self.assertNotIn("SYNTHETIC", json.dumps(tape))
        self.assertNotIn("calendar", tape)
