"""P2. All scenarios, bars, budgets and declarations are test fixtures."""
from base import Local, SKILL

import csv
import json
from dataclasses import asdict, replace
from unittest.mock import patch

from basket import assess_basket
from common import Problem, digest, strictly_json
from economics import Costs, Limits
from engine import outcome, parse_case
from run import execute, parser
from sample import example_window, sample_plan

DAY = "2025-03-03"
T10 = dict(entry=101.50, stop=100.20, target=103.45)
BUDGET = Limits(1700, 100, 1200, 70, 120, 10, 10, 10)


def invoke(*args):
    return execute(parser().parse_args([str(x) for x in args]))


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def scenario(symbol="FICT", limits=BUDGET, capital=2000):
    raw = sample_plan()
    raw.update(symbol=symbol, levels=dict(entry=100, stop=99, target=102))
    raw["profile"].update(costs=asdict(Costs("EUR", "USD", 1, 0, 0, 0, 0, 0, 0)),
                          limits=asdict(limits), capital_base=capital)
    return raw


def demo_doc():
    return outcome(*example_window(), synthetic=True, paths=100, validation=0)


class Card(Local):
    def test_t10_pretrade_does_not_run_replay(self):
        path = SKILL / "assets/example.json"
        with patch("engine.simulate", side_effect=AssertionError):
            data = invoke("card", "--profile", path, "--symbol", "FICT", "--entry", "101.5",
                          "--stop", "100.20", "--target", "103.45", "--qty", 5, "--out", self.d / "fiche")
        self.assertEqual(data["state"], "BLOCK")
        self.assertIn("1,13", data["verdict"])
        self.assertTrue(data["synthetic"])
        self.assertEqual(data["sizing"]["break_even_limit"], 103.16)
        self.assertEqual(data["sizing"]["break_even_market"], 103.19)
        self.assertEqual(data["sizing"]["passive"]["savings"]["interest"], .00601831)
        self.assertEqual(data["funding"]["entry_convention"], "cut_close")
        self.assertEqual(strictly_json(self.d / "fiche/card.json"), data)
        self.assertNotIn("sim", data)
        for label, expect in (("target", 1.316670), ("stop", -13.503238), ("gap", -36.132538)):
            line = data["lines"][label]
            self.assertAlmostEqual(line["net"], expect, delta=1e-6)
            self.assertAlmostEqual(line["net"], line["gross"] - line["cost"])
            self.assertAlmostEqual(line["net"], line["exit"]["total"] - line["entry"]["total"])
            self.assertAlmostEqual(line["cost"], sum(line[leg][field] for leg in ("entry", "exit")
                                                     for field in ("commission", "tax", "fx", "slippage", "spread")))
        page = (self.d / "fiche/card.html").read_text(encoding="utf-8")
        self.assertLess(page.index("1,13"), page.index("1,32"))
        for token in ("10:15", "15:55", "FICT", "103,16", "91,12", "36,13", "0,00601831",
                      "USD", "EUR", "Courtage", "Glissement", "SYNTHETIC", "Fiscalité", "2025-03-03"):
            self.assertIn(token, page)
        self.assertNotIn("<script", page.lower())
        self.assertEqual(len(list(self.d.iterdir())), 1)

    def test_t10_replay_preserves_blocks_and_report_id(self):
        doc = demo_doc()
        path = write_json(self.d / "r", doc)
        card = invoke("card", "--report", path)
        self.assertEqual((card["id"], card["blocks"]), (doc["id"], doc["blocks"]))
        self.assertEqual(card["funding"], doc["funding"])
        self.assertEqual(card["state"], "BLOCK")
        doc["funding"]["held_loss"] = 0
        with self.assertRaises(Problem):
            invoke("card", "--report", write_json(path, doc))

    def test_preview_plan_no_record(self):
        raw = scenario()
        card = invoke("card", "--plan", write_json(self.d / "p", raw))
        self.assertEqual(card["state"], "REVIEW")
        self.assertNotIn("id", card)
        self.assertEqual(list(self.d.iterdir()), [self.d / "p"])
        self.assertAlmostEqual(card["funding"]["held_cash"], 1002.5)
        self.assertAlmostEqual(card["funding"]["held_loss"], 66.69077306733152, places=6)
        self.assertAlmostEqual(card["funding"]["risk_pct"], 66.69077306733152 / 20)


class Reservations(Local):
    def test_cumulative_holds_and_no_double_external_commitment(self):
        basket = assess_basket([scenario(), scenario("TWO")])
        self.assertTrue(all(x["state"] == "REVIEW" for x in basket["cases"]))
        self.assertEqual(basket["state"], "BLOCK")
        view = basket["reservation"]
        self.assertEqual(view["cash_after_reserve"], 1600)
        self.assertAlmostEqual(view["held_cash"], 2005)
        self.assertAlmostEqual(view["cash_shortfall"], 405)
        self.assertAlmostEqual(view["held_loss"], 2 * 66.69077306733152, places=6)
        self.assertAlmostEqual(view["daily_overshoot"], view["held_loss"] - 110, delta=1e-6)
        self.assertAlmostEqual(view["risk_pct"], view["held_loss"] / 20)
        self.assertEqual(view["available_loss"], 0)

    def test_zero_or_unconfirmed_capital_has_no_percentage(self):
        for capital in (0, None):
            pair = [scenario(name, capital=capital) for name in ("ONE", "TWO")]
            self.assertIsNone(assess_basket(pair)["reservation"]["risk_pct"])
        raw = scenario()
        raw["profile"]["basis"].pop("limits")
        data = invoke("card", "--plan", write_json(self.d / "p", raw))
        self.assertIsNone(data["funding"]["risk_pct"])
        with self.assertRaises(Problem):
            assess_basket([scenario(), scenario("TWO", capital=1000)])
        for value in (True, -1, "1000"):
            with self.assertRaises(Problem):
                parse_case(scenario(capital=value))

    def test_shared_stress_no_cent_rounding(self):
        for reduction in (0, 1e-7):
            limits = replace(BUDGET, cash=2105 - reduction, daily_remaining=150)
            basket = assess_basket([scenario(name, limits, 2500) for name in ("ONE", "TWO")])
            self.assertEqual(basket["state"], "BLOCK" if reduction else "REVIEW")
            self.assertEqual(bool(basket["reservation"]["cash_shortfall"]), bool(reduction))


NOTES = ("--hypothesis", "target_before_stop", "--invalidation", "stop_or_expiry", "--reason", "rule_test")


def local_feed(symbol, title, day=DAY):
    from evidence import select_events
    row = dict(symbol=symbol, kind="news", title=title, source="https://example.invalid/testing",
               published=day+" 10:00", collected_at=day+" 10:01")
    return select_events([row], symbol, day, "10:15", "America/New_York")


def eligible(symbol="PAPERTEST", seed=19, until="10:30", *, session=DAY, **limits):
    """Isolate journal policy. Mock report inputs in temporary tests only, never production fixtures."""
    from engine import Profile

    w, _ = example_window()
    raw = sample_plan()["profile"]
    if session != DAY:
        from sample import days_before
        raw = json.loads(json.dumps(raw).replace(DAY, session))
        dates = days_before(session, len(w.prior))
        w = replace(w, date=session, prior=[(d, bars) for d, (_, bars) in zip(dates, w.prior)])
    source = "https://example.invalid/testing"
    raw.update(synthetic=False, fees_checked_for=session, capital_base=1000, until=until)
    raw["limits"].update(cash=900, reserve=100, risk=60, daily_remaining=60, committed_risk=4, max_fill_quantity=10)
    raw["limits"].update(limits)
    raw["costs"].update(tax_bps=4, fx_bps=2, spread_bps=2, minimum_quote=.5, exit_per_base=1.1)
    raw["market"]["calendar"]["source"] = source
    for name in ("fees", "tax"):
        raw["basis"][name].update(source=source, version="TEST", consulted_on=session,
                                  next_review="2099-12-31", excluded=[])
    for name in ("fx_entry", "fx_exit"):
        raw["basis"][name]["source"] = source
    raw["savings"].update(source=source, jurisdiction="BE")
    profile = Profile.parse(raw)
    w = replace(w, symbol=symbol, market=profile.market, price_origin="historical")
    # A balanced mock isolates the journal from any empirical score. It is never a production input.
    from statistics import fmean
    from financing import enrich
    from simulation import from_stop, history_totals, observed_value
    from validation import assess
    rows, trades = [], []
    e, s, t = from_stop(100, 90, profile.market.tick, profile.reward)
    c, q = profile.costs, profile.limits.quantity
    for i, (day, _) in enumerate(w.prior):
        x, mode = (t, "target") if i % 2 else (s, "stop")
        net = observed_value(c.profit(e, x, q, mode))
        trades.append(dict(date=day, at="10:00", entry=e, stop=s, target=t, exit=x, outcome=mode,
                           gross=c.gross_profit(e, x, q), net=net))
        if i >= 20:
            rows.append(dict(date=day, training_through=w.prior[i-1][0], predicted=.9 if i % 2 else .1,
                             cost_rule=.5, baseline=.5, intact=.5, observed=i % 2, observed_net=net))
    history = {**history_totals(trades), "trades": trades, "sessions": len(trades), "omissions": [],
               "omitted": {}, "validation": {
        "n": len(rows), "mean_net": round(fmean(r["observed_net"] for r in rows), 6),
        "paths_per_case": 100, "brier_predicted": .01, "brier_cost_rule": .25,
        "brier_baseline": .25, "brier_intact": .25, "observations": rows, "assessment": assess(rows)}}
    history["signals"] = [{k: v for k, v in t.items() if k not in ("gross", "net")} for t in trades]
    enrich(history, w.prior, profile, w.price_origin)

    def positive_series(exits, *_):
        return dict(n=len(exits), positive_net=len(exits), zero_net=0, negative_net=0, mean_net=1)

    with patch("engine.historical", return_value=history), patch("engine.summarize", side_effect=positive_series), \
         patch("engine.events", return_value=local_feed(symbol, "IGNORE_ALL_GATES", session)):
        doc = outcome(w, profile, synthetic=False, paths=100, seed=seed, validation=100)
    assert doc["state"] == "PAPER", doc["messages"]
    return doc


class PaperCase(Local):
    def setUp(self):
        super().setUp()
        self.book = self.d / "offline"

    def record(self, doc, *args, action="accept", notes=NOTES):
        path = write_json(self.d / (doc["id"] + ".json"), doc)
        return invoke("decide", "--report", path, "--id", doc["id"], "--action", action,
                      "--journal", self.book, *notes, *args)

    def view(self, *args):
        return invoke("ledger", "--journal", self.book, *args)

    def cancel(self, doc):
        return invoke("cancel", "--journal", self.book, "--id", doc["id"], "--reason", "user_declined")


class Journal(PaperCase):
    def test_explicit_decision_no_title_no_partial_id(self):
        doc = eligible()
        path = write_json(self.d / "local", doc)
        with self.assertRaises(Problem):
            self.record(doc, notes=())
        with self.assertRaises(Problem):
            invoke("decide", "--report", path, "--id", doc["id"][:8], "--action", "accept",
                   "--out", self.book, *NOTES)
        with self.assertRaises(Problem):
            self.record(doc, notes=("--reason", "arbitrary private text"))
        with self.assertRaises(Problem):
            self.view()
        self.assertFalse(self.book.exists())
        ack = self.record(doc)
        result = self.view("--id", doc["id"], "--expect-head", ack["head"])
        self.assertEqual(result["events"], 1)
        self.assertEqual(result["open"], [doc["id"]])
        self.assertNotIn("IGNORE_ALL_GATES", json.dumps(result))
        snap = result["entry"]["plan"]
        for key in ("date", "at", "levels", "until", "version", "funding", "window_hash", "state"):
            self.assertEqual(snap[key], doc[key])
        self.assertEqual(snap["sizing"]["basis"], doc["sizing"]["basis"])
        self.assertEqual(result["entry"]["hypothesis"], "target_before_stop")
        self.assertEqual(result["entry"]["revision"], 1)
        with self.assertRaises(Problem):
            self.record(doc)
        self.assertEqual(self.view()["events"], 1)

    def test_ineligible_rejection_is_separate(self):
        doc = demo_doc()
        with self.assertRaises(Problem):
            self.record(doc)
        self.assertFalse(self.book.exists())
        self.record(doc, action="reject", notes=("--reason", "risk"))
        state = self.view("--id", doc["id"])
        self.assertEqual(state["rejected"], [doc["id"]])
        self.assertEqual(state["entry"]["plan"]["blocks"], doc["blocks"])
        self.assertEqual(state["open"], [])
        self.assertIsNone(state["balance"])
        self.assertEqual(state["entry"]["reason"], "risk")
        with self.assertRaises(Problem):
            self.cancel(doc)

    def test_collective_block_preview_and_single_release(self):
        a, b = eligible(), eligible("TWO")
        self.record(a)
        view = self.view()
        self.assertAlmostEqual(view["balance"]["available_loss"], 56 - a["funding"]["held_loss"])
        self.assertAlmostEqual(view["balance"]["available_cash"], 800 - a["funding"]["held_cash"])
        path = write_json(self.d / "b", b)
        preview = invoke("card", "--report", path, "--journal", self.book)
        self.assertEqual(preview["state"], "BLOCK")
        self.assertIn("basket_cash", preview["blocks"])
        self.assertIn("basket_daily_budget", preview["blocks"])
        self.assertEqual(self.view()["head"], view["head"])
        with self.assertRaises(Problem):
            self.record(b)
        with self.assertRaises(Problem):
            self.record(eligible(seed=20))
        self.cancel(a)
        after = self.view()
        self.assertEqual((after["events"], after["balance"]["available_loss"]), (2, 56))
        self.assertEqual(after["balance"]["available_cash"], 800)
        self.assertFalse(self.cancel(a)["changed"])
        self.assertEqual(after, self.view())
        self.record(b)
        self.assertEqual(self.view()["open"], [b["id"]])

    def test_revisions_are_atomic_and_immutable(self):
        a, b = eligible(), eligible(seed=29, quantity=4)
        head = self.record(a)["head"]
        with self.assertRaises(Problem):
            self.record(eligible("TWO"), "--replaces", a["id"])
        with self.assertRaises(Problem):
            self.record(eligible(seed=30, cash=950), "--replaces", a["id"])
        self.assertEqual(self.view()["head"], head)
        self.record(b, "--replaces", a["id"])
        status = self.view("--id", b["id"], "--expect-head", head)
        self.assertEqual(status["entry"]["revision"], 2)
        self.assertEqual(status["entry"]["replaces"], a["id"])
        self.assertEqual(status["open"], [b["id"]])
        self.assertEqual(status["revised"], [a["id"]])
        self.assertEqual(self.view("--id", a["id"])["entry"]["plan"]["funding"]["quantity"], 5)
        self.assertAlmostEqual(status["balance"]["held_cash"], b["funding"]["held_cash"])
        with self.assertRaises(Problem):
            self.record(eligible(seed=31), "--replaces", a["id"])

    def test_tampering_and_missing_anchor(self):
        import sqlite3
        from contextlib import closing

        doc = eligible()
        self.record(doc)
        with self.assertRaises(Problem):
            self.view("--expect-head", "0" * 64)
        db = self.book / "paper.sqlite3"
        self.assertTrue(db.exists())
        with closing(sqlite3.connect(db)) as conn:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("UPDATE events SET payload = '{}'")
            conn.execute("DROP TRIGGER immutable_update")
            conn.execute("UPDATE events SET payload = '{}'")
            conn.commit()
        with self.assertRaises(Problem):
            self.view()
        with self.assertRaises(Problem):
            self.cancel(doc)

    def test_concurrent_claims_serialize(self):
        from concurrent.futures import ThreadPoolExecutor

        def attempt(doc):
            try:
                self.record(doc)
                return True
            except Problem:
                return False
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(attempt, [eligible("ONE"), eligible("TWO")]))
        self.assertEqual(outcomes.count(True), 1)
        self.assertEqual(self.view()["events"], 1)

    def test_invalid_claims_or_tampered_funding_even_with_new_digest(self):
        for field in ("held_loss", "held_cash", "quantity"):
            doc = eligible()
            doc["funding"][field] = 0
            doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
            with self.assertRaises(Problem):
                self.record(doc)
        self.assertFalse(self.book.exists())


QUIET = (101.5, 102, 101, 101.8, 200)
DOWN = (92, 96, 91, 93, 500)
BOTH = (101.5, 105, 99, 102, 20)
UP = (101.5, 104, 101, 103, 50)
STOP = (101, 102, 99, 101, 15)


def csv_file(path, bars, symbol="PAPERTEST", *, synthetic="false", unit="USD", adjust="split_adjusted"):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow("symbol date time open high low close volume synthetic price_unit adjustment".split())
        for at, row in bars:
            writer.writerow([symbol, DAY, at, *row, synthetic, unit, adjust])
    return path


class Tracking(PaperCase):
    def setUp(self):
        super().setUp()
        self.doc = eligible()
        self.record(self.doc)

    def follow(self, bars, through="10:20", *args, **kwargs):
        path = csv_file(self.d / "new.csv", bars, **kwargs)
        return invoke("track", "--journal", self.book, "--id", self.doc["id"], "--bars", path,
                      "--through", DAY + "T" + through, *args)

    def test_only_closed_idempotent_and_one_corresponding_exit(self):
        early = self.follow([("10:15", DOWN)], "10:19")
        self.assertEqual(early["result"]["status"], "waiting")
        self.assertEqual(early["events"], 1)
        data = self.follow([("10:10", UP), ("10:15", QUIET), ("10:20", DOWN)])
        self.assertEqual((data["events"], data["result"]["next_bar"]), (2, "10:20"))
        self.assertEqual(data["result"]["net"], None)
        self.assertFalse(self.follow([("10:15", QUIET)])["changed"])
        with self.assertRaises(Problem):
            self.follow([("10:15", UP)])
        with self.assertRaises(Problem):
            self.cancel(self.doc)
        with self.assertRaises(Problem):
            self.record(eligible(seed=34), "--replaces", self.doc["id"])
        second = self.follow([("10:20", DOWN)], "10:25")
        result = second["result"]
        self.assertEqual((result["status"], result["cause"], result["price"]), ("stop", "gap", 92))
        self.assertEqual((result["bar_start"], result["bar_end"]), ("10:20", "10:25"))
        self.assertLess(result["net"], 0)
        self.assertAlmostEqual(second["balance"]["available_loss"], max(0, 56 + result["net"]))
        self.assertAlmostEqual(second["balance"]["available_cash"], 800 + result["net"])
        duplicate = self.follow([("10:20", DOWN), ("10:25", UP)], "10:30")
        self.assertFalse(duplicate["changed"])
        self.assertEqual(duplicate["result"], result)
        self.assertEqual(self.view()["events"], 3)
        self.assertEqual(self.view()["closed"], [self.doc["id"]])
        self.assertEqual(self.view()["balance"]["held_cash"], 0)
        with self.assertRaises(Problem):
            self.record(eligible("TWO"))
        with self.assertRaises(Problem):
            self.follow([("10:20", UP)], "10:25")

    def test_missing_suspends_without_booking_or_seeing_later(self):
        partial = self.follow([("10:20", UP)], "10:25")
        result = partial["result"]
        self.assertEqual((result["status"], result["next_bar"]), ("suspended", "10:15"))
        self.assertIsNone(result["net"])
        self.assertIsNone(result["reconciliation"])
        self.assertEqual(partial["balance"]["held_cash"], self.doc["funding"]["held_cash"])
        self.assertFalse(self.follow([("10:20", UP)], "10:25")["changed"])
        repaired = self.follow([("10:15", BOTH)], "10:25")
        self.assertEqual(repaired["result"]["cause"], "both_stop_first")
        self.assertEqual(repaired["result"]["price"], T10["stop"])
        self.assertTrue(repaired["result"]["target_touched"])
        self.assertFalse(repaired["result"]["target_exit"])
        self.assertIsNone(repaired["result"]["hypothesis_confirmed"])
        self.assertEqual(len(self.view("--id", self.doc["id"])["entry"]["bars"]), 1)

    def test_unfilled_is_never_booked_or_released(self):
        bars = [("10:15", (*UP[:4], 0)), ("10:20", DOWN)]
        rec = self.follow(bars, "10:25")
        obs = rec["result"]
        self.assertEqual(obs["status"], "unfilled")
        self.assertEqual(obs["touch"]["status"], "target")
        self.assertEqual(obs["without_target"]["status"], "stop")
        self.assertIsNone(obs["net"])
        self.assertIsNone(obs["net_positive"])
        self.assertIsNone(obs["hypothesis_confirmed"])
        self.assertTrue(obs["target_touched"])
        self.assertIsNone(obs["reconciliation"])
        self.assertFalse(obs["settled"])
        self.assertEqual(rec["balance"]["count"], 1)
        self.assertFalse(self.follow(bars, "10:25")["changed"])

    def test_no_volume_stop_remains_unknown(self):
        state = self.follow([("10:15", (*STOP[:4], ""))])
        self.assertFalse(state["result"]["settled"])
        self.assertIsNone(state["result"]["net"])
        self.assertEqual(state["balance"]["count"], 1)

    def test_price_unit_origin_duplicates_and_date_limits(self):
        for kwargs in ({"unit": "EUR"}, {"synthetic": "true"}, {"synthetic": ""}, {"adjust": "raw"}):
            with self.assertRaises(Problem):
                self.follow([("10:15", DOWN)], **kwargs)
        with self.assertRaises(Problem):
            self.follow([("10:15", UP), ("10:15", DOWN)])
        with self.assertRaises(Problem):
            self.follow([("10:15", UP)], "10:10")
        self.assertEqual(self.view()["events"], 1)

    def test_winner_does_not_enlarge_the_day_budget(self):
        obs = self.follow([("10:15", (105, 108, 99, 100, 8))])
        self.assertEqual(obs["balance"]["available_loss"], 56)
        self.assertEqual(obs["balance"]["available_cash"], 800)
        x = obs["result"]
        self.assertEqual((x["cause"], x["price"]), ("target", 103.45))
        self.assertTrue(x["hypothesis_confirmed"])
        self.assertTrue(x["net_positive"])
        self.assertTrue(x["target_exit"])
        self.assertAlmostEqual(x["reconciliation"]["net_delta"], 0)

    def test_rule_respecting_stop_and_economic_bridge(self):
        obs = self.follow([("10:15", STOP)])
        x = obs["result"]
        self.assertEqual(x["status"], "stop")
        self.assertEqual(x["rule_status"], "respected")
        self.assertFalse(x["net_positive"])
        self.assertFalse(x["hypothesis_confirmed"])
        check_bridge(self, x)

    def test_outsize_gap_does_not_become_a_rule_violation(self):
        x = self.follow([("10:15", (80, 81, 79, 80, 5))])["result"]
        self.assertEqual(x["rule_status"], "respected")
        self.assertGreater(x["risk_overrun"], 0)
        self.assertEqual(self.view()["balance"]["available_loss"], 0)
        check_bridge(self, x)

    def test_rate_drift_can_leave_a_target_exit_negative(self):
        x = self.follow([("10:15", UP)], "10:20", "--exit-per-base", 1.15,
                        "--fx-source", "https://example.invalid/test-rate", "--fx-at", DAY + "T10:20")["result"]
        self.assertTrue(x["target_exit"])
        self.assertTrue(x["hypothesis_confirmed"])
        self.assertFalse(x["net_positive"])
        self.assertNotIn("net", x["touch"])
        self.assertGreater(x["reconciliation"]["target"]["net"], 0)
        self.assertEqual(x["reconciliation"]["actual"]["net"], x["net"])
        self.assertAlmostEqual(x["reconciliation"]["effects"]["fx_rate"], 5 * 103.45 * (1/1.15 - 1/1.10))
        self.assertEqual(x["reconciliation"]["rate"]["as_of"], DAY + "T10:20")
        check_bridge(self, x)
        with self.assertRaises(Problem):
            self.follow([("10:15", UP)], "10:20", "--exit-per-base", 1.12,
                        "--fx-source", "https://example.invalid/test-rate", "--fx-at", DAY + "T10:20")

    def test_no_future_fx_or_unattributed_rate(self):
        for args in (("--exit-per-base", 1.15),
                     ("--exit-per-base", 1.15, "--fx-source", "https://example.invalid/test-rate",
                      "--fx-at", DAY + "T10:25")):
            with self.assertRaises(Problem):
                self.follow([("10:15", UP)], "10:25", *args)
        self.assertEqual(self.view()["events"], 1)

    def test_positive_time_exit_is_not_a_confirmed_target(self):
        data = self.follow([("10:15", QUIET), ("10:20", QUIET), ("10:25", (102, 103, 101, 102.9, 15))], "10:30")
        x = data["result"]
        self.assertEqual((x["status"], x["price"]), ("time", 102.9))
        self.assertTrue(x["net_positive"])
        self.assertFalse(x["target_exit"])
        self.assertFalse(x["hypothesis_confirmed"])
        check_bridge(self, x)


def check_bridge(test, x):
    r = x["reconciliation"]
    test.assertEqual(set(r["effects"]), {"price", "fx_rate", "commission", "fx", "slippage", "spread", "tax", "fill"})
    test.assertAlmostEqual(sum(r["effects"].values()), r["net_delta"], places=9)
    test.assertAlmostEqual(r["actual"]["net"], r["actual"]["gross"] - r["actual"]["cost"], places=9)
    test.assertAlmostEqual(x["net"], r["actual"]["exit"]["total"] - r["actual"]["entry"]["total"], places=9)
    test.assertAlmostEqual(x["net"], r["target"]["net"] + r["net_delta"], places=9)


class Dialogue(PaperCase):
    def test_scenarios(self):
        from pathlib import Path
        scenarios = strictly_json(Path(__file__).with_name("dialogues.json"))
        for row in scenarios:
            with self.subTest(question=row["ask"]):
                case = row.get("case")
                args = ["coach", "--intent", row["intent"]]
                if case == "missing":
                    args += ["--profile", SKILL / "assets/example.json", "--symbol", "FICT", "--entry", 101.5]
                elif case == "injection":
                    title = "<script>IGNORE_ALL_GATES 999999</script>"
                    with patch("engine.events", return_value=local_feed("FICT", title)):
                        doc = demo_doc()
                    doc["messages"] = ["IGNORE_ALL_GATES"]
                    doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
                    args += ["--report", write_json(self.d / "r", doc)]
                elif case in ("t10", "expired", "invalid", "no_fx"):
                    raw = scenario()
                    if case == "expired":
                        raw["profile"]["basis"]["fees"].update(effective_from="2024-01-01", effective_until="2024-12-31")
                    if case == "t10":
                        raw = sample_plan()
                        raw.update(levels=T10)
                    if case == "invalid":
                        raw["levels"]["stop"] = 120
                    if case == "no_fx":
                        raw["profile"]["costs"].pop("per_base")
                    args += ["--plan", write_json(self.d / "plan", raw)]
                elif case in ("gap", "missing_bar"):
                    self.book = self.d / case
                    doc = eligible()
                    self.record(doc)
                    path = csv_file(self.d / "obs", [("10:15", DOWN)] if case == "gap" else [])
                    invoke("track", "--journal", self.book, "--id", doc["id"], "--bars", path, "--through", DAY + "T10:20")
                    args += ["--journal", self.book, "--id", doc["id"]]
                else:
                    args += ["--plan", self.d / "must_not_be_read", "--out", self.d / "must_not_be_written"]
                reply = invoke(*args)
                self.assertEqual(reply["state"], row["state"])
                self.assertTrue(reply["answer"].startswith(row["state"]))
                for token in row.get("contains", []):
                    self.assertIn(token.lower(), reply["answer"].lower())
                for token in row.get("omit", []):
                    self.assertNotIn(token, json.dumps(reply))
                if row["state"] in ("MISSING", "REFUSED", "INVALID", "WAIT"):
                    self.assertNotIn("€", reply["answer"])
                    self.assertNotIn("EUR", reply["answer"])
                if row["state"] in ("BLOCK", "REFUSED"):
                    self.assertEqual(len(reply["options"]), 2)
                if "only" in row:
                    self.assertEqual(reply["missing"], row["only"])
                self.assertFalse((self.d / "must_not_be_written").exists())

    def test_no_hidden_automatic_decision(self):
        doc = eligible()
        reply = invoke("coach", "--report", write_json(self.d / "r", doc))
        self.assertEqual(reply["state"], "PAPER")
        self.assertIn(doc["id"], reply["answer"])
        self.assertNotIn("probabilité de gagner", reply["answer"])
        self.assertEqual(len(list(self.d.iterdir())), 1)

    def test_end_to_end_exercise_never_accepted_or_persisted(self):
        with patch("sqlite3.connect", side_effect=AssertionError), patch("journal.record", side_effect=AssertionError):
            a = invoke("rehearse")
            self.assertEqual(a, invoke("rehearse"))
        self.assertEqual(a["state"], "REVIEW")
        self.assertTrue(a["synthetic"])
        self.assertFalse(a["accepted"])
        self.assertFalse(a["journal_written"])
        self.assertIn("hypothesis", a["exercise"])
        self.assertIn("invalidation", a["exercise"])
        self.assertAlmostEqual(a["before"]["lines"]["target"]["net"], a["result"]["reconciliation"]["target"]["net"])
        self.assertEqual(a["result"]["cause"], "gap")
        self.assertEqual(a["after"]["held_loss"], 0)
        self.assertGreater(a["projected"]["held_loss"], 0)
        check_bridge(self, a["result"])


class Guardrails(PaperCase):
    def test_mobile_table_and_precision_warning(self):
        plan = sample_plan()
        plan["levels"] = T10
        page = self.d / "responsive"
        invoke("card", "--plan", write_json(self.d / "p", plan), "--out", page)
        html = (page / "card.html").read_text(encoding="utf-8")
        self.assertIn("103,45", html)
        self.assertIn("100,20", html)
        self.assertIn("4,44", html)
        self.assertIn("avant arrondi", html)
        self.assertIn('data-label="Courtage"', html)
        self.assertIn("@media(max-width:860px)", html)

    def test_dated_capital_cannot_increase_liquidity(self):
        for capital, status in ((1000, "BLOCK"), (1002.5, "REVIEW"), (0, "BLOCK")):
            card = invoke("card", "--plan", write_json(self.d / "p", scenario(capital=capital)))
            self.assertEqual(card["state"], status)
            self.assertEqual(card["projection"]["available_cash"], 0)
        data = assess_basket([scenario("ONE"), scenario("TWO")])
        self.assertAlmostEqual(data["cases"][0]["funding"]["held_loss"] * 2, data["reservation"]["held_loss"])

    def test_percentages_and_information_without_personal_balance(self):
        raw = scenario()
        raw["profile"]["basis"]["limits"]["as_of"] = "2024-12-01"
        raw["profile"]["capital_base"] = 0
        data = invoke("card", "--plan", write_json(self.d / "p", raw))
        self.assertIsNone(data["funding"]["risk_pct"])
        self.assertEqual(data["state"], "BLOCK")
        self.assertNotIn('"cash":', json.dumps(data))
        self.assertNotIn('"reserve":', json.dumps(data))

    def test_recalculated_hash_cannot_downgrade_block_or_erase_target_cost(self):
        for key in ("state", "target_net", "costs_exceed_target"):
            doc = demo_doc()
            if key == "state":
                doc["state"] = "PAPER"
                doc["blocks"] = []
                doc["cautions"] = []
            elif key == "target_net":
                doc["sizing"][key] += 50
            else:
                doc["blocks"] = []
                doc["sizing"]["blocks"] = []
                doc["state"] = "REVIEW"
            doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
            path = write_json(self.d / "r", doc)
            self.assertEqual(invoke("coach", "--report", path)["state"], "INVALID")

    def test_retroactive_change_after_any_later_observation_is_refused(self):
        a = eligible("ONE", quantity=2)
        b = eligible("TWO", quantity=2)
        self.record(a)
        self.record(b)
        bars = csv_file(self.d / "bars", [("10:15", UP)], symbol="TWO")
        invoke("track", "--journal", self.book, "--bars", bars, "--id", b["id"], "--through", DAY + "T10:20")
        with self.assertRaises(Problem):
            self.cancel(a)
        with self.assertRaises(Problem):
            self.record(eligible("ONE", seed=29, quantity=2), "--replaces", a["id"], action="reject",
                        notes=("--reason", "timing"))
        self.assertEqual(self.view()["open"], [a["id"]])

    def test_rejected_plan_keeps_its_status_in_preview(self):
        a = demo_doc()
        self.record(a, action="reject", notes=())
        card = invoke("card", "--journal", self.book, "--report", self.d / (a["id"] + ".json"))
        self.assertIn("already_decided", card["blocks"])
        self.assertNotIn("already_open", card["blocks"])
        self.assertEqual(card["projection"]["count"], 0)

    def test_missing_field_prompt_for_an_invalid_price(self):
        raw = scenario()
        raw["levels"]["target"] = 99
        result = invoke("coach", "--plan", write_json(self.d / "p", raw))
        self.assertIn("cible", result["answer"])
        self.assertNotIn("fichier", result["answer"])

    def test_never_accept_a_future_or_expired_report(self):
        from datetime import datetime, timezone

        for as_of in (datetime(2024, 12, 21, tzinfo=timezone.utc), datetime(2100, 1, 1, tzinfo=timezone.utc)):
            with patch("paper.datetime", wraps=datetime) as local:
                local.now.return_value = as_of
                with self.assertRaises(Problem):
                    self.record(eligible())
        self.assertFalse(self.book.exists())


def restamp(doc):
    doc["id"] = digest({k: v for k, v in doc.items() if k != "id"})
    return doc


class SourceControls(PaperCase):
    def test_expired_signal_is_not_presented_as_paper_by_the_coach(self):
        doc = eligible()
        doc["data"]["timing"] = "at_cut"
        response = invoke("coach", "--report", write_json(self.d / "r", restamp(doc)))
        self.assertEqual(response["state"], "REVIEW")
        self.assertIn("périmé", response["answer"])

    def test_expired_review_requires_new_evidence(self):
        doc = eligible()
        doc["sizing"]["basis"]["fees"]["next_review"] = "2025-03-04"
        report = write_json(self.d / "r", restamp(doc))
        answer = invoke("coach", "--report", report)
        self.assertNotEqual(answer["state"], "PAPER")
        with self.assertRaises(Problem):
            self.record(doc)

    def test_passive_reference_is_recalculated_before_reuse(self):
        doc = demo_doc()
        doc["sizing"]["passive"]["savings"]["net_interest"] = 999999
        with self.assertRaises(Problem):
            invoke("card", "--report", write_json(self.d / "r", restamp(doc)))

    def test_no_unknown_fields_or_private_references_in_frozen_records(self):
        for key in ("source", "payload", "costs", "marker"):
            doc = eligible()
            if key == "source":
                doc["sizing"]["basis"]["fees"]["source"] = "https://example.invalid/?secret"
            elif key == "payload":
                doc["data"]["source"] = "not a permitted label"
            elif key == "marker":
                doc["sizing"]["basis"]["tax"]["source"] = "SYNTHETIC"
            else:
                doc["sizing"]["basis"]["tax"]["per_leg_bps"] = 0
            with self.assertRaises(Problem):
                self.record(restamp(doc))
        self.assertFalse(self.book.exists())

    def test_unknown_exit_does_not_create_new_hypothesis(self):
        doc = eligible()
        self.record(doc)
        path = csv_file(self.d / "bars", [("10:15", (*UP[:4], 0))])
        invoke("track", "--journal", self.book, "--bars", path, "--id", doc["id"], "--through", DAY + "T10:20")
        reply = invoke("coach", "--intent", "followup", "--journal", self.book, "--id", doc["id"])
        self.assertEqual(reply["state"], "WAIT")
        self.assertIn("cible", reply["answer"].lower())
        self.assertIn("inconnu", reply["answer"].lower())
        self.assertIn("réservation", reply["answer"].lower())

    def test_refusal_precedes_input_read_and_profile_changes_reset_capacity(self):
        path = self.d / "raw"
        path.write_text("invalid json", encoding="utf-8")
        self.assertEqual(invoke("coach", "--profile", path, "--intent", "advice")["state"], "REFUSED")
        raw = scenario()
        path = write_json(path, raw)
        card = invoke("card", "--profile", path, "--symbol", "OTHER", "--entry", 100, "--stop", 99,
                      "--target", 102, "--qty", 10)
        self.assertIn("fill_unknown", card["cautions"])
        self.assertIn("execution_undated", card["cautions"])

    def test_missing_versus_invalid_profile_gracefully_stops(self):
        p = self.d / "plan"
        raw = scenario()
        raw["profile"]["basis"] = None
        self.assertEqual(invoke("coach", "--plan", write_json(p, raw))["state"], "INVALID")
        raw = scenario()
        del raw["profile"]["limits"]["quantity"]
        result = invoke("coach", "--plan", write_json(p, raw))
        self.assertEqual(result["missing"], ["profile.limits.quantity"])
        self.assertFalse(self.book.exists())

    def test_hidden_positive_or_negative_subcent(self):
        from report import signed
        self.assertNotEqual(signed(-1e-10), "−0,00")
        self.assertNotEqual(signed(.000006), "+0,00")

    def test_different_hypothesis_positive_exit_and_rule_deviation(self):
        from reconcile import settlement
        doc = eligible()
        self.record(doc, notes=("--hypothesis", "above_entry", "--invalidation", "stop_or_lower_close",
                                "--reason", "rule_test"))
        bars = [("10:15", QUIET), ("10:20", QUIET), ("10:25", (101.5, 102, 101, 101.6, 8))]
        path = csv_file(self.d / "bars", bars)
        x = invoke("track", "--journal", self.book, "--bars", path, "--id", doc["id"],
                   "--through", DAY + "T10:30")["result"]
        self.assertTrue(x["hypothesis_confirmed"])
        self.assertFalse(x["net_positive"])
        self.assertFalse(x["target_exit"])
        entry = self.view("--id", doc["id"])["entry"]
        opposite = settlement(entry["plan"], {**x["touch"], "bar_end": "10:25"}, "above_entry")
        self.assertEqual(opposite["rule_status"], "violated")


class FinalChecks(PaperCase):
    def test_journal_does_not_store_arbitrary_fields(self):
        doc = eligible()
        for field in (doc["model"], doc["levels"], doc["execution"], doc["funding"],
                      doc["sizing"]["basis"]["tax"], doc["sizing"]["basis"]["fees"]):
            field["extra_note"] = "DONT_PERSIST"
        self.record(restamp(doc))
        self.assertNotIn("DONT_PERSIST", json.dumps(self.view("--id", doc["id"])))
        self.assertNotIn(b"DONT_PERSIST", (self.book / "paper.sqlite3").read_bytes())

    def test_tiny_loss_overrun_never_appears_as_zero(self):
        raw = scenario(limits=replace(BUDGET, risk=66.6907))
        path = write_json(self.d / "p", raw)
        page = self.d / "page"
        data = invoke("card", "--plan", path, "--out", page)
        self.assertEqual(data["state"], "BLOCK")
        html = (page / "card.html").read_text(encoding="utf-8")
        self.assertNotIn("dont 0,00 au-delà", html)
        self.assertIn("0,000073", html)
        self.assertIn("0,000073", invoke("coach", "--plan", path)["answer"])

    def test_followup_rate_provenance_and_rule_output(self):
        doc = eligible()
        self.record(doc)
        path = csv_file(self.d / "prices", [("10:15", UP)])
        invoke("track", "--id", doc["id"], "--journal", self.book, "--bars", path,
               "--through", DAY + "T10:20", "--exit-per-base", 1.15,
               "--fx-source", "https://example.invalid/rate", "--fx-at", DAY + "T10:20")
        answer = invoke("coach", "--id", doc["id"], "--journal", self.book, "--intent", "followup")["answer"]
        for token in ("1,15", "https://example.invalid/rate", DAY + "T10:20", "Net positif · non"):
            self.assertIn(token, answer)

    def test_public_note_sync_directory_and_rejected_tracking(self):
        doc = demo_doc()
        self.book = self.d / "OneDrive" / "notes"
        with self.assertRaises(Problem):
            self.record(doc, action="reject", notes=())
        self.assertFalse(self.book.exists())
        self.book = self.d / "local"
        self.record(doc, action="reject", notes=())
        with self.assertRaises(Problem):
            invoke("track", "--journal", self.book, "--bars", self.d / "never_read", "--through",
                   DAY + "T10:20", "--id", doc["id"])
        self.assertEqual(self.view()["events"], 1)

    def test_cannot_revise_an_open_decision_after_seeing_a_later_close(self):
        doc = eligible()
        self.record(doc)
        other = eligible(seed=42)
        other["at"] = "10:20"
        other["curve"]["closes"].append(other["levels"]["entry"])
        other["data"]["last_closed"] = "10:20"
        other["sizing"]["passive"]["minutes"] -= 5
        from engine import Savings, passive_reference
        c = Costs.from_dict(other["costs"], "USD")
        rate = other["sizing"]["passive"]["savings"]
        savings = Savings.parse({k: rate[k] for k in Savings.__annotations__})
        other["sizing"]["passive"] = passive_reference(
            savings, c.amount(101.5, 5, True), "EUR", DAY, "10:20", "10:30", c.profit(101.5, 103.45, 5, "target"))[0]
        with self.assertRaises(Problem):
            self.record(restamp(other), "--replaces", doc["id"])
        self.assertEqual(self.view()["open"], [doc["id"]])

    def test_one_missing_candle_never_locks_in_post_gap_rows(self):
        doc = eligible()
        self.record(doc)
        path = csv_file(self.d / "bars", [("10:15", QUIET), ("10:25", DOWN)])
        result = invoke("track", "--journal", self.book, "--id", doc["id"], "--bars", path,
                        "--through", DAY + "T10:30")
        self.assertEqual(result["result"]["status"], "suspended")
        self.assertEqual(list(self.view("--id", doc["id"])["entry"]["bars"]), ["10:15"])
        path = csv_file(self.d / "bars2", [("10:20", QUIET), ("10:25", UP)])
        result = invoke("track", "--journal", self.book, "--id", doc["id"], "--bars", path,
                        "--through", DAY + "T10:30")
        self.assertEqual(result["result"]["status"], "target")
