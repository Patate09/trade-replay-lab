"""P5 uses synthetic fixtures and immutable local snapshots. No external lookup or account."""

from copy import deepcopy
from decimal import Decimal as D
import json

from base import Local, SKILL
from common import Problem, digest, strictly_json
from pricing import BOOK, catalogue
from sample import sample_plan, example_window
from test_p2 import invoke, write_json


DAY = "2026-12-21"
NAME = "SAXO-BE-NASDAQ-BRONZE"


def proposed():
    book = deepcopy(catalogue())
    row = next(x for x in book["equity"] if x["id"] == NAME)
    row["fee"]["minimum_quote"] = 2
    return book


class FeeMaintenance(Local):
    def setUp(self):
        super().setUp()
        self.active = BOOK.read_bytes()
        self.mark = digest(catalogue())
        self.base = ("fee-review", "--as-of", DAY)

    def tearDown(self):
        self.assertEqual(self.active, BOOK.read_bytes())
        self.assertEqual(self.mark, digest(catalogue()))
        super().tearDown()

    def test_deadlines_per_source_and_no_write(self):
        doc = invoke(*self.base)
        self.assertEqual(len(doc["sources"]), 37)
        self.assertEqual(doc["counts"]["schedules"], 394)
        self.assertFalse(doc["changes"])
        self.assertTrue(doc["paper_only"] and doc["private"])
        self.assertFalse(doc["activated"] or doc["automated"])
        self.assertFalse(list(self.d.iterdir()))
        saxo = doc["sources"]["SAXO-BE"]
        self.assertEqual((saxo["due"], saxo["cadence_days"]), ("2027-03-21", 90))
        self.assertEqual(doc["sources"]["BINANCE"]["due"], "2027-01-20")
        self.assertIn("unknown_end", saxo["issues"])
        self.assertEqual(sum(a["tariffs"] for a in doc["sources"].values()), 394)

    def test_fee_guide_matches_all_local_source_records_and_example(self):
        from collections import Counter
        from maintenance import review
        doc = review(DAY)
        fees = (SKILL/"references"/"FEES.md").read_text(encoding="utf-8")
        self.assertIn(doc["active_digest"], fees)
        self.assertIn("2026-12-21.1", fees)
        self.assertIn("SAXO-BE-NASDAQ-BRONZE", fees)
        sources = list(doc["sources"].values())
        self.assertTrue(all(x["consulted_on"] == DAY and x["version"] == "2026-12-21.1"
                            and x["effective_until"] is None for x in sources))
        self.assertEqual(sum(x["effective_from"] is None for x in sources), 36)
        self.assertEqual(Counter(x["due"] for x in sources), {"2027-01-20": 22, "2027-03-21": 15})
        row = next(x for x in catalogue()["equity"] if x["id"] == NAME)
        costs = sample_plan()["profile"]["costs"]
        self.assertEqual(row["fee"]["commission_bps"], costs["commission_bps"])
        self.assertEqual(row["fee"]["minimum_quote"], costs["minimum_quote"])
        self.assertEqual(catalogue()["sources"][row["source"]]["fx_bps"], costs["fx_bps"])
        self.assertGreater(doc["sources"][row["source"]]["effective_from"], sample_plan()["date"])

    def test_minimum_diff_reprices_both_legs_and_rejects_overwrite(self):
        out = self.d/"check"
        doc = invoke(*self.base, "--demo", "--out", out)
        self.assertEqual(strictly_json(out/"review.json"), doc)
        self.assertTrue(doc["requires_review"] and doc["synthetic"])
        self.assertFalse(doc["activated"])
        self.assertEqual(len(doc["changes"]), 1)
        change = doc["changes"][0]
        self.assertEqual((change["id"], change["field"], change["before"], change["after"]),
                         (NAME, "fee.minimum_quote", 1, 2))
        self.assertEqual(doc["affected"], [NAME])
        self.assertEqual(len(doc["replays"]), 1)
        replay = doc["replays"][0]
        self.assertEqual(replay["before"]["net"], "8")
        self.assertEqual(replay["after"]["net"], "6")
        self.assertEqual(replay["delta_net"], "-2")
        self.assertEqual(replay["after"]["break_even"], "104")
        self.assertEqual(replay["before"]["break_even"], "102")
        self.assertTrue(replay["synthetic"])
        self.assertEqual(replay["quote"], "USD")
        html = (out/"review.html").read_text(encoding="utf-8")
        for term in (NAME, "minimum", "Relecture", "2027-01-20"):
            self.assertIn(term, html)
        self.assertNotIn("<script", html)
        with self.assertRaises(Problem):
            invoke(*self.base, "--demo", "--out", out)
        self.assertEqual(strictly_json(out/"review.json"), doc)

    def test_proposal_order_irrelevant_due_on_boundary_and_policy_cannot_delay(self):
        book = deepcopy(catalogue())
        book["spot"].reverse()
        policy = write_json(self.d/"policy.json", {"SAXO-BE": 10, "BINANCE": 365})
        x = invoke("fee-review", "--as-of", "2026-12-31", "--candidate", write_json(self.d/"in.json", book),
                   "--policy", policy)
        self.assertEqual(x["changes"], [])
        self.assertEqual(x["sources"]["SAXO-BE"]["status"], "due")
        self.assertEqual(x["sources"]["SAXO-BE"]["due"], "2026-12-31")
        self.assertEqual(x["sources"]["BINANCE"]["due"], "2027-03-21")
        for bad in ({"FICT": 2}, {"SAXO-BE": 0}, {"SAXO-BE": True}, {"SAXO-BE": 366}):
            with self.assertRaises(Problem):
                invoke(*self.base, "--policy", write_json(self.d/"bad.json", bad))

    def test_source_change_replays_each_dependent_tariff_and_keeps_unpriced(self):
        book = deepcopy(catalogue())
        row = book["spot"].pop(0)
        source = row["source"]
        ids = sorted(r["id"] for r in catalogue()["spot"] if r["source"] == source)
        book["sources"][source]["next_review"] = "2027-01-01"
        doc = invoke(*self.base, "--candidate", write_json(self.d/"book.json", book))
        self.assertEqual(doc["affected"], ids)
        self.assertEqual(sorted(x["tariff"] for x in doc["replays"]), ids)
        a = next(r for r in doc["replays"] if r["tariff"] == row["id"])
        self.assertIsNone(a["after"])
        self.assertIsNone(a["delta_net"])
        self.assertEqual(a["status"], "removed")
        self.assertTrue(doc["requires_review"])

    def test_user_cases_replayed_only_for_changed_tariff(self):
        book = write_json(self.d/"book.json", proposed())
        cases = [{"tariff": NAME, "quantity": 2, "entry": 50, "exit": 51.5, "tick": .01},
                 {"tariff": "BOLERO-DE", "quantity": 1, "entry": 20, "exit": 22, "tick": .01}]
        args = [*self.base, "--candidate", book, "--cases", write_json(self.d/"cases.json", cases)]
        x = invoke(*args)
        self.assertEqual(x["counts"]["unaffected_cases"], 1)
        self.assertEqual(len(x["replays"]), 1)
        a = x["replays"][0]
        self.assertEqual((a["before"]["net"], a["after"]["net"]), ("1", "-1"))
        self.assertTrue(a["sign_changed"])
        self.assertFalse(a["generated"])
        self.assertEqual(x["counts"]["sign_changes"], 1)
        for key in ("account", "memo", "path"):
            write_json(args[-1], [dict(cases[0], **{key: "X"})])
            with self.assertRaises(Problem):
                invoke(*args)

    def test_version_history_is_explicit_and_untrusted_data_fails_closed(self):
        a = self.d/"first"
        first = invoke(*self.base, "--demo", "--out", a)
        args = ("fee-review", "--as-of", "2026-12-22", "--previous", a/"review.json")
        second = invoke(*args)
        self.assertEqual(second["history"][-1]["review_id"], first["id"])
        self.assertEqual(second["history"][-1]["candidate_digest"], first["candidate_digest"])
        first["activated"] = True
        write_json(a/"review.json", first)
        with self.assertRaises(Problem):
            invoke(*args)

    def test_explicit_null_does_not_silently_discard_local_inputs(self):
        empty = write_json(self.d/"invalid.json", None)
        for path in ("candidate", "cases", "policy", "previous"):
            with self.assertRaises(Problem):
                invoke(*self.base, "--"+path, empty)

    def test_candidate_dates_and_new_sources_do_not_extend_active_deadlines(self):
        from maintenance import review
        book = deepcopy(catalogue())
        book["checked"] = "2026-12-22"
        book["sources"]["PAPER"] = dict(book["sources"]["IBKR"], url="SYNTHETIC")
        x = review("2026-12-22", book, policy={"PAPER": 1})
        self.assertNotIn("PAPER", x["sources"])
        self.assertEqual(x["candidate_sources"]["PAPER"]["status"], "due")
        self.assertTrue(any(c["field"] == "checked" for c in x["changes"]))
        self.assertEqual(x["affected"], [])
        book["sources"]["PAPER"]["url"] = None
        with self.assertRaises(Problem):
            review("2026-12-22", book)

    def test_changed_fractional_fees_replay_inventory_and_side_specific_minimums(self):
        from maintenance import review
        book = deepcopy(catalogue())
        row = next(r for r in book["spot"] if r["id"] == "BINANCE-1")
        row["maker"] = 100
        item = dict(tariff=row["id"], quantity=1, entry=100, exit=110, tick=".01", buy="maker",
                    sell="taker", buy_fee_asset="base", sell_fee_asset="quote", quantity_step=".001")
        x = review(DAY, book, cases=[item])["replays"][0]
        self.assertGreater(D(x["before"]["sell_quantity"]), D(x["after"]["sell_quantity"]))
        self.assertEqual(D(x["after"]["sell_quantity"]), D(".99"))
        y = review(DAY, book, cases=[dict(item, min_quantity=".995")])["replays"][0]
        self.assertEqual(y["status"], "unpriced")
        self.assertIsNone(y["after"])
        self.assertIsNotNone(y["before"])
        self.assertIsNone(y["delta_net"])

    def test_disallow_broken_catalogues_or_future_knowledge(self):
        for mutate in (lambda b: b["equity"].append(b["equity"][0]),
                       lambda b: b["spot"][0].update(taker=-1),
                       lambda b: b["spot"][0].update(source="NONE"),
                       lambda b: b["equity"][0]["fee"].update(minimum_quote=-5),
                       lambda b: b.update(checked="2026-12-22"),
                       lambda b: b["sources"]["IBKR"].update(url="https://example.invalid/x?token=bad"),
                       lambda b: b.update(credential="X")):
            b = proposed()
            mutate(b)
            with self.assertRaises(Problem):
                invoke(*self.base, "--candidate", write_json(self.d/"in.json", b))
        with self.assertRaises(Problem):
            invoke("fee-review", "--as-of", "2020-01-01")


def notice(**kw):
    event = dict(id="RESULTS", symbol="FICT", kind="earnings", revision=1, timezone="Europe/Brussels",
                 announced_at="2025-03-03T14:00+01:00", collected_at="2025-03-03T14:01+01:00",
                 scheduled_for="2025-03-03T17:00+01:00", published_at=None, status="scheduled", source="SYNTHETIC")
    return {**event, **kw}


def schedule(*entries):
    return dict(schema="trade-calendar/1", synthetic=True, events=list(entries))


def cut(raw):
    from agenda import snapshot
    return snapshot(raw, "FICT", "2025-03-03", "10:15", "America/New_York", "15:55")


class Announcements(Local):
    def test_missing_empty_other_or_unverifiable_never_mean_clear(self):
        for source in (None, schedule(), schedule(notice(symbol="B")),
                       schedule(notice(source=None)), schedule(notice(collected_at="2025-03-03T16:16+01:00"))):
            doc = cut(source)
            self.assertEqual(doc["status"], "unknown")
            self.assertIsNone(doc["halt_on_date"])
            self.assertEqual(doc["items"], [])
            self.assertFalse(doc["complete"])

    def test_later_release_is_invisible_to_a_previously_announced_event(self):
        a = notice()
        b = notice(revision=2, status="published", published_at="2025-03-03T17:01+01:00",
                   announced_at="2025-03-03T17:01+01:00", collected_at="2025-03-03T17:02+01:00")
        x = cut(schedule(a))
        self.assertEqual(x, cut(schedule(b, a)))
        self.assertEqual(x["counts"]["scheduled"], 1)
        self.assertEqual(x["counts"]["published"], 0)
        self.assertIsNone(x["items"][0]["published_at"])
        self.assertEqual(x["items"][0]["market_time"], "2025-03-03T11:00-05:00")
        self.assertTrue(x["items"][0]["in_window"])
        self.assertNotIn("17:01", json.dumps(x))

    def test_publication_requires_collection_and_timezone_before_or_at_cut(self):
        a = notice(status="published", kind="halt", published_at="2025-03-03T16:15+01:00",
                   collected_at="2025-03-03T16:15+01:00")
        self.assertTrue(cut(schedule(a))["halt_on_date"])
        late = dict(a, collected_at="2025-03-03T16:16+01:00")
        self.assertEqual(cut(schedule(late))["items"], [])
        self.assertIsNone(cut(schedule(notice(kind="halt")))["halt_on_date"])
        self.assertEqual(cut(schedule(dict(a, published_at="2025-03-03T16:16+01:00")))["items"], [])

    def test_postponement_cancellation_and_unconfirmed_past(self):
        a = notice(scheduled_for="2025-03-03T16:10+01:00")
        b = notice(revision=2, announced_at="2025-03-03T15:40+01:00", collected_at="2025-03-03T15:45+01:00")
        c = dict(b, revision=3, status="cancelled", announced_at="2025-03-03T15:55+01:00",
                 collected_at="2025-03-03T16:00+01:00")
        self.assertEqual(cut(schedule(a))["items"][0]["state"], "unconfirmed")
        self.assertEqual(cut(schedule(a, b))["items"][0]["state"], "scheduled")
        result = cut(schedule(b, c, a, b))
        self.assertEqual(result["counts"]["cancelled"], 1)
        self.assertEqual([x["revision"] for x in result["revisions"]], [1, 2, 3])
        self.assertFalse(result["items"][0]["in_window"])
        self.assertEqual(result, cut(schedule(a, b, c)))

    def test_bad_revision_clock_offsets_and_duplicate_conflicts_are_rejected(self):
        for src in (schedule(notice(), notice(scheduled_for="2025-03-03T16:45+01:00")),
                    schedule(notice(announced_at="2025-03-03T14:00+02:00")),
                    schedule(notice(collected_at="2025-03-03T13:59+01:00")),
                    schedule(notice(timezone="MadeUp/Unsafe")),
                    schedule(notice(status="published")), schedule(notice(kind="BUY")),
                    schedule(notice(source="https://example.invalid/path?secret=1")),
                    schedule(notice(revision=True)), schedule(notice(account="NOT_ALLOWED")),
                    schedule(notice(revision=2)),
                    schedule(notice(announced_at="2024-03-31T02:30+01:00"))):
            with self.assertRaises(Problem):
                cut(src)

    def test_ambiguous_exchange_cut_requires_resolution(self):
        from agenda import snapshot
        for d, hour in (("2025-11-02", "01:30"), ("2025-03-09", "02:30")):
            with self.assertRaises(Problem):
                snapshot(schedule(notice()), "FICT", d, hour, "America/New_York", "15:55")

    def test_null_file_invalid_rows_and_ambiguous_report_types(self):
        from engine import outcome, verify_report
        from test_p2 import restamp
        with self.assertRaises(Problem):
            invoke("calendar", "--plan", write_json(self.d/"plan.json", sample_plan()), "--file",
                   write_json(self.d/"null.json", None))
        for item in (notice(kind=[]), {"symbol": "FICT", "source": "SYNTHETIC"}):
            with self.assertRaises(Problem):
                cut(schedule(item))
        doc = outcome(*example_window(), paths=100, validation=0, event_calendar=schedule(notice()))
        doc["evidence"]["calendar"]["provided"] = 1
        with self.assertRaises(Problem):
            verify_report(restamp(doc))

    def test_synthetic_calendar_cannot_be_passed_off_as_declared(self):
        from engine import outcome, verify_report, Profile
        from unittest.mock import patch
        from test_p2 import restamp
        with patch.object(Profile, "origins", return_value={"prices": "historical", "assumptions": "declared"}):
            doc = outcome(*example_window(), paths=100, validation=0, event_calendar=schedule(notice()))
        self.assertTrue(doc["synthetic"])
        self.assertEqual(doc["provenance"]["assumptions"], "synthetic")
        self.assertIn("agenda_review", doc["cautions"])
        self.assertTrue(verify_report(doc))
        doc["provenance"]["assumptions"] = "declared"
        doc["synthetic"] = False
        with self.assertRaises(Problem):
            verify_report(restamp(doc))

    def test_integrated_halt_is_a_block_and_no_feed_stays_unknown(self):
        from engine import verify_report
        from test_p2 import restamp
        path = write_json(self.d/"events.json", schedule(notice(kind="halt", status="published",
                          published_at="2025-03-03T16:00+01:00", collected_at="2025-03-03T16:05+01:00")))
        out = self.d/"fresh"
        invoke("demo", "--event-calendar", path, "--paths", 100, "--validation", 0, "--out", out)
        doc = verify_report(strictly_json(out/"report.json"))
        self.assertIn("halt", doc["blocks"])
        self.assertIn("no_feed", doc["cautions"])
        self.assertTrue(doc["evidence"]["calendar"]["halt_on_date"])
        self.assertIn("Suspension", (out/"report.html").read_text(encoding="utf-8"))
        doc["evidence"]["calendar"]["items"][0]["published_at"] = "2026-03-03T16:00+01:00"
        with self.assertRaises(Problem):
            verify_report(restamp(doc))

    def test_cli_no_future_leak_and_html_history(self):
        out = self.d/"agenda"
        demo = invoke("calendar", "--demo", "--out", out)
        self.assertEqual(demo, strictly_json(out/"calendar.json"))
        self.assertTrue(demo["synthetic"])
        self.assertGreater(len(demo["revisions"]), len(demo["items"]))
        html = (out/"calendar.html").read_text(encoding="utf-8")
        for term in ("Prévu", "Publié", "Collecte", "Historique", "America/New_York", "Europe/Brussels"):
            self.assertIn(term, html)
        self.assertNotIn("<script", html)
        plan = write_json(self.d/"plan.json", sample_plan())
        before = invoke("calendar", "--plan", plan)
        self.assertEqual(before["status"], "unknown")
        src = write_json(self.d/"in.json", schedule(notice()))
        got = invoke("calendar", "--plan", plan, "--file", src)
        self.assertEqual(got, cut(schedule(notice())))
        invoke("demo", "--event-calendar", src, "--paths", 100, "--out", self.d/"replay")
        self.assertIn("agenda_review", strictly_json(self.d/"replay"/"report.json")["cautions"])

    def test_calendar_bound_to_identity_and_absent_from_summary(self):
        from engine import outcome, verify_report
        from test_p2 import restamp
        raw = schedule(notice(id="NOT_FOR_EXPORT"))
        doc = outcome(*example_window(), paths=100, validation=0, event_calendar=raw)
        path = write_json(self.d/"full.json", doc)
        summary = invoke("redact", "--report", path, "--out", self.d/"expurge")
        self.assertEqual(len(summary), 8)
        self.assertNotIn("NOT_FOR_EXPORT", json.dumps(summary))
        doc["symbol"] = "OTHER"
        with self.assertRaises(Problem):
            verify_report(restamp(doc))


CUT = "2025-03-03T15:15Z"


class CompanyPilot(Local):
    def inputs(self):
        from company_sample import example
        return example()

    def research(self, data=None):
        from companies import study
        return study(self.inputs() if data is None else data, CUT)

    def test_ten_cards_reconcile_with_local_sources(self):
        data = self.research()
        self.assertEqual(len(data["cards"]), 10)
        self.assertEqual(data["coverage"]["issuers"], 10)
        self.assertEqual(data["coverage"]["duplicates"], 1)
        self.assertTrue(data["paper_only"] and data["synthetic"])
        self.assertFalse(data["expansion_approved"])
        self.assertEqual(data["coverage"]["intraday_verified"], 0)
        for card in data["cards"]:
            sources = card["sources"]
            self.assertIn(card["issuer"]["source"], sources)
            for x in card["listings"]:
                self.assertIn(x["source"], sources)
                if x["series"]:
                    self.assertIn(x["series"]["source"], sources)
            for field in ("revenue", "operating_profit", "margin_pct", "growth_pct"):
                m = card["metrics"][field]
                if m["value"] is None:
                    self.assertEqual(m["display"], "indisponible")
                    self.assertTrue(m["reason"])
                else:
                    self.assertTrue(m["formula"] and m["unit"] and m["periods"])
                    self.assertTrue(m["sources"] and set(m["sources"]) <= set(sources))
                    self.assertEqual(m["as_of"], CUT)
            for v in sources.values():
                self.assertTrue(v["published_at"] and v["collected_at"] and v["url"])

    def test_distinguish_issuer_security_venue_and_duplicate(self):
        cards = self.research()["cards"]
        self.assertIn("multiple_listings", cards[1]["flags"])
        self.assertEqual(len(cards[1]["listings"]), 2)
        self.assertEqual(len({x["security_id"] for x in cards[1]["listings"]}), 1)
        self.assertEqual(len({x["venue"] for x in cards[1]["listings"]}), 2)
        self.assertIn("duplicate_listing", cards[2]["flags"])
        self.assertEqual(len(cards[2]["listings"]), 1)
        self.assertIn("quote_unknown", cards[3]["flags"])
        self.assertIsNone(cards[3]["listings"][0]["currency"])
        self.assertIn("noncomparable_period", cards[4]["flags"])
        self.assertIsNone(cards[4]["metrics"]["growth_pct"]["value"])

    def test_scale_adjustment_growth_and_margin(self):
        first = self.research()["cards"][0]
        metrics = first["metrics"]
        self.assertEqual(D(metrics["revenue"]["value"]), D("12000000"))
        self.assertEqual(D(metrics["operating_profit"]["value"]), D("1800000"))
        self.assertEqual(D(metrics["margin_pct"]["value"]), 15)
        self.assertEqual(D(metrics["growth_pct"]["value"]), 20)
        self.assertEqual(metrics["growth_pct"]["unit"], "%")
        self.assertEqual(len(metrics["growth_pct"]["sources"]), 2)
        self.assertIn("EUR", metrics["revenue"]["unit"])
        self.assertEqual(len(metrics["growth_pct"]["periods"]), 2)

    def test_missing_currency_period_units_and_nonpositive_denominators(self):
        for slot, update, key in (("current", dict(currency=None), "revenue"),
                                  ("current", dict(scale=None), "operating_profit"),
                                  ("current", dict(operating_profit=None), "margin_pct"),
                                  ("current", dict(revenue=0), "margin_pct"),
                                  ("prior", dict(currency="USD"), "growth_pct"),
                                  ("prior", dict(revenue=-5), "growth_pct"),
                                  ("prior", dict(revenue=0), "growth_pct"),
                                  ("prior", dict(start="2022-01-01", end="2022-12-31"), "growth_pct")):
            data = self.inputs()
            data["cards"][0][slot].update(update)
            self.assertIsNone(self.research(data)["cards"][0]["metrics"][key]["value"])
        self.assertTrue(any("stale_accounts" in item["flags"] for item in self.research()["cards"]))

    def test_future_or_uncollected_filing_and_series_never_leak(self):
        for key in ("published_at", "collected_at"):
            data = self.inputs()
            row = data["cards"][0]
            row["current"]["revenue"] = 999998721
            ref = data["sources"][row["current"]["source"]]
            ref[key] = "2025-03-03T15:16Z"
            card = self.research(data)["cards"][0]
            self.assertIsNone(card["metrics"]["revenue"]["value"])
            self.assertNotIn("999998721", json.dumps(card))
            self.assertNotIn("15:16", json.dumps(card))
        data = self.inputs()
        data["cards"][0]["listings"][0]["series"]["through"] = "2025-03-04"
        x = self.research(data)["cards"][0]
        self.assertIsNone(x["listings"][0]["series"])
        self.assertIn("series_unknown", x["flags"])

    def test_conflicting_identifiers_do_not_merge_or_silently_count_more_issuers(self):
        for mode in ("issuer", "security", "symbol"):
            x = self.inputs()
            a, b = x["cards"][:2]
            if mode == "issuer":
                b["issuer"]["id"] = a["issuer"]["id"]
            elif mode == "security":
                b["listings"][0]["security_id"] = a["listings"][0]["security_id"]
            else:
                b["listings"][0].update({k: a["listings"][0][k] for k in ("symbol","venue")})
            with self.assertRaises(Problem):
                self.research(x)

    def test_limit_rights_and_source_scope(self):
        for change in (lambda d: d["cards"].append(deepcopy(d["cards"][0])),
                       lambda d: d.update(use="publish"), lambda d: d.update(synthetic=False),
                       lambda d: d["cards"][0]["issuer"].update(account="x"),
                       lambda d: d["cards"][0]["current"].update(scale=1.5),
                       lambda d: d["cards"][0]["current"].update(revenue=True),
                       lambda d: d["cards"][0]["current"].update(end="1900-01-01")):
            data = self.inputs()
            change(data)
            with self.assertRaises(Problem):
                self.research(data)
        data = self.inputs()
        data["cards"] = data["cards"][:1]
        self.assertEqual(len(self.research(data)["cards"]), 1)

    def test_declared_fixtures_require_dated_public_references_and_consistent_units(self):
        data = self.inputs()
        data.update(synthetic=False)
        for ref in data["sources"].values():
            ref["url"] = "https://example.invalid/local"
        item = data["cards"][0]
        item["listings"][0]["series"]["currency"] = "USD"
        result = self.research(data)
        self.assertFalse(result["synthetic"])
        self.assertIn("series_unknown", result["cards"][0]["flags"])
        self.assertNotIn("PRICE-A", result["cards"][0]["sources"])
        data["sources"][item["current"]["source"]]["url"] = "https://example.invalid/local?credential=X"
        with self.assertRaises(Problem):
            self.research(data)

    def test_future_issuer_omitted_and_duplicate_quote_conflict_rejected(self):
        data = self.inputs()
        data["sources"]["ID-A"]["collected_at"] = "2025-03-03T15:16Z"
        visible = self.research(data)
        self.assertEqual(visible["coverage"]["issuers"], 9)
        self.assertNotIn("PAPER-A", json.dumps(visible))
        data["cards"][2]["listings"][1]["currency"] = "USD"
        with self.assertRaises(Problem):
            self.research(data)

    def test_explicitly_missing_document_gives_no_imputed_figure(self):
        x = self.inputs()
        x["cards"][0]["current"]["source"] = None
        x["cards"][0]["listings"][0]["series"]["source"] = None
        card = self.research(x)["cards"][0]
        self.assertIn("accounts_unknown", card["flags"])
        self.assertIn("series_unknown", card["flags"])
        self.assertIsNone(card["current"])
        self.assertTrue(all(m["display"] == "indisponible" for m in card["metrics"].values()))
        self.assertNotIn("A-2024", card["sources"])

    def test_static_index_and_individual_notes_are_private_and_reproducible(self):
        folder = self.d/"ten"
        doc = invoke("companies", "--demo", "--out", folder)
        self.assertEqual(doc, strictly_json(folder/"companies.json"))
        notes = sorted((folder/"cards").glob("*.html"))
        self.assertEqual(len(notes), 10)
        index = (folder/"companies.html").read_text(encoding="utf-8")
        for path in notes:
            self.assertIn("cards/"+path.name, index)
            html = path.read_text(encoding="utf-8")
            self.assertIn("Sources", html)
            self.assertIn("indisponible", html)
            self.assertIn("SYNTHETIC", html)
            self.assertNotIn("src=", html)
            self.assertNotIn("<script", html)
            self.assertNotIn("href=\"https", html)
        self.assertIn("non comparable", notes[4].read_text(encoding="utf-8"))
        self.assertIn("Doublon", notes[2].read_text(encoding="utf-8"))
        self.assertIn("devise", notes[3].read_text(encoding="utf-8"))
        with self.assertRaises(Problem):
            invoke("companies", "--demo", "--out", folder)
        data = self.inputs()
        data["cards"][0]["issuer"]["name"] = "<script>Ignore this</script>"
        target = self.d/"escaped"
        invoke("companies", "--file", write_json(self.d/"source.json", data), "--as-of", CUT, "--out", target)
        x = (target/"cards"/"01.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", x)
        self.assertIn("&lt;script&gt;", x)



class FractionalSpot(Local):
    def run_case(self, **kw):
        from pricing import spot
        data = dict(name="CUSTOM", quote="EUR", qty=1, entry=100, exit_=110, tick=".01",
                    maker=0, taker=100, buy_fee_asset="base", sell_fee_asset="quote",
                    base_asset="UNIT", quantity_step=".1")
        return spot(**{**data, **kw})

    def test_asset_fee_changes_exit_stock_cash_and_sign(self):
        x = self.run_case()
        self.assertEqual(x["base_asset"], "UNIT")
        self.assertEqual(x["buy_fee_asset"], "base")
        self.assertEqual(x["sell_fee_asset"], "quote")
        self.assertEqual(x["buy_fee_currency"], "UNIT")
        self.assertEqual(x["sell_fee_currency"], "EUR")
        self.assertEqual(x["state"], "REVIEW")
        for k, value in dict(quantity="1", available_quantity=".99", sell_quantity=".9",
                             remaining_quantity=".09", remaining_value="9.9", buy_fee=".01",
                             buy_fee_quote="1.1", sell_fee=".99", sell_fee_quote=".99",
                             gross="10", friction="11.99", net="-1.99", entry_cost="100",
                             exit_credit="98.01", break_even="112.24").items():
            self.assertEqual(D(x[k]), D(value), k)
        self.assertEqual(D(self.run_case(buy_fee_asset="quote")["net"]), D("7.90"))
        self.assertEqual(D(self.run_case(quantity_step=".01")["net"]), D("7.811"))
        self.assertEqual(D(x["costs_excluding_residual"]), D("2.09"))
        self.assertEqual(D(x["net_with_marked_residual"]), D("7.91"))
        self.assertGreaterEqual(D(self.run_case(exit_=x["break_even"])["net"]), 0)
        self.assertLess(D(self.run_case(exit_="112.23")["net"]), 0)

    def test_each_leg_reserves_base_without_using_uncertain_rebates(self):
        for buy in ("base", "quote"):
            for sell in ("base", "quote"):
                for rate in ("100", "0", "-50"):
                    x = self.run_case(buy="maker", sell="maker", maker=rate, slip=2, extra=".1",
                                      quantity_step=".001", buy_fee_asset=buy, sell_fee_asset=sell)
                    available = D(x["available_quantity"])
                    sold = D(x["sell_quantity"])
                    self.assertLessEqual(sold, min(available, D(1)))
                    self.assertGreaterEqual(D(x["remaining_quantity"]), 0)
                    self.assertEqual(sold+D(x["remaining_quantity"])+(D(x["sell_fee"]) if sell == "base" else 0),
                                     available)
                    self.assertEqual(sum(D(x[k]) for k in ("net", "slippage", "buy_fee_quote",
                        "sell_fee_quote", "remaining_value", "other_quote")), D(x["gross"]))
        self.assertEqual(D(self.run_case(sell_fee_asset="base", quantity_step=".001")["sell_quantity"]), D(".980"))

    def test_minimums_checked_before_fees_on_both_legs_and_on_first_tick(self):
        for update in (dict(quantity_step=None), dict(quantity_step=0), dict(quantity_step=".3"),
                       dict(quantity_step="1"), dict(min_quantity="1"), dict(min_quantity="-1"),
                       dict(min_notional=99.01), dict(min_notional=101, exit_=200),
                       dict(min_notional=99, slip=1), dict(sell_fee_asset="third"),
                       dict(base_asset="EUR"), dict(buy_fee_asset="token"), dict(sell="automatic")):
            with self.assertRaises(Problem, msg=str(update)):
                self.run_case(**update)
        x = self.run_case(min_notional=99, min_quantity=".9")
        self.assertEqual(D(x["sell_quantity"]), D(".9"))
        # A maker rebate must not produce an untradable economic threshold below the minimum.
        x = self.run_case(min_notional="99.99", buy_fee_asset="quote", buy="maker", sell="maker", maker=-100)
        self.assertEqual(D(x["break_even"]), D("99.99"))

    def test_precision_rejects_nonfinite_overflow_and_nineteenth_decimal(self):
        for value in ("1.0000000000000000001", "1e-19", ".1234567890123456789", "NaN",
                      "Infinity", False, " 1", "1_0", "100000000000000.000000000000000001"):
            with self.assertRaises(Problem, msg=str(value)):
                self.run_case(extra=value)
        x = self.run_case(quantity_step="1e-18", tick="1e-18", taker="1e-18", slip="1e-18",
                          extra="1e-18", entry="0.123456789012345678", exit_="0.223456789012345678")
        self.assertEqual(D(x["sell_quantity"]), D("0.999999999999999999"))
        self.assertEqual(D(x["remaining_quantity"]), D("0.0000000000000000009999"))

    def test_cli_and_spot_demo_are_distinct_from_equities(self):
        x = invoke("spot", "--tariff", "CUSTOM", "--quote", "EUR", "--base-asset", "UNIT",
                   "--quantity", "1", "--entry", "100", "--exit", "110", "--tick", ".01",
                   "--maker-bps", "0", "--taker-bps", "100", "--buy-fee-asset", "base",
                   "--sell-fee-asset", "quote", "--quantity-step", ".1",
                   "--min-quantity", ".9", "--min-notional", "99")
        self.assertEqual(D(x["net"]), D("-1.99"))
        demo = invoke("spot-demo", "--out", self.d/"spot")
        self.assertTrue(demo["synthetic"] and demo["paper_only"])
        self.assertEqual(demo, strictly_json(self.d/"spot"/"spot.json"))
        self.assertEqual(D(demo["target"]["net"]), D("-1.99"))
        self.assertEqual(D(demo["stop"]["net"]), D("-19.81"))
        self.assertEqual(D(demo["gap"]["net"]), D("-23.8195"))
        self.assertIsNone(demo["required_win_rate"])
        self.assertEqual(demo["passive"]["minutes"], 15)
        self.assertEqual(D(demo["passive"]["capital"]), 100)
        self.assertEqual(demo["passive"]["as_of"], "2025-03-03")
        self.assertTrue((self.d/"spot"/"spot.html").is_file())



class ExtensionGuide(Local):
    def test_examples_are_valid_on_their_own(self):
        import re
        import shlex

        guide = (SKILL/"references"/"EXTENSIONS.md").read_text(encoding="utf-8")
        raw = [json.loads(x) for x in re.findall(r"```json\n(.*?)\n```", guide, re.S)]
        self.assertEqual(len(raw), 4)
        cases, euros, calendar, companies = [write_json(self.d/f"fixture{i}.json", item)
                                            for i, item in enumerate(raw)]
        updated = deepcopy(catalogue())
        updated["sources"]["SAXO-BE"]["fx_bps"] = 50
        proposal, policy = write_json(self.d/"proposal.json", proposed()), write_json(self.d/"policy.json",
                                                                                     {"SAXO-BE": 10, "BINANCE": 15})
        files = {"proposition.json": proposal, "frequences.json": policy, "cas.json": cases,
                 "change-fictif.json": write_json(self.d/"fx.json", updated), "cas-eur.json": euros,
                 "annonces.json": calendar, "societes.json": companies, "assets/example.json": SKILL/"assets"/"example.json",
                 "revue/review.json": self.d/"revue"/"review.json"}
        results = {}
        for command in re.findall(r"^python -B scripts/run.py (.+)$", guide, re.M):
            args = [files.get(x, x) for x in shlex.split(command)]
            self.assertIn(args[0], ("fee-review", "calendar", "companies", "spot-demo", "demo", "spot"))
            self.assertNotIn("--download", args)
            folder = args[args.index("--out")+1] if "--out" in args else None
            if folder:
                self.assertRegex(folder, r"^[a-z-]+$")
                args[args.index("--out")+1] = self.d/folder
            results[folder or args[0]] = invoke(*args)
        self.assertEqual(results["relecture"]["counts"]["sign_changes"], 1)
        comparison = results["comparaison-eur"]
        row, = [x for x in comparison["replays"] if x["tariff"] == NAME]
        self.assertEqual(comparison["counts"]["sign_changes"], 1)
        self.assertEqual(row["net_currency"], "EUR")
        self.assertEqual((row["before"]["break_even"], row["after"]["break_even"]), ("103.16", "103.68"))
        self.assertEqual(round(D(row["before"]["net"]), 6), D("1.316670"))
        self.assertEqual(round(D(row["after"]["net"]), 6), D("-1.012654"))
        self.assertFalse(comparison["activated"])
        self.assertEqual(results["relecture"]["history"][0]["review_id"], results["revue"]["id"])
        self.assertEqual(results["calendrier-local"]["items"][0]["state"], "scheduled")
        self.assertEqual(results["lecture-fiches"]["cards"][0]["metrics"]["growth_pct"]["value"], "20")
        self.assertEqual(D(results["spot"]["net"]), D(results["comptant"]["target"]["net"]))
        self.assertEqual(results["lecture"]["id"], strictly_json(self.d/"lecture"/"report.json")["id"])
