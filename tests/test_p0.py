"""Offline regression witnesses T01–T07. Prices and positions are fictitious."""
from base import Local, SKILL

import csv
import hashlib
import json
import subprocess
import sys
from dataclasses import asdict, replace
from decimal import Decimal
from datetime import datetime, timezone
from zipfile import ZipFile

import package
import test_sources
from basket import assess_basket
from batch import run as run_batch
from common import Problem, RELEASE, VERSION, digest, save, strictly_json
from economics import Costs, Limits
from engine import Profile, outcome, parse_case, verify_report, load_window
from evaluate import evaluate
from market import Market, Window, Bar
from openings import first_cross
from paper import check_after, decision
from pricing import apply_equity, catalogue
from run import execute, parser
from sample import days_before, files, sample_plan
from simulation import make_blocks, resolve, simulate, tails
from tape import capsule

ZERO = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
LEVELS = (130, 127.54, 133)
LIMITS = Limits(3000, 0, 3000, 200, 200, 10)


def contact(rows=None):
    flat = Bar(130, 130, 130, 130, 100)
    series = [flat, flat, *(rows or [Bar(130, 130, 127.54, 130, 100), Bar(130, 134, 130, 133, 100)]), flat, flat]
    prior = [(d, series) for d in days_before("2025-03-03", 15)]
    market = Market("EUR", "Europe/Paris", ((570, 600),), .01)
    window = Window("FICT", market, "2025-03-03", prior, series[:2], {})
    return window, Profile(market, ZERO, LIMITS, "10:00", 1, 1, 6, 15)


def doc_for_followup():
    w, p = contact()
    p = replace(p, limits=replace(p.limits, max_fill_quantity=p.limits.quantity))
    return outcome(w, p, LEVELS, synthetic=True, paths=100, validation=0)


def fee_break_examples():
    """Enumerate every internal step in the installed fee book using independent decimal arithmetic."""
    for row in catalogue()["equity"]:
        fee = row["fee"]
        if not fee.get("brackets"):
            continue
        bands = [tuple(Decimal(str(v)) for v in b) for b in fee["brackets"]]
        fixed = Decimal(str(fee.get("fixed_quote", 0)))

        def charge(nominal):
            for through, floor, bps in bands:
                if nominal <= through:
                    return fixed + max(floor, nominal * bps / 10000)
            raise AssertionError("Amount above the final band")

        for bound, _, _ in bands[:-1]:
            q = max(1, int(bound) // 100)
            k = int(bound * Decimal("10.2") / q)
            prices = [Decimal(i) / 10 for i in range(k * 95 // 100, k + 1)]
            stop = prices[-1]
            prices.append(stop * Decimal(".95"))
            for slip, spread in ((0, 0), (15, 20)):
                drag = Decimal(slip + spread // 2) / 10000
                purchase = (stop + Decimal(".1")) * q * (1 + drag)
                debit = purchase + charge(purchase)
                sales = [(p * q * (1 - drag), p) for p in prices]
                credit, price = min((n - charge(n), p) for n, p in sales)
                yield (row["id"], q, float(stop), slip, spread, float(debit - credit), float(price))


class EconomicRegressions(Local):
    def test_t01_hits_at_thresholds_and_misses_at_one_tick(self):
        for first, second, target, label, expected in [
            (Bar(130, 130, 127.54, 130, 100), Bar(130, 134, 130, 133, 100), 133, "stop", -24.60),
            (Bar(130, 130.46, 130, 130, 100), Bar(130, 130, 127, 129, 100), 130.46, "target", 4.60),
            (Bar(130, 130, 127.55, 130, 100), Bar(130, 134, 130, 133, 100), 133, "target", 30),
            (Bar(130, 130.45, 130, 130, 100), Bar(130, 130, 127, 129, 100), 130.46, "stop", -24.60),
        ]:
            with self.subTest(target=target, expected=expected):
                doc = outcome(*contact([first, second]), (130, 127.54, target), synthetic=True, validation=0)
                for key, n in [("sim", 10000), ("intact", 15)]:
                    self.assertEqual(doc[key]["counts"][label], n)
                    self.assertEqual(doc[key]["mean_net"], expected)
        self.assertIsNone(resolve(130, 132.999999, 127.540001, 127.54, 133))
        self.assertEqual(resolve(126, 134, 125, 127.54, 133), (1, 126))

    def test_t01_contiguous_single_bar_blocks_keep_the_same_price_scale(self):
        # 15 copies of one session. An uninterrupted sequence is exactly the intact day.
        for n, state, factor, which in ((74, 220, 1, 1), (74, 67, 1.73, 0), (74, 117, 1.73, 1),
                                        (235, 24, 1, 1), (235, 96, 1, 0)):
            with self.subTest(blocks=n, scale=factor, side=which):
                def scaled(o, h, low, c):
                    return Bar(o / factor, h / factor, low / factor, c / factor, 100)

                bars = [scaled(130, 130, 130, 130)] * 2
                for _ in range(n):
                    state = state * 48271 % 2147483647
                    p = (12800 + state % 401) / 100
                    bars.append(scaled(p, p, p, p))
                stop = scaled(130, 130, 127.54, 130)
                target = scaled(130, 133, 130, 130)
                bars.extend((stop, target) if which == 1 else (target, stop))
                past = [(d, bars) for d in days_before("2025-03-03", 15)]
                expected = (which, 127.54 if which else 133)
                self.assertEqual(tails(past, LEVELS, 1, len(bars) - 1, .01), [expected] * 15)
                blocks = make_blocks(past, 1, len(bars) - 1, 1)
                self.assertEqual(simulate(blocks, LEVELS, 100, 19, .01), [expected] * 100)

    def test_t02_typos_in_profile(self):
        with self.assertRaisesRegex(Problem, "sell_levy_bp"):
            Costs.from_dict({**asdict(ZERO), "sell_levy_bp": 50}, "EUR")
        with self.assertRaisesRegex(Problem, "commited_risk"):
            Limits.from_dict({**asdict(LIMITS), "commited_risk": 10})
        for key, value in (("fx_bps", "0"), ("buy_levy_bps", False), ("spread_bps", None),
                           ("sell_bps", float("inf")), ("minimum_quote", float("nan"))):
            with self.subTest(field=key), self.assertRaisesRegex(Problem, key):
                Costs.from_dict({**asdict(ZERO), key: value}, "EUR")
        for key in ("quantity", "committed_risk", "max_fill_quantity"):
            with self.assertRaisesRegex(Problem, key):
                Limits.from_dict({**asdict(LIMITS), key: "0"})
        for rate, expected in [(0, 20), (50, -30.10)]:
            c = replace(ZERO, sell_levy_bps=rate)
            self.assertEqual(replace(LIMITS, quantity=100).check((100, 99, 100.2), c, .01)["target_net"], expected)

    def test_t03_named_terms_must_match_local_schedule(self):
        raw = strictly_json(SKILL / "assets/price-check.json")
        profile, _, day, at, levels = parse_case(raw)
        c = apply_equity(profile.costs, "SAXO-BE-NASDAQ-BRONZE")
        correct = replace(profile, costs=c).assess(levels, day, at)
        self.assertEqual((correct["target_net"], correct["break_even_limit"]), (-.4846, 370.59))
        self.assertIn("costs_exceed_target", correct["blocks"])
        fake = replace(c, commission_bps=0, minimum_quote=0)
        with self.assertRaises(Problem):
            replace(profile, costs=fake).assess(levels, day, at)
        raw["profile"]["costs"] = asdict(fake)
        with self.assertRaises(Problem):
            parse_case(raw)
        # Levies and currency conversion can vary independently of the broker's commission.
        custom_fx = replace(c, fx_bps=0, sell_levy_bps=3)
        self.assertEqual(Costs.from_dict(asdict(custom_fx), "USD"), custom_fx)
        custom = replace(fake, tariff="CUSTOM")
        self.assertEqual(Costs.from_dict(asdict(custom), "USD"), custom)
        named = replace(profile, costs=c, fees_checked_for=day).assess(levels, day, at)
        self.assertIsNone(named["fees_checked_for"])
        self.assertIn("fees_unconfirmed", named["cautions"])
        for bad in (replace(c, fixed_quote=1), replace(c, sell_bps=0),
                    replace(apply_equity(ZERO, "BOLERO-DE"), brackets=())):
            with self.assertRaises(Problem):
                bad.verify_tariff()

    def test_t04_bracket_jump_inside_gap_and_shared_risk(self):
        c = apply_equity(ZERO, "BOLERO-DE")
        limits = Limits(2200, 0, 1200, 85, 170, 1)
        plan = limits.check((1060, 1052.63, 1100), c, .01)
        # Independent oracle in cents, including the first tick of the higher commission.
        loss, price = max((107500 - p + (500 if p <= 100000 else 1500), p) for p in range(99999, 105264))
        self.assertEqual((loss, price), (8999, 100001))
        self.assertEqual(plan["guard_loss"], loss / 100)
        self.assertEqual(plan["guard_price"], price / 100)
        self.assertEqual(plan["gap_5_tick_net"], -80.01)
        self.assertEqual(plan["gap_overshoot"], 4.99)
        self.assertEqual(plan["affordable_with_risk"], 0)
        self.assertIn("gap_budget", plan["blocks"])
        boundary = replace(limits, risk=89.99).check((1060, 1052.63, 1100), c, .01)
        self.assertEqual(boundary["base_blocks"], [])
        self.assertEqual(boundary["blocks"], ["stress_budget"])
        raw = sample_plan()
        raw["levels"] = {"entry": 1060, "stop": 1052.63, "target": 1100}
        raw["profile"]["market"]["quote"] = "EUR"
        raw["profile"]["market"]["price_unit"] = "EUR"
        raw["profile"].update(costs=asdict(c), limits=asdict(limits))
        basket = assess_basket([raw, {**raw, "symbol": "FICTB"}])
        self.assertEqual((basket["guard_loss"], basket["daily_overshoot"]), (179.98, 9.98))
        self.assertIn("basket_daily_budget", basket["blocks"])
        self.assertEqual(basket["state"], "BLOCK")

    def test_t04_worst_tick_is_recomputed_at_each_quantity(self):
        c = apply_equity(ZERO, "BOLERO-DE")
        limits = Limits(2200, 0, 1200, 85, 170, 10)

        def fee(cents):
            return 250 if cents <= 25000 else (500 if cents <= 100000 else 1500)

        losses = []
        for qty in range(1, 12):
            debit = 10600 * qty + fee(10600 * qty)
            loss = max(debit - p * qty + fee(p * qty) for p in range(9999, 10527))
            losses.append(loss)
            plan = replace(limits, quantity=qty).check((106, 105.26, 110), c, .01)
            self.assertEqual(plan["guard_loss"], loss / 100)
            self.assertEqual("gap_budget" in plan["blocks"], loss > 8500)
        self.assertEqual(losses, sorted(losses))
        self.assertEqual(sum(v <= 8500 for v in losses), 9)
        self.assertEqual(plan["affordable_with_risk"], 9)

    def test_t04_after_execution_drag_independent_decimal_oracle(self):
        c = replace(ZERO, brackets=((95, 0, 0), (500, 10, 0)), spread_bps=20, slippage_bps=15)
        limits = Limits(200, 0, 200, 24, 24, 1)
        plan = limits.check((100, 99, 125), c, .01)

        def loss(i):
            sale = Decimal(i) / 100 * Decimal("0.9975")
            return Decimal("110.25") - sale + (10 if sale > 95 else 0)
        worst, i = max((loss(i), i) for i in range(9405, 9901))
        self.assertAlmostEqual(plan["guard_loss"], float(worst), delta=1e-6)
        self.assertEqual(plan["guard_price"], i / 100)

    def test_t04_every_internal_commission_break(self):
        quotes = {row["id"]: row["quote"] for row in catalogue()["equity"]}
        examples = list(fee_break_examples())
        self.assertEqual(len(examples), 514)
        for name, q, stop, slip, spread, loss, price in examples:
            with self.subTest(tariff=name, size=q, stop=stop, slip=slip):
                unit = quotes[name]
                base = replace(ZERO, base=unit, quote=unit, slippage_bps=slip, spread_bps=spread)
                limits = Limits(500000, 0, 500000, loss - .00001, loss + .01, q)
                levels = (round(stop + .1, 1), stop, round(stop + .2, 1))
                plan = limits.check(levels, apply_equity(base, name), .1)
                self.assertAlmostEqual(plan["guard_loss"], loss, delta=1e-6)
                self.assertEqual(plan["guard_price"], price)
                self.assertIn("gap_budget", plan["blocks"])
                self.assertNotIn("daily_gap_budget", plan["blocks"])
                self.assertLess(plan["affordable_with_risk"], q)

    def test_p0_08_reject_old_reports_even_with_a_consistent_checksum(self):
        doc = doc_for_followup()
        self.assertEqual(doc["version"], RELEASE)
        self.assertNotEqual(doc["version"], "trade-replay/0.2.0")
        for key, old in [("version", "trade-replay/0.2.0"), ("schema", "trade-replay/1"),
                         ("execution", {}), ("data", {}), ("provenance", {}), ("price_model_only", False)]:
            altered = {**doc, key: old}
            altered["id"] = digest({k: v for k, v in altered.items() if k != "id"})
            with self.assertRaises(Problem):
                verify_report(altered)
            path = self.d / (key + ".json")
            save(path, altered)
            with self.assertRaises(Problem):
                decision(path, altered["id"], "reject", self.d)
            with self.assertRaises(Problem):
                check_after(altered, self.d / "absent.csv")


class OfflineRelease(Local):
    def test_p0_08_portable_release_reproduces_offline_demo(self):
        # Build in isolated directories. The command below has no dependency on the parent checkout.
        for folder in ("first", "second"):
            subprocess.run([sys.executable, "-B", str(package.ROOT / "tools/package.py"), "--out", folder],
                           check=True, capture_output=True, cwd=self.d)
        first = self.d / "first"
        checksums = (first / "SHA256SUMS.txt").read_text().splitlines()
        self.assertEqual(len(checksums), 2)
        for line in checksums:
            checksum, archive = line.split()
            payload = (first / archive).read_bytes()
            self.assertEqual(hashlib.sha256(payload).hexdigest(), checksum)
            self.assertEqual(payload, (self.d / "second" / archive).read_bytes())
        with ZipFile(first / "trade-replay-lab.zip") as source:
            self.assertIn("trade-replay-lab/tests/test_p0.py", source.namelist())
            self.assertIn("trade-replay-lab/tests/portable.test.mjs", source.namelist())
        with ZipFile(first / "trade-replay.zip") as skill:
            skill.extractall(self.d)
        folder = self.d / "trade-replay"
        self.assertIn(f'version: "{VERSION}"', (folder / "SKILL.md").read_text(encoding="utf-8"))
        self.assertTrue((folder / "assets/fee-book.json").is_file())
        run = subprocess.run([sys.executable, "-B", "scripts/run.py", "demo", "--tape", "--out", "../demo"],
                             cwd=folder, capture_output=True, check=True)
        doc = verify_report(strictly_json(self.d / "demo/report.json"))
        self.assertEqual(json.loads(run.stdout)["id"], doc["id"])
        self.assertTrue(doc["synthetic"])
        self.assertEqual(doc["state"], "BLOCK")
        self.assertEqual(doc["blocks"], ["gap_budget", "stress_budget", "negative_net"])
        self.assertEqual(doc["sim"]["n"], 10000)
        self.assertEqual(doc["sim"]["mean_net"], -7.733670)
        self.assertEqual(doc["execution"]["sessions"], 60)
        plan = doc["sizing"]
        self.assertEqual(plan["target_net"], 1.316670)
        self.assertEqual(plan["guard_loss"], 36.132538)
        self.assertEqual(plan["passive"]["savings"]["interest"], .00601831)
        self.assertEqual(strictly_json(self.d / "demo/bars.json")["schema"], "trade-bars/4")
        html = (self.d / "demo/report.html").read_text(encoding="utf-8")
        self.assertIn("Exécution hypothétique", html)
        self.assertIn("Données fictives", html)
        self.assertNotIn("<script", html)


class SourcesAndFollowup(Local):
    def setUp(self):
        super().setUp()
        self.chart = test_sources.ScanAndForecast().make_chart()
        self.series = self.chart["chart"]["result"][0]
        self.path = self.d / "chart.json"
        self.calls = 0

    def quick(self, *args):
        self.calls += 1
        self.result = self.d / f"result-{self.calls}"
        self.path.write_text(json.dumps(self.chart), encoding="utf-8")
        return execute(parser().parse_args([
            "quick", "--profile", str(SKILL / "assets/example.json"), "--symbol", "FICT",
            "--chart", str(self.path), "--out", str(self.result), "--paths", "100", "--validation", "0",
            "--tape", *args,
        ]))

    def test_t05_quick_and_tape_are_not_historical(self):
        terminal = self.quick()
        doc = strictly_json(self.result / "report.json")
        for source in (terminal, doc, strictly_json(self.result / "bars.json")):
            self.assertTrue(source.get("synthetic"))
            self.assertEqual(source["provenance"]["assumptions"], "synthetic")
            self.assertIn("prices", source["provenance"])
        self.assertIn("synthetic", doc["cautions"])
        page = (self.result / "report.html").read_text(encoding="utf-8")
        self.assertIn("Données fictives", page)
        self.assertNotIn("Rejeu historique", page)
        with self.assertRaises(Problem):
            decision(self.result / "report.json", doc["id"], "accept", self.d)

    def test_t05_wait_and_missing_keep_provenance(self):
        self.series["meta"]["regularMarketTime"] -= 1
        self.assertEqual(self.quick()["state"], "WAIT")
        self.assertTrue(strictly_json(self.result / "wait.json").get("synthetic"))
        src = self.d / "input"
        files(src, 2, days=16)
        with (src / "manifest.csv").open("a") as f:
            f.write("LOST,test,2025-03-03,10:15\n")
        agg = run_batch(src / "bars.csv", src / "manifest.csv", src / "profiles.json",
                        self.d / "out", paths=100, synthetic=True)
        self.assertTrue(agg["synthetic"])
        with (self.d / "out/results.csv").open(encoding="utf-8-sig") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row.get("synthetic", "").lower(), "true")
            self.assertEqual(row["price_origin"], "synthetic")
            self.assertIn("assumption_origin", row)
            if row["paths"]:
                self.assertIn("synthetic", row["reason"].split("|"))

    def test_t05_original_csv_and_unmarked_batch(self):
        src = self.d / "input"
        files(src, 1, days=16)
        path = src / "bars.csv"
        args = path, src / "manifest.csv", src / "profiles.json"
        self.assertEqual(run_batch(*args, self.d / "first", paths=100)["price_origins"], {"synthetic": 1})
        with self.assertRaises(Problem):
            run_batch(*args, self.d / "conflict", paths=100, synthetic=False)
        spec = strictly_json(src / "profiles.json")
        spec["test"].pop("savings")
        spec["test"].pop("basis")
        spec["test"]["market"].pop("calendar")
        spec["test"].pop("synthetic")
        (src / "profiles.json").write_text(json.dumps(spec), encoding="utf-8")
        path.write_text("\n".join(line.rsplit(",", 1)[0] for line in path.read_text().splitlines()) + "\n")
        agg = run_batch(*args, self.d / "unmarked", paths=100)
        self.assertEqual(agg["price_origins"], {"unknown": 1})
        self.assertNotIn("PAPER", agg["states"])
        self.assertIn("origin_unknown", (self.d / "unmarked/results.csv").read_text(encoding="utf-8-sig"))
        declared = run_batch(*args, self.d / "declared", paths=100, synthetic=True)
        self.assertEqual(declared["price_origins"], {"synthetic": 1})
        self.assertEqual(declared["assumption_origins"], {"declared": 1})

    def test_t05_historical_prices_and_example_budget_stay_distinct(self):
        source = SKILL / "assets/price-check.json"
        for cmd in (["cost"], ["compare", "--tariff", "SAXO-BE-NASDAQ-BRONZE"]):
            output = execute(parser().parse_args([*cmd, "--plan", str(source)]))
            self.assertTrue(output["synthetic"])
            self.assertEqual(output["provenance"], {"prices": "historical", "assumptions": "synthetic"})
        raw = strictly_json(source)["profile"]
        self.assertEqual(Profile.parse(raw).origins()["assumptions"], "synthetic")
        with self.assertRaises(Problem):
            Profile.parse({**raw, "synthetic": "false"})

    def test_t05_chart_marker_cannot_be_overwritten(self):
        self.series["meta"]["synthetic"] = True
        with self.assertRaises(Problem):
            self.quick("--historical")
        self.chart["synthetic"] = False
        with self.assertRaises(Problem):
            self.quick()
        self.chart["synthetic"] = True
        self.assertEqual(self.quick()["provenance"]["prices"], "synthetic")

    def test_t05_walk_forward_and_followup_provenance(self):
        self.chart["synthetic"] = True
        save(self.path, self.chart)
        plan = sample_plan()
        plan["profile"].pop("savings")
        plan["profile"].pop("basis")
        plan["profile"]["market"].pop("calendar")
        plan["profile"].pop("synthetic")
        result = evaluate([(sym, self.path, plan["profile"], plan["date"]) for sym in ("FICT", "OTHER")],
                          100, self.d / "walk")
        self.assertTrue(result["synthetic"])
        self.assertTrue(result["skipped"][0]["synthetic"])
        self.assertTrue(result["metrics"][0]["synthetic"])
        self.assertEqual(result["metrics"][0]["assumption_origin"], "declared")
        self.assertEqual(result["metrics"][0]["basis_status"], "conditional")
        self.assertEqual(result["metrics"][0]["calendar_status"], "unknown")
        with (self.d / "walk/walk.csv").open(encoding="utf-8-sig") as file:
            rows = list(csv.DictReader(file))
        self.assertTrue(rows)
        self.assertTrue(all(r["synthetic"] == "True" and r["price_origin"] == "synthetic" for r in rows))
        self.assertTrue(all(r["scenario_date"] == plan["date"] and r["constant_scenario_costs"] == "True"
                            for r in rows))
        path = self.d / "after.csv"
        path.write_text("symbol,date,time,open,high,low,close,volume,synthetic\n"
                        "FICT,2025-03-03,09:40,130,134,129,133,100,true\n")
        doc = outcome(*contact(), LEVELS, paths=100, validation=0)
        self.assertFalse(doc["synthetic"])
        observation = check_after(doc, path)
        self.assertTrue(observation["synthetic"])
        self.assertEqual(observation["followup_origin"], "synthetic")

    def test_t06_early_close_in_quick_and_explicit_replay(self):
        start = self.series["timestamp"][-9]
        self.series["meta"]["currentTradingPeriod"] = {"regular": {"start": start, "end": start + 210*60}}
        with self.assertRaises(Problem):
            self.quick()
        with self.assertRaises(Problem):
            load_window(sample_plan(), self.path, "chart")
        self.assertFalse((self.result / "report.json").exists())
        plan = sample_plan()
        plan["profile"]["until"] = "12:55"
        w, _, _ = load_window(plan, self.path, "chart")
        self.assertEqual(w.asof, "10:15")
        for bad in ([], {"regular": {}}, {"regular": {"start": start, "end": start + 86400}},
                    {"regular": {"start": start + 300, "end": start + 210*60}}):
            self.series["meta"]["currentTradingPeriod"] = bad
            with self.assertRaises(Problem):
                self.quick()

    def test_t06_older_signal_has_explicit_asof_status(self):
        q = self.series["indicators"]["quote"][0]
        self.series["timestamp"].append(self.series["timestamp"][-1] + 300)
        for items in q.values():
            items.append(items[-1])
        self.series["meta"]["regularMarketTime"] += 300
        save(self.path, self.chart)
        p = Profile.parse(sample_plan()["profile"])
        w = first_cross(self.path, "FICT", p, datetime.fromtimestamp(self.series["meta"]["regularMarketTime"], timezone.utc))
        self.assertEqual(w.asof, "10:15")
        d = outcome(w, p, paths=100, validation=0)
        self.assertIn("stale", d["cautions"])
        self.assertEqual(d["data"]["last_closed"], "10:20")
        self.assertEqual(capsule(w, p)["last_closed"], "10:20")

    def test_t06_at_cut_cannot_be_accepted_after_next_bar(self):
        # Isolate the time gate with a local, otherwise eligible record.
        doc = doc_for_followup()
        doc.update(cautions=[], blocks=[], state="PAPER", synthetic=False,
                   provenance={"prices": "historical", "assumptions": "declared"})
        doc["execution"]["capacity"] = "sufficient"
        doc["data"]["timing"] = "at_cut"
        doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
        path = self.d / "expired.json"
        save(path, doc)
        with self.assertRaisesRegex(Problem, "périmé"):
            decision(path, doc["id"], "accept", self.d)
        self.assertFalse((self.d / (doc["id"] + ".json")).exists())

    def test_t07_intact_days_exclude_unfilled_gains(self):
        for v in (0, None, 3):
            w, p = contact([Bar(130, 134, 129, 133, v), Bar(125, 126, 124, 125, 100)])
            doc = outcome(w, p, LEVELS, paths=100, validation=0)
            self.assertTrue(doc["price_model_only"])
            self.assertEqual(doc["intact"]["mean_net"], 30)
            self.assertIn("volume_uncertain", doc["cautions"])
            ex = doc["execution"]
            alt = ex["volume_only"]
            self.assertEqual((alt["assumed"], ex["missed_target"], alt["counts"]["stop"]), (15, 15, 15))
            self.assertEqual((alt["mean_net"], alt["positive_net"]), (-50, 0))
            self.assertEqual((ex["assumed"], ex["mean_net"]), (0, None))
            cap = replace(p, limits=replace(p.limits, max_fill_quantity=p.limits.quantity))
            priced = outcome(w, cap, LEVELS, paths=100, validation=0)["execution"]
            self.assertEqual((priced["assumed"], priced["mean_net"]), (0, None))
            self.assertEqual(priced["volume_only"], alt)
        w, p = contact([Bar(134, 134, 125, 130, 0), Bar(125, 126, 124, 125, 100)])
        ex = outcome(w, p, LEVELS, paths=100, validation=0)["execution"]
        self.assertEqual((ex["missed_target"], ex["unconfirmed"], ex["mean_net"]), (15, 15, None))

    def test_t07_volume_at_entry_and_declared_capacity(self):
        w, p = contact()
        for volume, label in ((0, "zero"), (None, "missing"), (5, "insufficient")):
            w.current[-1] = w.current[-1]._replace(v=volume)
            doc = outcome(w, p, LEVELS, paths=100, validation=0)
            ex = doc["execution"]
            self.assertEqual((ex["entry_volume_state"], ex["assumed"], ex["mean_net"]), (label, 0, None))
            self.assertEqual("entry_volume" in doc["blocks"], volume is not None)
            self.assertEqual("volume_unknown" in doc["cautions"], volume is None)
        w, p = contact()
        p = replace(p, limits=replace(p.limits, max_fill_quantity=0))
        doc = outcome(w, p, LEVELS, paths=100, validation=0)
        self.assertEqual(doc["execution"]["assumed"], 0)
        self.assertIn("liquidity", doc["blocks"])

    def test_t07_time_exit_after_limit_miss(self):
        path = self.d / "expiry.csv"
        path.write_text("symbol,date,time,open,high,low,close,volume\n"
                        "FICT,2025-03-03,09:40,130,134,129,133,0\n"
                        "FICT,2025-03-03,09:45,131,132,129,130,100\n"
                        "FICT,2025-03-03,09:50,130,131,129,130,100\n"
                        "FICT,2025-03-03,09:55,130,131,128,129,100\n")
        obs = check_after(doc_for_followup(), path)
        self.assertEqual((obs["status"], obs["net"]), ("unfilled", None))
        self.assertEqual(obs["without_target"]["status"], "time")
        self.assertEqual(obs["without_target"]["net"], -10)

    def test_t07_target_touch_and_alternative_exit(self):
        doc = doc_for_followup()
        path = self.d / "track.csv"
        header = "symbol,date,time,open,high,low,close,volume\n"
        for volume, label in [("0", "zero"), ("", "missing"), ("3", "insufficient"), ("100", "sufficient")]:
            with self.subTest(volume=volume):
                data = header + f"FICT,2025-03-03,09:40,130,134,129,133,{volume}\n"
                path.write_text(data)
                result = check_after(doc, path)
                self.assertEqual(result["touch"]["status"], "target")
                self.assertEqual(result["touch"]["volume_state"], label)
                self.assertEqual(result["without_target"]["status"], "waiting")
                if label != "sufficient":
                    self.assertIsNone(result.get("net"))
                    self.assertNotEqual(result["status"], "target")
                else:
                    self.assertEqual(result["net"], 30)
                    self.assertTrue(result["assumed_fill"])
                path.write_text(data + "FICT,2025-03-03,09:45,125,126,124,125,100\n")
                variant = check_after(doc, path)["without_target"]
                self.assertEqual((variant["status"], variant["net"]), ("stop", -50))
