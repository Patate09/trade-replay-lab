"""Lot 4 · Offline regression cases with generated data only."""
import json
from copy import deepcopy
from decimal import Decimal as D

from base import Local, SKILL
from common import Problem, digest, strictly_json
from maintenance import review
from pricing import catalogue
from sample import sample_plan
from test_p2 import DAY, NOTES, T10, eligible, invoke, restamp, scenario, write_json

REVIEW_DAY = "2026-12-21"
EQUITY = "SAXO-BE-NASDAQ-BRONZE"
CASE = dict(tariff=EQUITY, quantity=5, entry=101.5, exit=103.45, tick=.01)
PROFILE = dict(as_of="2025-03-03", base="EUR", per_base=1.1, tax_bps=35, tax_cap_base=1600, slippage_bps=3)


class CurrencyReview(Local):
    def setUp(self):
        super().setUp()
        self.original = digest(catalogue())
        self.book = deepcopy(catalogue())
        self.book["sources"]["SAXO-BE"]["fx_bps"] = 50

    def tearDown(self):
        self.assertEqual(self.original, digest(catalogue()))
        super().tearDown()

    def trial(self, *cases):
        return review(REVIEW_DAY, self.book, cases=list(cases))["replays"]

    def test_r14_profile_reprices_both_sides_and_crosses_zero_without_activating(self):
        folder = self.d/"review"
        doc = invoke("fee-review", "--as-of", REVIEW_DAY,
                     "--candidate", write_json(self.d/"trial", self.book),
                     "--cases", write_json(self.d/"cases", [dict(CASE, profile=PROFILE)]), "--out", folder)
        self.assertEqual(strictly_json(folder/"review.json"), doc)
        self.assertFalse(doc["activated"])
        self.assertEqual(doc["counts"]["sign_changes"], 1)
        self.assertEqual(doc["counts"]["affected"], 105)
        row, = [r for r in doc["replays"] if r["tariff"] == EQUITY]
        self.assertEqual((row["net_currency"], row["quote"], row["scope"]), ("EUR", "USD", "account"))
        self.assertEqual(row["fx"]["status"], "evaluated")
        self.assertEqual(row["assumed_zero"], ["spread_bps", "buy_levy_bps", "sell_levy_bps"])
        self.assertTrue(row["sign_changed"])
        self.assertAlmostEqual(float(row["delta_net"]), -(5*101.5*1.0003 + 5*103.45)*.0025/1.1, places=9)
        self.assertEqual(round(float(row["after"]["net"]), 6)-round(float(row["before"]["net"]), 6),
                         -1.012654 - 1.31667)
        plan = write_json(self.d/"plan", dict(sample_plan(), levels=T10))
        for side, bps, net, price in (("before", 25, 1.31667, "103.16"), ("after", 50, -1.012654, "103.68")):
            expected = invoke("compare", "--plan", plan, "--tariff", EQUITY, "--fx-bps", bps)["cases"][0]
            actual = row[side]
            self.assertEqual(actual["fx_bps"], bps)
            self.assertAlmostEqual(float(actual["net"]), net, places=6)
            self.assertAlmostEqual(float(actual["net"]), expected["target_net"], places=6)
            self.assertEqual(actual["break_even"], price)
            self.assertLess(float(actual["previous_tick_net"]), 0)
            self.assertGreaterEqual(float(actual["break_even_net"]), 0)
            for k, cost in actual["charges"].items():
                self.assertAlmostEqual(float(actual["entry_charges"][k]) + float(actual["exit_charges"][k]),
                                       float(cost), places=10)
            ref = row["source_"+side]
            self.assertEqual(ref["effective_from"], "2025-10-01")
            self.assertIn("future", ref["issues"])
            self.assertIn("retrospective", ref["issues"])
            self.assertAlmostEqual(float(actual["entry_cost"]), expected["entry_cost"], places=6)
            self.assertAlmostEqual(sum(map(float, actual["charges"].values())), float(actual["friction"]), places=8)
        self.assertEqual(row["before"]["gross"], row["after"]["gross"])
        for k in ("tax", "slippage", "commission", "spread"):
            self.assertEqual(row["before"]["charges"][k], row["after"]["charges"][k])
        self.assertAlmostEqual(float(row["after"]["charges"]["fx"]), 2*float(row["before"]["charges"]["fx"]))
        html = (folder/"review.html").read_text(encoding="utf-8")
        for term in ("EUR", "USD", "103,16", "103,68", "25 → 50", "change non évalué", "hypothèse",
                     "hors période", "changement de signe", "Flux des cas fournis"):
            self.assertIn(term.lower(), html.lower())

    def test_r14_no_profile_distinguishes_unmeasured_fx_from_zero_effect(self):
        isolated = self.trial(CASE)
        self.assertEqual(len(isolated), 105)
        for row in isolated:
            self.assertEqual(row["scope"], "commission_only")
            self.assertEqual(row["net_currency"], row["quote"])
            self.assertIn("fx", row["untested"])
            self.assertEqual(row["fx"]["status"], "not_evaluated")
            self.assertIsNone(row["fx"]["delta_cost"])
            self.assertIn("change non évalué", row["notice"].lower())
        only = next(r for r in isolated if r["tariff"] == EQUITY)
        self.assertEqual(only["delta_net"], "0")
        self.assertFalse(only["sign_changed"])
        same = dict(CASE, profile=dict(PROFILE, base="USD", per_base=1))
        identity = next(x for x in self.trial(same) if x["tariff"] == EQUITY)
        self.assertEqual(identity["fx"]["status"], "not_applicable")
        self.assertEqual(review(REVIEW_DAY, self.book, cases=[same])["counts"]["fx_not_applicable"], 1)
        self.assertEqual(identity["fx"]["delta_cost"], "0")
        self.assertNotIn("fx", identity["untested"])

    def test_r14_missing_conversion_charge_does_not_default_to_zero(self):
        del self.book["sources"]["SAXO-BE"]["fx_bps"]
        row = next(x for x in self.trial(dict(CASE, profile=PROFILE)) if x["tariff"] == EQUITY)
        self.assertEqual(row["status"], "unpriced")
        self.assertEqual(row["fx"]["status"], "unavailable")
        self.assertIsNone(row["after"])
        self.assertIsNone(row["delta_net"])
        self.assertIsNone(row["sign_changed"])
        self.assertIsNotNone(row["before"])

    def test_r14_asymmetric_rates_taxes_and_execution_stay_fixed(self):
        profile = dict(PROFILE, exit_per_base=1.13, spread_bps=4, buy_levy_bps=7, sell_levy_bps=9,
                       tax_cap_base=.1)
        row = next(x for x in self.trial(dict(CASE, profile=profile)) if x["tariff"] == EQUITY)
        paid = 5 * 101.5 * 1.0005 / 1.1
        sold = 5 * 103.45 / 1.13
        tax = .2 + paid*.0007 + sold*.0009
        self.assertEqual(row["assumed_zero"], [])
        self.assertAlmostEqual(float(row["before"]["charges"]["tax"]), tax)
        self.assertAlmostEqual(float(row["fx"]["delta_cost"]), (paid+sold)*.0025)
        for key, rate in (("before", .0025), ("after", .005)):
            expected = sold-paid-1/1.1-1/1.13-tax-(paid+sold)*rate
            self.assertAlmostEqual(float(row[key]["net"]), expected)

    def test_r14_rejects_personal_fields_and_incomplete_or_contradictory_profiles(self):
        for delta in (dict(fx_bps=0), dict(base="USD"), dict(per_base=0), dict(owner="untrusted"),
                      dict(as_of="2026-12-22"), dict(tax_bps=True), dict(commission_bps=3)):
            with self.assertRaises(Problem):
                self.trial(dict(CASE, profile={**PROFILE, **delta}))
        for key in ("base", "per_base", "tax_bps", "slippage_bps", "tax_cap_base"):
            with self.assertRaises(Problem):
                self.trial(dict(CASE, profile={k: v for k, v in PROFILE.items() if k != key}))


class ExactProposal(Local):
    key = "BINANCE-1"
    token = "10.0000000000000001"
    case = dict(tariff=key, quote="USDT", quantity=1, entry=1000, exit="1002.5", tick=".01",
                buy="maker", sell="taker", buy_fee_asset="base", quantity_step=".001")

    def change(self, value, *, numeric=False, cases=None, **options):
        book = deepcopy(catalogue())
        row = next(r for r in book["spot"] if r["id"] == self.key)
        row["maker"] = "NUMBER" if numeric else value
        path = self.d/"proposal.json"
        path.write_text(json.dumps(book).replace('"NUMBER"', str(value)), encoding="utf-8")
        return invoke("fee-review", "--as-of", REVIEW_DAY, "--candidate", path, "--cases",
                      cases or write_json(self.d/"probes", [self.case]),
                      *(["--out", options["out"]] if "out" in options else []))

    def test_r15_number_and_decimal_string_agree_with_spot_at_quantity_boundary(self):
        out = self.d/"display"
        active = (SKILL/"assets/fee-book.json").read_bytes()
        numbers = self.change(self.token, numeric=True, out=out)
        strings = self.change(self.token)
        self.assertEqual(numbers, strings)
        self.assertEqual(strictly_json(out/"review.json"), numbers)
        self.assertEqual(numbers["affected"], [self.key])
        self.assertNotEqual(numbers["candidate_digest"], numbers["active_digest"])
        self.assertEqual(numbers["counts"]["sign_changes"], 1)
        self.assertEqual(numbers["changes"][0]["after"], self.token)
        trial, = numbers["replays"]
        for side, rate, sell, cash in (("before", "10", ".999", ".4960025"),
                                       ("after", self.token, ".998", "-.505495")):
            spot = invoke("spot", "--tariff", "CUSTOM", "--quote", "USDT", "--quantity", 1,
                          "--entry", 1000, "--exit", "1002.5", "--tick", ".01", "--buy", "maker",
                          "--sell", "taker", "--maker-bps", rate, "--taker-bps", 10, "--quantity-step", ".001",
                          "--buy-fee-asset", "base")
            result = trial[side]
            self.assertEqual(D(result["sell_quantity"]), D(sell))
            self.assertEqual(D(result["net"]), D(cash))
            for field in ("buy_bps", "net", "sell_quantity", "remaining_quantity",
                          "remaining_value", "net_with_marked_residual", "break_even"):
                self.assertEqual(D(result[field]), D(spot[field]))
        self.assertEqual(D(trial["after"]["remaining_quantity"]), D(".00099999999999999999"))
        self.assertGreater(D(trial["after"]["net_with_marked_residual"]), 0)
        self.assertIn("0,00099999999999999999", (out/"review.html").read_text(encoding="utf-8"))
        self.assertIn("0,497004999999999989975", (out/"review.html").read_text(encoding="utf-8"))
        self.assertEqual(active, (SKILL/"assets/fee-book.json").read_bytes())

    def test_r15_raw_price_quantity_and_step_follow_the_exact_spot_grid(self):
        case = dict(self.case, quantity="Q", entry="P", tick="T", exit="1002", quantity_step="T")
        path = self.d/"tiny"
        s = json.dumps([case]).replace('"Q"', '1.000000000000000001')
        s = s.replace('"P"', '1000.000000000000000001').replace('"T"', '1e-18')
        path.write_text(s)
        result = self.change(self.token, numeric=True, cases=path)["replays"][0]
        self.assertEqual(D(str(result["case"]["quantity"])), D("1.000000000000000001"))
        self.assertEqual(D(str(result["case"]["entry"])), D("1000.000000000000000001"))
        self.assertEqual(D(result["after"]["gross"]), D("2.000000000000000000999999999999999999"))
        self.assertTrue(result["after"]["remaining_quantity"])

    def test_r15_equivalent_spellings_are_not_changes_and_bad_precision_is_rejected(self):
        for numeric in (True, False):
            for value in ("10.0", "10.000000000000000000", "1e1"):
                output = self.change(value, numeric=numeric)
                self.assertEqual(output["affected"], [])
                self.assertEqual(output["active_digest"], output["candidate_digest"])
            for value in ("10.0000000000000000001", "1e-19", "1e99"):
                with self.assertRaises(Problem):
                    self.change(value, numeric=numeric)
        for value in (True, None, "NaN", "1,23"):
            with self.assertRaises(Problem):
                self.change(value)

    def test_r15_equity_rates_that_would_round_are_refused_instead_of_hidden(self):
        for kind in ("equity", "source", "case"):
            book = deepcopy(catalogue())
            if kind == "equity":
                next(x for x in book["equity"] if x["id"] == EQUITY)["fee"]["commission_bps"] = "TOKEN"
            elif kind == "source":
                book["sources"]["SAXO-BE"]["fx_bps"] = "TOKEN"
            cases = [dict(CASE, entry="TOKEN")] if kind == "case" else [CASE]
            candidate, probes = self.d/"candidate", self.d/"probes"
            for obj, path in ((book, candidate), (cases, probes)):
                path.write_text(json.dumps(obj).replace('"TOKEN"', self.token))
            with self.assertRaisesRegex(Problem, "précision"):
                invoke("fee-review", "--as-of", REVIEW_DAY, "--candidate", candidate, "--cases", probes)


class FiscalPeriods(Local):
    def pair(self, prior=("2023-01-11", "2023-03-31"), current=("2023-12-14", "2024-03-12"),
             *, currencies=("USD", "USD"), values=(100, 125), annual=False):
        from company_sample import example

        units = {}
        info = example()
        info["cards"] = info["cards"][:1]
        card = info["cards"][0]
        card["listings"] = []
        for i, (start, end) in enumerate((prior, current)):
            tag, val, unit = "TEST"+str(i), values[i], currencies[i]
            filed = ("2024-01-22", "2025-01-22")[i] if annual else ("2023-05-01", "2024-05-01")[i]
            row = dict(start=start, end=end, val=val, filed=filed, accn=tag, form="10-K" if annual else "10-Q")
            units.setdefault(unit, []).append(row)
            card[("prior", "current")[i]] = dict(source=tag, frequency="annual" if annual else "quarter",
                                                currency=unit, scale=1, start=start, end=end,
                                                revenue=val, operating_profit=10)
            info["sources"][tag] = dict(url="SYNTHETIC", timezone="UTC", published_at=filed+"T08:00Z",
                                       collected_at=filed+"T09:00Z")
        path = write_json(self.d/"facts", {"facts": {"us-gaap": {"Revenues": {"units": units}}}})
        facts = invoke("facts", "--file", path, "--before", "2025-02-01", *(["--annual"] if annual else []))
        countries = invoke("companies", "--file", write_json(self.d/"company", info),
                           "--as-of", "2025-02-01T00:00Z")["cards"][0]
        self.assertEqual([x["values"]["sales"] for x in facts["recent"]], list(values[::-1]))
        self.assertEqual([countries[x]["revenue"] for x in ("prior", "current")], list(values))
        recent = facts["recent"][0]
        growth = countries["metrics"]["growth_pct"]
        self.assertEqual(recent["growth_reason"], growth["reason"])
        expected = float(growth["value"]) if growth["value"] is not None else None
        self.assertEqual(recent["yoy_pct"].get("sales"), expected)
        return recent

    def test_r16_start_gap_matters_even_if_end_dates_and_duration_pass(self):
        row = self.pair()
        self.assertIsNone(row["previous_end"])
        self.assertIsNone(row["yoy_pct"]["sales"])
        self.assertIn("Période non comparable", row["growth_reason"])
        self.assertEqual(row["comparison"]["start_distance"], 337)
        self.assertEqual(row["comparison"]["end_distance"], 347)
        self.assertEqual((row["start"], row["end"]), ("2023-12-14", "2024-03-12"))

    def test_r16_boundaries_and_standard_annual_comparison(self):
        first = ("2023-01-01", "2023-03-31")
        for period in (("2024-01-01", "2024-03-31"), ("2023-12-14", "2024-03-12"),
                       ("2024-01-19", "2024-04-17")):
            row = self.pair(first, period)
            self.assertEqual(row["yoy_pct"]["sales"], 25)
            self.assertIsNone(row["growth_reason"])
        annual = self.pair(("2023-01-01", "2023-12-31"), ("2024-01-01", "2024-12-31"),
                           annual=True, currencies=("EUR", "EUR"))
        self.assertEqual(annual["yoy_pct"]["sales"], 25)
        self.assertEqual(annual["frequency"], "annual")
        for period in (("2023-12-13", "2024-03-11"), ("2024-01-20", "2024-04-18"),
                       ("2024-01-01", "2024-04-10")):
            self.assertIsNone(self.pair(first, period)["yoy_pct"]["sales"])

    def test_r16_no_implicit_conversion_or_growth_from_nonpositive_sales(self):
        periods = ("2023-01-01", "2023-03-31"), ("2024-01-01", "2024-03-31")
        row = self.pair(*periods, currencies=("EUR", "USD"))
        self.assertIn("Devises différentes", row["growth_reason"])
        self.assertEqual(row["facts"]["sales"]["unit"], "USD")
        for old in (0, -100):
            row = self.pair(*periods, values=(old, 125))
            self.assertIn("nul ou négatif", row["growth_reason"])
            self.assertIsNone(row["yoy_pct"]["sales"])

    def test_r16_unverified_multiplier_refused_and_monetary_units_not_mixed(self):
        raw = dict(form="10-Q", start="2024-01-01", end="2024-03-31", filed="2024-05-01", accn="TEST", val=100)
        data = {"facts": {"us-gaap": {
            "Revenues": {"units": {"EUR": [raw]}},
            "NetIncomeLoss": {"units": {"USD": [dict(raw, val=10)]}},
            "WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [dict(raw, val=6)]}},
        }}}
        path = self.d/"facts"
        row = invoke("facts", "--file", write_json(path, data), "--before", "2024-05-02")["recent"][0]
        self.assertNotIn("net_profit_margin_pct", row["values"])
        self.assertEqual(row["values"], {"sales": 100, "diluted_shares": 6})
        for scale in (None, True, 1000):
            raw["scale"] = scale
            with self.assertRaisesRegex(Problem, "multiplicateur"):
                invoke("facts", "--file", write_json(path, data), "--before", "2024-05-02")

    def test_r16_equivalent_periods_use_normalized_scales_and_round_identically(self):
        from company_accounts import metrics
        a = dict(start="2024-01-01", end="2024-03-31", currency="USD", scale=1000,
                 frequency="quarter", revenue=4, operating_profit=1, source="A")
        b = dict(a, start="2023-01-01", end="2023-03-31", scale=1, revenue=3000, source="B")
        facts = self.pair((b["start"], b["end"]), (a["start"], a["end"]), values=(3000, 4000))
        result = metrics(a, b, "2024-05-01", set())
        self.assertEqual(float(result["growth_pct"]["value"]), facts["yoy_pct"]["sales"])
        for change in (dict(scale=None), dict(currency=None), dict(frequency="annual")):
            self.assertIsNone(metrics(a, dict(b, **change), "2024-05-01", set())["growth_pct"]["value"])


class PrivateExports(Local):
    def test_r17_no_private_output_in_a_simulated_sync_directory(self):
        plan = write_json(self.d/"plan", dict(sample_plan(), levels=T10))
        demo = self.d/"demo"
        invoke("demo", "--paths", 100, "--validation", 0, "--out", demo)
        for args in (("card", "--plan", plan), ("calendar", "--demo"), ("companies", "--demo"),
                     ("fee-review", "--demo", "--as-of", REVIEW_DAY), ("pilot", "--rounds", 1),
                     ("study-demo",), ("spot-demo",), ("weekly", "--demo", "--week", "2025-W10"),
                     ("annual", "--demo", "--year", "2025"), ("sample",),
                     ("demo", "--paths", 100, "--validation", 0), ("redact", "--report", demo/"report.json")):
            with self.subTest(command=args[0]):
                dummy = self.d/"OneDrive-offline-simulation"/args[0]
                with self.assertRaisesRegex(Problem, "non synchronis"):
                    invoke(*args, "--out", dummy)
                self.assertFalse(dummy.parent.exists())
        summary = invoke("redact", "--report", demo/"report.json", "--out", self.d/"local")
        self.assertEqual(set(summary), {"schema", "version", "paper_only", "synthetic", "state",
                                        "basis_status", "target_sign", "budget_status"})
        self.assertEqual(strictly_json(self.d/"local"/"summary.json"), summary)

    def test_r17_direct_plan_and_database_share_destination_rules(self):
        from journal import location
        plan = write_json(self.d/"plan", dict(sample_plan(), levels=T10))
        for name in ("OneDrive - Test", "dRopBox", "iCloudDrive", "Google Drive", "CloudStorage",
                     "GoogleDrive", "iCloud Drive", "com~apple~CloudDocs"):
            with self.subTest(folder=name):
                folder = self.d/name/"nested"
                with self.assertRaisesRegex(Problem, "non synchronis"):
                    invoke("compare", "--plan", plan, "--tariff", EQUITY, "--fx-bps", 25,
                           "--write-plan", folder/"plan.json")
                with self.assertRaisesRegex(Problem, "non synchronis"):
                    location(folder)
                self.assertFalse(folder.parent.exists())
        local = self.d/"local"/"plan.json"
        invoke("compare", "--plan", plan, "--tariff", EQUITY, "--fx-bps", 25, "--write-plan", local)
        self.assertEqual(strictly_json(local)["profile"]["costs"]["fx_bps"], 25)

    def test_r17_coach_offers_two_options_without_disclosing_a_private_path(self):
        plan = write_json(self.d/"plan", dict(sample_plan(), levels=T10))
        bad = self.d/"Dropbox"/"not-a-real-account"
        response = invoke("coach", "--plan", plan, "--out", bad)
        self.assertEqual((response["state"], len(response["options"])), ("INVALID", 2))
        self.assertIn("Destination privée", response["answer"])
        self.assertNotIn(bad.name, response["answer"])
        self.assertFalse(bad.parent.exists())
        self.assertEqual(invoke("coach", "--plan", plan)["state"], "BLOCK")

    def test_r17_network_paths_refused_before_any_filesystem_access(self):
        from unittest.mock import patch
        from common import private_destination
        with patch("pathlib.Path.resolve", side_effect=AssertionError), patch("os.stat", side_effect=AssertionError):
            for name in ("//invalid/share/test", r"\\invalid\share\test"):
                with self.assertRaises(Problem):
                    private_destination(name)

    def test_r17_resolved_alias_and_final_link_refused(self):
        from unittest.mock import patch
        from common import fresh_folder, new_file
        dest = self.d/"local"
        with patch("pathlib.Path.resolve", return_value=self.d/"OneDrive"/"path"):
            for action in (fresh_folder, new_file):
                with self.assertRaises(Problem):
                    action(dest)
        with patch("pathlib.Path.is_symlink", return_value=True):
            with self.assertRaises(Problem):
                fresh_folder(dest)
        self.assertFalse(dest.exists())


def constructed_sessions(cash):
    """Same deliberately artificial 60-session exercise as the audit."""
    from economics import Limits
    from engine import Profile, outcome, verify_report
    from market import prepare
    from sample import days_before
    from test_p4 import dated
    raw = scenario(limits=Limits(500, 0, 500, 40, 120, 1, 0, 5), capital=500)
    profile = raw["profile"]
    profile.update(until="10:20", block=1)
    profile["market"]["hours"] = [["09:30", "10:20"]]
    profile["costs"]["exit_per_base"] = 1

    def series():
        for j, day in enumerate(days_before(DAY, 60) + [DAY]):
            wide = j % 5 < 3
            for t in ("09:30", "09:35", "09:40"):
                yield (day, t, 99, 99.5, 90.5 if wide else 98.5, 99, 100)
            yield (day, "09:45", 99, 100, 99, 100, 100)
            if day == DAY:
                continue
            anchor = 100
            for t in ("09:50", "09:55", "10:00", "10:05", "10:10", "10:15"):
                close = round(anchor + (.24 if wide else -.03), 4)
                yield (day, t, anchor, max(anchor, close), anchor if wide else anchor-2.5, close, 100)
                anchor = close

    p = Profile.parse(profile)
    w = prepare("FICT", p.market, DAY, "09:50", series())
    w.price_origin = "synthetic"
    snapshots = {}
    for day, _ in w.prior:
        item = dated(day, cash)
        sp = item["profile"]
        sp.update(until="10:20", block=1, capital_base=500)
        sp["market"]["hours"] = [["09:30", "10:20"]]
        sp["limits"]["quantity"] = 1
        sp["costs"].update(per_base=1, exit_per_base=1)
        snapshots[day] = item
    return verify_report(outcome(w, p, paths=1000, validation=1000, synthetic=True, history_profiles=snapshots))


class MethodEvidence(Local):
    def test_r19_distinct_counts_and_explanations_for_same_exploratory_score(self):
        from report import html_report
        for cash, count in ((0, 0), (500, 60)):
            with self.subTest(cash=cash):
                doc = constructed_sessions(cash)
                src, dest = write_json(self.d/"report", doc), self.d/str(cash)
                card = invoke("card", "--report", src, "--out", dest)
                note = card["method_evidence"]
                self.assertEqual(note, doc["method_evidence"])
                self.assertEqual((note["signals"], note["theoretical_priced"], note["fundable"],
                                  note["fundable_priced"], note["validation_n"]), (60, 60, count, count, 40))
                self.assertEqual((note["mode"], note["status"]), ("expanding", "exploratory"))
                self.assertIs(note["favorable"], False)
                self.assertEqual(card["state"], "REVIEW")
                for view in (html_report(doc), (dest/"card.html").read_text(encoding="utf-8"),
                             invoke("coach", "--report", src)["answer"]):
                    for token in ("efficacité non établie", f"{count} sur 60", "40", "exploratoire", "fictif"):
                        self.assertIn(token, view)
                with self.assertRaises(Problem):
                    invoke("decide", "--report", src, "--id", doc["id"], "--action", "accept",
                           "--journal", self.d/"forbidden", *NOTES)
                self.assertFalse((self.d/"forbidden").exists())

    def test_r19_paper_permits_research_only_even_when_all_snapshots_missing(self):
        doc = eligible("TESTPOLICY")
        data = write_json(self.d/"isolated", doc)
        card = invoke("card", "--report", data)
        self.assertEqual(card["state"], "PAPER")
        note = card["method_evidence"]
        self.assertEqual((note["signals"], note["fundable"], note["fundable_priced"]), (60, 0, 0))
        self.assertIs(note["favorable"], False)
        self.assertIn("efficacité non établie", card["verdict"])
        self.assertEqual(note["missing_profiles"], 60)
        self.assertIn("Profil daté absent", note["notice"])
        self.assertIn("financement reste inconnu", note["notice"])
        for action in ("accept", "reject"):
            folder = self.d/action
            args = NOTES if action == "accept" else ()
            receipt = invoke("decide", "--report", data, "--id", doc["id"], "--action", action,
                             "--journal", folder, *args)
            self.assertEqual(receipt["plan"]["method_evidence"], note)
            row = invoke("ledger", "--id", doc["id"], "--journal", folder)["entry"]["plan"]
            self.assertEqual(row["method_evidence"], note)
            self.assertNotIn("history", row)
            self.assertNotIn("observations", json.dumps(note))
            dest = folder/"result"
            weekly = invoke("weekly", "--journal", folder, "--week", "2025-W10", "--out", dest)
            category = "open" if action == "accept" else "rejected"
            self.assertEqual(weekly[category][0]["method_evidence"], note)
            for view in (invoke("coach", "--report", data)["answer"], note["notice"],
                         (dest/"weekly.html").read_text(encoding="utf-8"),
                         invoke("coach", "--intent", "followup", "--id", doc["id"], "--journal", folder)["answer"]):
                self.assertIn("0 sur 60", view)
                self.assertIn("efficacité non établie", view)

    def test_r19_no_invented_counts_for_pretrade_or_manual_levels(self):
        from engine import outcome, verify_report
        from sample import example_window
        path = write_json(self.d/"plan", dict(sample_plan(), levels=T10))
        plan = invoke("card", "--plan", path)
        manual = verify_report(outcome(*example_window(), explicit=tuple(T10.values()), paths=100, validation=0))
        for item, mode in ((plan, "pretrade"), (manual, "manual")):
            note = item["method_evidence"]
            self.assertEqual(note["mode"], mode)
            self.assertIs(note["favorable"], False)
            for key in ("signals", "theoretical_priced", "fundable", "fundable_priced", "validation_n"):
                self.assertIsNone(note[key])
            self.assertIn("efficacité non établie", note["notice"])

    def test_r19_recalculate_notices_and_flag_even_if_report_restamped(self):
        from engine import verify_report
        doc = eligible()
        for key, value in (("signals", 99), ("fundable", False), ("favorable", True),
                           ("notice", "extra"), ("status", "supported"), ("private", "extra")):
            bad = deepcopy(doc)
            bad["method_evidence"][key] = value
            with self.assertRaises(Problem):
                verify_report(restamp(bad))
        for group, key, wrong in (("fundable", "n", False), ("fundable", "priced", 0.0),
                                  ("validation", "n", 40.0)):
            bad = deepcopy(doc)
            bad["history"][group][key] = wrong
            with self.assertRaises(Problem):
                verify_report(restamp(bad))
        del doc["method_evidence"]
        with self.assertRaises(Problem):
            verify_report(restamp(doc))

    def test_r19_fictional_snapshot_cannot_authorize_a_paper_decision(self):
        from engine import verify_report
        doc = eligible()
        history = doc["history"]["fundable"]
        history["cases"][0]["synthetic"] = True
        history["synthetic"] = True
        with self.assertRaises(Problem):
            verify_report(restamp(doc))

    def test_r19_synthetic_dated_assumptions_follow_the_report_to_its_tape(self):
        from dataclasses import replace
        from engine import Profile, outcome, verify_report
        from sample import example_window
        from tape import capsule
        from test_p4 import dated
        raw = sample_plan()["profile"]
        raw["synthetic"] = False
        for item in (raw["market"]["calendar"], raw["savings"], *raw["basis"].values()):
            if "source" in item:
                item["source"] = "https://example.invalid/testing"
        p = Profile.parse(raw)
        w = replace(example_window()[0], market=p.market, price_origin="historical")
        self.assertEqual(p.origins()["assumptions"], "declared")
        inputs = {day: dated(day) for day, _ in w.prior}
        for item in inputs.values():
            item["profile"]["market"] = deepcopy(raw["market"])
            item["profile"]["market"]["calendar"]["as_of"] = item["known_at"][:10]
        doc = verify_report(outcome(w, p, paths=100, validation=0, history_profiles=inputs))
        self.assertEqual(doc["provenance"], {"prices": "historical", "assumptions": "synthetic"})
        self.assertIn("synthetic", doc["cautions"])
        self.assertNotEqual(doc["state"], "PAPER")
        tape = capsule(w, p, report=doc)
        self.assertTrue(tape["synthetic"])
        self.assertEqual(tape["provenance"], doc["provenance"])
        self.assertNotIn("method_evidence", tape)

    def test_r19_count_priced_cases_independently_of_theoretical_tariff(self):
        from engine import Profile, outcome, verify_report
        from sample import example_window
        from test_p4 import dated
        w, _ = example_window()
        data = {day: dated(day) for day, _ in w.prior}
        for item in data.values():
            item["profile"]["costs"]["minimum_quote"] = .05
        raw = sample_plan()["profile"]
        raw["costs"].update(minimum_quote=0, commission_bps=0, brackets=[[517.25, 1, 8]])
        report = verify_report(outcome(w, Profile.parse(raw), paths=100, validation=100, history_profiles=data))
        note = report["method_evidence"]
        self.assertEqual((note["signals"], note["theoretical_priced"], note["fundable"],
                          note["fundable_priced"]), (49, 36, 49, 49))
        self.assertIn("49 sur 49", note["notice"])
        self.assertNotIn("49 sur 36", note["notice"])


class LocalRevision(Local):
    def source(self, *, name=b"code.py", mode=b"100644", content=b"a\r\nb\r\n"):
        from release_check import extract_revision
        from unittest.mock import patch
        sha, oid = b"1"*40, b"2"*40
        size = str(len(content)).encode()
        entries = mode + b" blob " + oid + b"    " + size + b"\t" + name + b"\0"
        blobs = oid + b" blob " + size + b"\n" + content + b"\n"
        with patch("release_check.git_read", side_effect=[sha + b"\n", entries, blobs]), \
                patch("package.repository_contents", return_value={"code.py": b"a\nb\n"}):
            return extract_revision("HEAD", self.d/"fresh")

    def test_r18_rebuild_from_source_bytes_keeps_the_same_lf_convention(self):
        self.assertEqual(self.source(), "1"*40)
        self.assertEqual((self.d/"fresh"/"code.py").read_bytes(), b"a\nb\n")

    def test_r18_unlisted_private_path_link_or_wrong_bytes_never_reach_disk(self):
        for args in ({"name": b"private/paper.sqlite3"}, {"name": b"../code.py"},
                     {"mode": b"120000"}, {"content": b"a\nc\n"}, {"content": b"b"*64}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.source(**args)
            self.assertFalse((self.d/"fresh").exists())

    def test_r18_strict_revision_name_and_no_rewriting_a_destination(self):
        from release_check import extract_revision
        from unittest.mock import patch
        with patch("release_check.git_read", side_effect=AssertionError):
            for token in ("", "--help", "HEAD:private", "HEAD~2", "HEAD^{tree}", "a"*65):
                with self.assertRaises(ValueError):
                    extract_revision(token, self.d/"invalid")
        root = self.d/"fresh"
        root.mkdir()
        (root/"code.py").write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            self.source()
        self.assertEqual((root/"code.py").read_bytes(), b"untouched")

    def test_r18_ignore_checks_reject_a_missing_rule_or_masked_source(self):
        from release_check import PRIVATE_PROBES, PRIVATE_ROOTS, check_exclusions
        from unittest.mock import patch
        expected = [f".gitignore:1:test\taudit-output/{name}\n".encode() for name in PRIVATE_PROBES]
        expected.extend(f".gitignore:1:test\t{name}\n".encode() for name in PRIVATE_ROOTS)
        manifest = patch("package.repository_contents", return_value={"replay.py": b""})
        manifest.start()
        self.addCleanup(manifest.stop)
        with patch("release_check.git_read", return_value=b"".join(expected)):
            self.assertEqual(check_exclusions(), len(expected))
        for bad in (expected[:-1], expected + [b".gitignore:1:test\treplay.py\n"],
                    [line.replace(b".gitignore:", b"global:") for line in expected]):
            with patch("release_check.git_read", return_value=b"".join(bad)), self.assertRaises(ValueError):
                check_exclusions()
