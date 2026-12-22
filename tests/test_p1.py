"""P1 release checks. Generated numbers, anonymous profiles and local inputs only."""
from base import Local, SKILL

import csv
import json
from dataclasses import asdict, replace
from decimal import Decimal
from unittest.mock import patch

from basket import assess_basket
from common import Problem, strictly_json
from economics import Costs, Limits
from engine import Profile, outcome, parse_case
from evidence import events
from market import Bar
from pricing import apply_equity, catalogue
from report import html_report
from run import execute, parser
from sample import days_before, example_window, sample_plan
from scanner import setups

USD = Costs("EUR", "USD", 1, 0, 0, 0, 0, 0, 0)
LEVELS = (100, 99, 102)
T08 = Limits(1001, 0, 1100, 60, 60, 10)
DAY = "2025-03-03"


def invoke(*args):
    return execute(parser().parse_args([str(x) for x in args]))


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def paper_plan(symbol="FICT", limits=T08):
    raw = sample_plan()
    raw.update(symbol=symbol, levels=dict(zip(("entry", "stop", "target"), LEVELS)))
    raw["profile"].update(costs=asdict(USD), limits=asdict(limits))
    return raw


class BudgetStress(Local):
    def test_t08_budget_is_rechecked_after_every_shock(self):
        plan = T08.check(LEVELS, USD, .01)
        self.assertEqual((plan["entry_cost"], plan["guard_loss"]), (1000, 59.5))
        self.assertEqual(plan["base_blocks"], [])
        self.assertIn("stress_budget", plan["blocks"])
        self.assertEqual(plan["affordable_with_risk"], 10)
        per_unit = Decimal("100.25") - Decimal("94.05") * Decimal("0.9975") / Decimal("1.0025")
        self.assertTrue(per_unit * 8 < 60 < per_unit * 9)
        self.assertEqual(plan["affordable_under_stress"], 8)
        expected = {
            "entry_slip": ("1002.5", "1", "1"),
            "round_trip_slip": ("1002.5", "0.9975", "1"),
            "fx": ("1000", "1", "1.0025"),
            "entry_slip_fx": ("1002.5", "1", "1.0025"),
            "round_trip_slip_fx": ("1002.5", "0.9975", "1.0025"),
        }
        self.assertEqual(set(plan["budget_stress"]), set(expected))
        for name, terms in expected.items():
            row = plan["budget_stress"][name]
            paid, factor, conversion = map(Decimal, terms)
            loss = paid - Decimal("940.5") * factor / conversion
            self.assertTrue(row["priced"])
            self.assertAlmostEqual(row["entry_cost"], float(paid))
            self.assertAlmostEqual(row["guard_loss"], float(loss), delta=1e-6)
            self.assertAlmostEqual(row["stop_net"], float(990 * factor / conversion - paid), delta=1e-6)
            self.assertAlmostEqual(row["target_net"], float(1020 / conversion - paid), delta=1e-6)
            self.assertAlmostEqual(row["gap_overshoot"], float(loss - 60), delta=1e-6)
            self.assertAlmostEqual(row["daily_gap_overshoot"], float(loss - 60), delta=1e-6)
            self.assertEqual(row["cash_shortfall"], 0 if name == "fx" else 1.5)
            self.assertIn("gap_budget", row["blocks"])
        self.assertEqual(plan["budget_stress"]["fx"]["guard_loss"], 61.845387)
        self.assertEqual(plan["budget_stress"]["round_trip_slip"]["guard_loss"], 64.35125)
        raw = write_json(self.d / "t08.json", paper_plan())
        self.assertEqual(invoke("cost", "--plan", raw)["cases"][0]["state"], "BLOCK")

    def test_t08_fee_steps_and_unknown_costs(self):
        local = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
        plan = T08.check((100, 99, 102), apply_equity(local, "BOLERO-DE"), .01)
        self.assertEqual(set(plan["budget_stress"]), {"entry_slip", "round_trip_slip"})
        # 1,000 + 2.50 moves the purchase into the EUR 15 band.
        self.assertEqual(plan["budget_stress"]["entry_slip"]["entry_cost"], 1017.5)
        c = replace(local, brackets=((1001, 0, 0),))
        top = T08.check((100, 99, 100.1), c, .01)
        self.assertIn("stress_unpriced", top["blocks"])
        self.assertFalse(top["budget_stress"]["entry_slip"]["priced"])
        self.assertIsNone(top["budget_stress"]["entry_slip"]["guard_loss"])
        self.assertLess(top["affordable_under_stress"], 10)

    def test_t08_basket_sums_unrounded_losses_once(self):
        limits = replace(T08, cash=2002, risk=100, daily_remaining=130, committed_risk=10)
        basket = assess_basket([paper_plan(s, limits) for s in ("A", "B")])
        self.assertEqual(basket["base_blocks"], [])
        self.assertIn("basket_stress_budget", basket["blocks"])
        row = basket["budget_stress"]["entry_slip"]
        self.assertEqual((row["entry_cost"], row["cash_shortfall"]), (2005, 3))
        self.assertEqual((row["guard_loss"], row["daily_overshoot"]), (124, 4))
        self.assertEqual(basket["budget_stress"]["round_trip_slip"]["guard_loss"], 128.7025)
        self.assertEqual(basket["state"], "BLOCK")

    def test_t09_subcent_and_exact_equality(self):
        raw = strictly_json(SKILL / "assets/price-check.json")
        raw["profile"]["limits"].update(quantity=3, risk=76.44, daily_remaining=80)
        p, _, day, at, levels = parse_case(raw)
        plan = p.assess(levels, day, at)
        self.assertEqual(plan["gap_overshoot"], .004006)
        self.assertEqual(plan["daily_gap_overshoot"], 0)
        self.assertIn("gap_budget", plan["base_blocks"])
        w, demo = example_window()
        doc = outcome(w, demo, paths=100, validation=0)
        doc["sizing"] = plan
        doc["costs"] = asdict(p.costs)
        page = html_report(doc)
        self.assertTrue("0,004006" in page or "moins de 0,01" in page)
        self.assertIn("340,404", page)
        exact = replace(T08, risk=59.5, daily_remaining=59.5)
        equal = exact.check(LEVELS, USD, .01)
        self.assertEqual(equal["base_blocks"], [])
        self.assertEqual((equal["gap_overshoot"], equal["daily_gap_overshoot"]), (0, 0))
        small = replace(exact, daily_remaining=59.4999998).check(LEVELS, USD, .01)
        self.assertEqual(small["base_blocks"], ["daily_gap_budget"])
        self.assertGreater(small["daily_gap_overshoot"], 0)

    def test_t09_favourable_fx_cannot_expand_stress_budget(self):
        f = replace(USD, exit_per_base=.9)
        plan = T08.check(LEVELS, f, .01)
        self.assertGreater(plan["gap_5_net"], 0)
        self.assertEqual(plan["budget_exit_per_base"], 1)
        self.assertEqual(plan["budget_stress"]["entry_slip_fx"]["guard_loss"], 62)

    def test_t09_decimal_equality_accounts_for_the_original_debit(self):
        cash = replace(USD, quote="EUR")
        for i in [920, 1120, 1220, 1420, 2280, 7999, 8000, 8340]:
            stop = Decimal(i) / 100
            entry = stop + Decimal(".01")
            loss = float(entry - (stop * 95 // 1) / 100)
            levels = (float(entry), float(stop), float(entry) + .05)
            limit = replace(T08, quantity=1, risk=loss, daily_remaining=loss)
            base = limit.check(levels, cash, .01)
            self.assertEqual(base["base_blocks"], [], i)
            self.assertEqual(base["affordable_with_risk"], 1)
            breach = replace(limit, risk=loss - 2e-10).check(levels, cash, .01)
            self.assertEqual(breach["base_blocks"], ["gap_budget"])
            self.assertGreater(breach["gap_overshoot"], 0)
        limits = replace(T08, quantity=1, risk=.47, daily_remaining=.94)
        plans = [paper_plan(s, limits) for s in ("A", "B")]
        for item in plans:
            item["levels"] = {"entry": 9.21, "stop": 9.2, "target": 9.26}
        self.assertEqual(assess_basket(plans)["base_blocks"], [])


class CalendarAndEvidence(Local):
    def calendar(self, closed=None):
        return {"source": "https://example.org/calendar", "as_of": "2025-01-01",
                "start": "2025-01-01", "through": DAY, "closed": closed or []}

    def test_t11_annotated_closure_is_not_a_gap(self):
        dates = days_before(DAY, 24)
        holiday = dates.pop(10)
        rows = [(d, Bar(100, 100, 100, 100, 100)) for d in dates]
        rows.append((DAY, Bar(102, 102, 102, 102, 200)))
        self.assertEqual(setups(rows, DAY)["status"], "DISCONTINUOUS")
        opts = dict(calendar=self.calendar([holiday]), unit="USD", adjustment="split_adjusted")
        self.assertEqual(setups(rows, DAY, **opts)["status"], "REVIEW")
        opts["price_origin"] = "historical"
        valid = setups(rows, DAY, **opts)
        self.assertEqual(valid["status"], "WATCH")
        self.assertEqual(valid["missing_sessions"], 0)
        self.assertEqual(valid["calendar_status"], "documented")
        self.assertEqual(valid["expected_sessions"], 24)
        self.assertEqual(valid["documented_closures"], 1)
        self.assertEqual(setups(rows, DAY, calendar=opts["calendar"])["status"], "REVIEW")
        opts["calendar"]["as_of"] = "2025-03-04"
        future = setups(rows, DAY, **opts)
        self.assertEqual(future["calendar_status"], "future")
        self.assertNotEqual(future["status"], "WATCH")
        path = self.d / "daily.csv"
        path.write_text("symbol,date,open,high,low,close,volume,price_unit,adjustment\n"
                        + "".join(f"FICT,{d},{b.o},{b.h},{b.low},{b.c},{b.v},USD,split_adjusted\n"
                                  for d, b in rows)
                        + "FICT,2025-03-04,0,0,0,0,0,EUR,raw\n")
        cal = write_json(self.d / "calendar.json", self.calendar([holiday]))
        args = ["daily", "--bars", path, "--through", DAY, "--calendar", cal, "--historical", "--out"]
        report = invoke(*args, self.d / "dated")
        self.assertEqual(report["status"], {"WATCH": 1})
        self.assertEqual(report["excluded_rows"]["future"], 1)
        path.write_text(path.read_text().replace(",USD,", ",EUR,", 1))
        invalid = invoke(*args, self.d / "mixed")
        self.assertEqual(invalid["status"], {"INVALID": 1})
        self.assertEqual(invalid["excluded_rows"]["metadata_conflict"], 1)

    def test_t11_intraday_coverage_counts_exclusions_and_unknowns(self):
        w, demo = example_window()
        missing, _ = w.prior.pop(-3)
        w.skipped[missing] = "incomplete"
        doc = outcome(w, demo, paths=100, validation=0)
        coverage = doc["data"]["coverage"]
        self.assertEqual(coverage["missing_sessions"], 1)
        self.assertIn(missing, coverage["missing_dates"])
        self.assertEqual(coverage["exclusions"]["incomplete"], 1)
        self.assertIn("coverage_gap", doc["cautions"])
        self.assertNotEqual(doc["state"], "PAPER")
        self.assertIn("séances manquantes", html_report(doc))

    def test_t11_missing_feed_is_distinct_from_empty_or_future(self):
        self.assertEqual(events(None, "FICT", DAY, "10:15")["status"], "not_provided")
        f = self.d / "news.csv"
        for sym, stamp, status in [("X", DAY + " 10:00", "no_matching"),
                                   ("FICT", DAY + " 10:16", "future_only"),
                                   ("FICT", "2025-03-02 10:15", "stale"),
                                   ("FICT", DAY + " 10:15", "available")]:
            f.write_text("symbol,published,collected_at,kind,title,source\n"
                         + f"{sym},{stamp},{stamp},news,Test,https://example.org/article\n")
            data = events(f, "FICT", DAY, "10:15")
            self.assertEqual(data["status"], status)
            self.assertEqual(data["halt_on_date"], False if status == "available" else None)

    def test_t11_dated_snapshots_cannot_supply_a_newer_cut(self):
        p = self.d / "snapshot.csv"
        p.write_text("Symbol,Name,country,price (USD),marketcap\nFICT,Fictitious,XX,5,10000\n")
        for stamp, status in [("2025-03-02", "stale"), (DAY, "as_of"), ("2025-03-04", "future")]:
            result = invoke("universe", "--companies", p, "--date", stamp, "--through", DAY,
                            "--out", self.d / status)
            self.assertEqual(result["freshness"], status)
            self.assertEqual(result["usable"], int(status == "as_of"))
            self.assertEqual(result["intraday"], 0)

    def test_t11_long_gap_is_not_a_breakout(self):
        days = [(d, Bar(100, 100, 100, 100, 100)) for d in days_before("2020-03-03", 23)]
        days.append(("2026-03-03", Bar(102, 102, 102, 102, 200)))
        row = setups(days, "2026-03-03")
        self.assertEqual(row["status"], "DISCONTINUOUS")
        self.assertGreater(row["missing_sessions"], 1000)
        self.assertFalse(row.get("patterns"))
        self.assertEqual(row["calendar_status"], "unknown")



def dated_basis():
    terms = dict(source="https://example.org/fees", consulted_on=DAY, version="V1",
                 effective_from="2025-01-01", effective_until="2025-12-31",
                 next_review="2099-01-01", scope="CASH_EQUITY", excluded=[])
    fx = dict(as_of=DAY, source="https://example.org/rates")
    return dict(fees=terms, tax={**terms, "jurisdiction": "BE"}, fx_entry=fx.copy(), fx_exit=fx.copy(),
                limits={"as_of": DAY}, execution={"as_of": DAY})


class DatedInputs(Local):
    def setUp(self):
        super().setUp()
        self.raw = paper_plan()
        self.profile = p = self.raw["profile"]
        p.update(basis=dated_basis(), fees_checked_for=DAY, synthetic=False)
        p["market"]["price_unit"] = "USD"
        p["costs"]["exit_per_base"] = 1

    def result(self):
        p, _, day, at, levels = parse_case(self.raw)
        return p.assess(levels, day, at)

    def test_confirmed_dates_do_not_certify_future_or_expired_terms(self):
        self.assertEqual(self.result()["basis"]["status"], "documented")
        for field, value, reason in [
            ("effective_from", "2025-04-04", "future"), ("effective_until", "2025-03-02", "expired"),
            ("consulted_on", "2025-03-04", "retrospective"), ("next_review", "2025-04-01", "review_due"),
            ("effective_from", None, "unknown_effect"),
        ]:
            with self.subTest(field=field):
                self.profile["basis"] = dated_basis()
                self.profile["basis"]["fees"][field] = value
                plan = self.result()
                self.assertIn(reason, plan["basis"]["fees"]["issues"])
                self.assertEqual(plan["basis"]["status"], "conditional")
                self.assertIn("terms_unconfirmed", plan["cautions"])

    def test_scope_and_fx_have_their_own_dates(self):
        b = self.profile["basis"]
        b["tax"].pop("jurisdiction")
        b["fx_exit"]["as_of"] = "2025-03-04"
        b["limits"]["as_of"] = "2025-03-02"
        del b["execution"]
        b["fees"]["excluded"] = ["market_fees"]
        plan = self.result()
        for issue in ("terms_unconfirmed", "tax_unconfirmed", "fx_unconfirmed", "limits_undated",
                      "execution_undated"):
            self.assertIn(issue, plan["cautions"])
        self.assertIsNone(plan["basis"]["tax"]["jurisdiction"])
        self.assertIn("future", plan["basis"]["fx_exit"]["issues"])
        self.assertEqual(plan["basis"]["status"], "conditional")
        self.assertEqual(plan["basis"]["fx_entry"]["issues"], [])
        self.profile["basis"]["fees"]["source"] = "https://name:pw@example.org/"
        with self.assertRaises(Problem):
            self.result()

    def test_unit_never_assumes_pounds_for_pence(self):
        self.profile["market"]["quote"] = self.profile["costs"]["quote"] = "GBP"
        for unit in ["GBX", "GBp", "USD", "GBP "]:
            self.profile["market"]["price_unit"] = unit
            with self.assertRaises(Problem):
                self.result()
        self.profile["market"].pop("price_unit")
        self.assertIn("unit_unknown", self.result()["cautions"])
        self.profile["market"]["quote"] = self.profile["costs"]["quote"] = "GBX"
        with self.assertRaises(Problem):
            self.result()

    def test_catalogue_provenance_and_date_per_family(self):
        from pricing import comparison, spot
        refs = catalogue()["sources"]
        self.assertEqual(len(refs), 37)
        for ref in refs.values():
            self.assertTrue({"url", "scope", "version", "consulted_on", "effective_from",
                             "effective_until", "next_review", "excluded"} <= set(ref))
            self.assertGreater(ref["next_review"], ref["consulted_on"])
        self.assertIsNone(refs["BOLERO"]["effective_from"])
        dest = self.d / "new.json"
        case = comparison(self.raw, ["SAXO-BE-NASDAQ-BRONZE"], out=dest)["cases"][0]
        self.assertEqual(case["schedule"]["effective_from"], "2025-10-01")
        self.assertIn("future", case["schedule"]["issues"])
        self.assertIn("preset", case["cautions"])
        self.assertNotIn("basis", strictly_json(dest)["profile"])
        passive = spot("KRAKEN-1", "USD", 1, 100, 104, .01, day=DAY)
        self.assertEqual(passive["state"], "REVIEW")
        self.assertIn("unknown_effect", passive["schedule"]["issues"])
        w, demo = example_window()
        page = html_report(outcome(w, demo, paths=100, validation=0))
        self.assertLess(page.index("Hypothèses à vérifier"), page.index("Gain brut"))
        self.assertLess(page.index("Hypothèses à vérifier"), page.index('<table class="results">'))


class PassiveReference(Local):
    def compare(self, updates=None, q=5):
        raw = sample_plan()["profile"]
        raw["savings"].update(updates or {})
        p = Profile.parse(raw)
        return p.assess((101.50, 100.20, 103.45), DAY, "10:15", quantity=q)

    def test_t10_control_to_eight_places_same_capital_and_duration(self):
        plan = self.compare()
        self.assertIn("gap_budget", plan["blocks"])
        self.assertEqual((plan["target_net"], plan["stop_net"], plan["gap_5_net"]),
                         (1.31667, -13.503238, -36.132538))
        self.assertEqual(plan["break_even_limit"], 103.16)
        p = Profile.parse(sample_plan()["profile"])
        self.assertLess(p.costs.profit(101.50, 103.15, 5, "target"), 0)
        ref = plan["passive"]
        self.assertEqual((ref["minutes"], ref["currency"], ref["capital"]), (340, "EUR", plan["entry_cost"]))
        self.assertEqual((ref["from"], ref["through"]), (DAY+"T10:15", DAY+"T15:55"))
        self.assertEqual(ref["savings"]["interest"], .00601831)
        self.assertEqual(ref["savings"]["net_interest"], .00601831)
        self.assertEqual(ref["savings"]["value_from"], DAY+"T10:15")
        later = self.compare({"accrual": "next_day"})["passive"]["savings"]
        self.assertEqual((later["interest"], later["net_interest"], later["accrual_minutes"]), (0, 0, 0))
        self.assertEqual(later["value_from"], "2025-03-04T00:00")

    def test_t10_fees_and_tax_apply_to_interest_only(self):
        ref = self.compare(dict(tax_pct=30, fees_base=.05), q=3)["passive"]
        raw = Profile.parse(sample_plan()["profile"]).costs.amount(101.50, 3, True)
        gross = raw * .02 * 340 / 525600
        self.assertEqual(ref["savings"]["interest"], round(gross, 8))
        self.assertEqual(ref["savings"]["tax_base"], round(gross * .30, 8))
        self.assertEqual(ref["savings"]["net_interest"], round(gross * .70 - .05, 8))
        self.assertEqual(ref["cash_net"], 0)
        missing = self.compare(dict(tax_pct=None))
        self.assertIn("savings_partial", missing["cautions"])
        self.assertIsNone(missing["passive"]["savings"]["net_interest"])

    def test_t10_no_rate_backfill_or_currency_swap(self):
        for changes, cause in [
            (dict(as_of="2025-03-04", valid_until="2025-03-04"), "savings_future"),
            (dict(source=""), "savings_missing"), (dict(source=None), "savings_missing"),
            (dict(annual_pct=None), "savings_missing"), (dict(as_of=None), "savings_missing"),
            (dict(accrual=None), "savings_missing"),
            (dict(currency="USD"), "savings_currency"),
            (dict(as_of="2025-02-01", valid_until="2025-03-01"), "savings_expired")
        ]:
            with self.subTest(changes=changes):
                plan = self.compare(changes)
                self.assertIn(cause, plan["cautions"])
                self.assertIsNone(plan["passive"]["savings"])
                self.assertEqual(plan["passive"]["cash_net"], 0)
                self.assertEqual(plan["passive"]["unavailable"], cause)


class PrivateOutputs(Local):
    def test_existing_targets_are_immutable_before_a_group_or_fetch(self):
        from common import csv_out, save, write_file
        from sources import get_reference, get_chart, get_news, get_snapshots
        from sample import files
        import package
        out = self.d / "used"
        out.mkdir()
        target = out / "bars.csv"
        target.write_bytes(b"fixture")
        snapshot = {p.name: p.read_bytes() for p in out.iterdir()}
        with patch("sources.read_url", side_effect=AssertionError("unexpected transport")) as transport:
            for fn, args in [
                (write_file, (target, b"changed")), (save, (target, {})), (csv_out, (target, ["x"], [])),
                (files, (out,)), (get_reference, (target,)), (get_chart, ("FICT", target)),
                (get_news, ("FICT", "UTC", target)), (get_snapshots, (out,)),
                (invoke, ("sample", "--out", out)), (invoke, ("demo", "--out", out, "--paths", 100)),
                (invoke, ("quick", "--symbol", "FICT", "--fx", 1, "--download", "--out", out)),
                (invoke, ("reference", "--download", "--out", out)),
                (invoke, ("universe", "--download", "--out", out)),
                (package.build, (out,)),
            ]:
                with self.subTest(operation=fn.__name__, first=str(args[0])):
                    with self.assertRaises((Problem, FileExistsError)):
                        fn(*args)
                    self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, snapshot)
            transport.assert_not_called()

    def test_every_calculation_reserves_a_new_directory(self):
        src = self.d / "source"
        invoke("sample", "--out", src)
        dest = self.d / "used"
        dest.mkdir()
        (dest / "unrelated.txt").write_bytes(b"safe")
        for args in [
            ("test", "--plan", src / "plan.json", "--bars", src / "bars.csv"),
            ("daily", "--bars", src / "bars.csv", "--through", DAY),
            ("universe", "--companies", self.d / "none", "--date", DAY),
            ("batch", "--manifest", src / "manifest.csv", "--profiles", src / "profiles.json",
             "--bars", src / "bars.csv", "--paths", 100),
        ]:
            with self.subTest(command=args[0]), self.assertRaisesRegex(Problem, "dossier"):
                invoke(*args, "--out", dest)
            self.assertEqual([x.name for x in dest.iterdir()], ["unrelated.txt"])
        with self.assertRaises(Problem):
            invoke("sample", "--out", self.d)
        with self.assertRaises(Problem):
            invoke("sample", "--out", src)

    def test_redact_uses_closed_categories_and_never_uses_free_text(self):
        from common import digest
        w, p = example_window()
        feed = self.d/"news.csv"
        feed.write_text("symbol,published,collected_at,kind,title,source\n"
                        f"PRIVATECASE,{DAY} 10:00,{DAY} 10:01,news,WITHHELD_MARKER,https://example.org/secret\n")
        doc = outcome(replace(w, symbol="PRIVATECASE"), p, paths=100, validation=0, event_path=feed)
        self.assertEqual(doc["evidence"]["items"][0]["title"], "WITHHELD_MARKER")
        doc["messages"].append("WITHHELD_MARKER")
        doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
        path = write_json(self.d / "private.json", doc)
        before = path.read_bytes()
        dest = self.d / "safe"
        result = invoke("redact", "--report", path, "--out", dest)
        self.assertEqual([p.name for p in dest.iterdir()], ["summary.json"])
        self.assertEqual(result, strictly_json(dest / "summary.json"))
        self.assertEqual(set(result), {"schema", "version", "paper_only", "synthetic", "state",
                                       "basis_status", "target_sign", "budget_status"})
        self.assertEqual(result["target_sign"], "positive")
        self.assertEqual(result["budget_status"], "exceeded")
        self.assertEqual(result["state"], "BLOCK")
        payload = json.dumps(result)
        for token in ("PRIVATECASE", "WITHHELD_MARKER", "2025-03-03", "USD", "EUR", doc["id"], "https",
                      "quantity", "symbol", "price", "cash", "101.5", "5000", "volume", "secret", "risk"):
            self.assertNotIn(token, payload)
        self.assertEqual(path.read_bytes(), before)
        with self.assertRaises(Problem):
            invoke("redact", "--report", path, "--out", dest)
        doc["state"] = "WITHHELD_MARKER"
        write_json(path, doc)
        with self.assertRaises(Problem):
            invoke("redact", "--report", path, "--out", self.d / "forged")

    def test_default_commands_have_no_network_side_effects(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("Unexpected network access")
        src, result = self.d / "source", self.d / "demo"
        with (patch("socket.socket.connect", side_effect=forbidden) as sockets,
              patch("socket.getaddrinfo", side_effect=forbidden) as dns,
              patch("sources.read_url", side_effect=forbidden) as transport):
            invoke("sample", "--out", src)
            invoke("demo", "--tape", "--paths", 100, "--validation", 0, "--out", result)
            invoke("test", "--plan", src / "plan.json", "--bars", src / "bars.csv",
                   "--paths", 100, "--validation", 0, "--out", self.d / "test")
            invoke("batch", "--manifest", src / "manifest.csv", "--bars", src / "bars.csv",
                   "--profiles", src / "profiles.json", "--paths", 100, "--out", self.d / "batch")
            invoke("redact", "--report", result / "report.json", "--out", self.d / "export")
            invoke("cost", "--plan", SKILL / "assets/price-check.json")
            invoke("fees", "--search", "CASH")
            for cmd, extra in (("chart", []), ("news", ["--timezone", "UTC"])):
                with self.assertRaises(Problem):
                    invoke(cmd, "--file", self.d / cmd, "--symbol", "FICT", *extra)
            for mock in (sockets, dns, transport):
                mock.assert_not_called()

    def test_reject_identifiers_in_labels_and_private_source_parameters(self):
        from batch import specs
        raw = sample_plan()["profile"]
        raw["market"]["timezone"] = "case@example.org"
        with self.assertRaises(Problem):
            Profile.parse(raw)
        p = write_json(self.d / "profiles.json", {"case@example.org": sample_plan()["profile"]})
        with self.assertRaises(Problem):
            specs(self.d / "none", p)
        fixture = self.d / "events.csv"
        for value in ["https://example.org/a?user=private", "https://name@example.org/a",
                      "https://example.org/a#private"]:
            fixture.write_text("symbol,published,kind,title,source\n"
                               + f"FICT,{DAY} 10:15,news,Test,{value}\n")
            with self.assertRaises(Problem):
                events(fixture, "FICT", DAY, "10:15")


class OperationalConsistency(Local):
    def test_reference_uses_its_own_dated_profile_with_an_offline_stand_in(self):
        import reference
        # Test wiring only, never fetch or claim reproduction of the external price series.
        w, _ = example_window()
        def window_loader(path, symbol, market, day, at):
            w.market = market
            w.date = day
            w.symbol = symbol
            return w
        answer = {"counts": [2938, 2548, 4514], "historical": [13, 15, 5]}
        with (patch("reference.file_digest", return_value=reference.FIXTURE),
              patch("reference.yahoo_window", side_effect=window_loader),
              patch("reference.reference", return_value=answer),
              patch("sources.read_url", side_effect=AssertionError("network"))):
            doc = invoke("reference", "--chart", self.d / "offline.gz", "--out", self.d / "replay",
                         "--paths", 100, "--validation", 0)
        self.assertTrue(doc["synthetic"])
        self.assertEqual(doc["sizing"]["basis"]["fx_entry"]["as_of"], "2026-10-16")
        self.assertEqual(doc["sizing"]["basis"]["price_unit"], "USD")

    def test_bad_units_exclude_only_the_affected_batch_symbol(self):
        from sample import files
        src = self.d / "source"
        files(src, 2, days=16)
        p = src / "bars.csv"
        lines = p.read_text().splitlines()
        p.write_text("\n".join([lines[0] + ",price_unit", lines[1] + ",GBp",
                                  *(x + ",USD" for x in lines[2:])]) + "\n")
        target = self.d / "result"
        report = invoke("batch", "--manifest", src / "manifest.csv", "--profiles", src / "profiles.json",
                        "--bars", p, "--paths", 100, "--out", target)
        self.assertEqual((report["requested"], report["states"]["INVALID"], report["simulated"]), (2,1,1))
        with (target / "results.csv").open(encoding="utf-8-sig") as f:
            invalid, valid = csv.DictReader(f)
        self.assertEqual(invalid["state"], "INVALID")
        self.assertEqual(invalid["net_target"], "")
        self.assertEqual(valid["price_unit"], "USD")
        self.assertEqual(valid["basis_status"], "conditional")
        self.assertGreater(float(valid["round_trip_slip_fx_guard_loss"]), float(valid["guard_loss"]))

    def test_saved_report_cannot_approve_unknown_inputs(self):
        from common import digest
        from paper import decision
        w, profile = example_window()
        report = outcome(w, profile, paths=100, validation=0)
        report.update(cautions=[], blocks=[], state="PAPER", synthetic=False,
                      provenance={"prices": "historical", "assumptions": "declared"})
        report["execution"].update(capacity="sufficient", unconfirmed=0, missed_target=0,
                                   assumed=report["execution"]["sessions"])
        report["id"] = digest({k: v for k, v in report.items() if k != "id"})
        path = write_json(self.d / "review.json", report)
        with self.assertRaises(Problem):
            decision(path, report["id"], "accept", self.d / "notes")
        self.assertFalse((self.d / "notes").exists())

    def test_old_schema_and_partial_proof_cannot_be_redacted(self):
        from common import digest
        w, profile = example_window()
        for case in ("old", "missing_basis", "missing_coverage"):
            doc = outcome(w, profile, paths=100, validation=0)
            if case == "old":
                doc["schema"] = "trade-replay/2"
            elif case == "missing_basis":
                doc["sizing"].pop("basis")
            else:
                doc["data"].pop("coverage")
            doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
            with self.assertRaises(Problem):
                invoke("redact", "--report", write_json(self.d / "old.json", doc), "--out", self.d / case)
            self.assertFalse((self.d / case).exists())
