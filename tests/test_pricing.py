from base import Local, SKILL

import contextlib
import io
import json
from dataclasses import asdict, replace
from decimal import Decimal

from common import Problem, strictly_json
from economics import Costs
from engine import parse_case
from pricing import apply_equity, catalogue, comparison, search, spot
from run import main


def local(q="USD"):
    return Costs(q, q, 1, 0, 0, 0, 0, 0, 0)


class Presets(Local):
    def setUp(self):
        super().setUp()
        self.plan = strictly_json(SKILL / "assets/price-check.json")
        self.base = parse_case(self.plan)[0].costs

    def test_book_invariants(self):
        book = catalogue()
        all_rows = book["equity"] + book["spot"]
        self.assertSetEqual(set(book["sources"]), {r["source"] for r in all_rows})
        self.assertEqual(len(all_rows), len(set(r["id"] for r in all_rows)))
        self.assertGreaterEqual(len(book["equity"]), 200)
        for ref in book["sources"].values():
            self.assertTrue(ref["url"].startswith("https://"))
            self.assertTrue(ref["scope"] and ref["note"])
        self.assertEqual(0, search("equity", "absent123")["count"])
        self.assertEqual(len(all_rows), search("all")["count"])
        self.assertEqual(3, search("equity", "saxo-be-nasdaq", "USD")["count"])

    def test_every_equity_profile_has_a_break_even(self):
        for r in catalogue()["equity"]:
            with self.subTest(id=r["id"]):
                c = apply_equity(local(r["quote"]), r["id"])
                self.assertEqual(c, Costs.from_dict(asdict(c), c.quote))
                for n in (1, 5, 20, 50):
                    for mode in ("target", "stop"):
                        p = c.break_even(55, n, 0.01, mode == "target")
                        self.assertGreaterEqual(c.profit(55, p, n, mode), -1e-8)
                        self.assertLess(c.profit(55, p - 0.01, n, mode), -1e-8)

    def test_break_even_under_different_exit_rates_and_spread(self):
        for row in catalogue()["equity"]:
            quote = row["quote"]
            base = "USD" if quote == "EUR" else "EUR"
            for ratio in (.99, 1, 1.01):
                source = Costs(base, quote, 1.1, 0, 0, 35, 1600, 25, 3,
                               exit_per_base=ratio * 1.1, spread_bps=14)
                costs = apply_equity(source, row["id"], 25)
                for qty in (1, 5, 20, 50):
                    for mode in ("target", "stop"):
                        with self.subTest(id=row["id"], ratio=ratio, qty=qty, mode=mode):
                            x = costs.break_even(55, qty, .01, mode == "target")
                            self.assertGreaterEqual(costs.profit(55, x, qty, mode), -1e-8)
                            self.assertLess(costs.profit(55, x - .01, qty, mode), -1e-8)

    def test_legacy_plan_and_bronze_same_economics(self):
        c = apply_equity(self.base, "saxo-be-nasdaq-bronze")
        self.assertEqual(self.base, replace(c, tariff="CUSTOM"))
        self.assertEqual(c.components(10, 1, True)["commission"], 1 / 1.1253)
        self.assertAlmostEqual(
            apply_equity(local(), "SAXO-BE-NYSE-SILVER").components(100, 50, True)["commission"], 2.5
        )
        self.assertAlmostEqual(
            apply_equity(local(), "SAXO-BE-NYSE-GOLD").components(100, 50, True)["commission"], 1.5
        )
        self.assertEqual(
            apply_equity(local("JPY"), "SAXO-BE-TYO-BRONZE").components(4000, 1, True)["commission"], 800
        )

    def test_notional_cap_beats_minimum_as_in_ibkr_example(self):
        c = apply_equity(local(), "IBKR-US")
        self.assertAlmostEqual(c.components(0.2, 10, True)["commission"], 0.02)
        self.assertAlmostEqual(c.components(30, 500, True)["commission"], 2.5)
        self.assertEqual(c.components(300, 1, True)["commission"], 1)

    def test_per_share_and_asymmetric_charges(self):
        c = apply_equity(local(), "SAXO-BE-OTC-BRONZE")
        for size, charge in [(1, 1), (100, 1.5), (20000, 25)]:
            self.assertAlmostEqual(c.components(10, size, True)["commission"], charge)
        h = apply_equity(local("HUF"), "IBKR-HU-HUF")
        self.assertAlmostEqual(h.components(10000, 100, True)["commission"], 5500)
        self.assertAlmostEqual(h.components(10000, 100, False)["commission"], 1000)
        u = apply_equity(local("GBP"), "SAXO-BE-LSE-GOLD", buy_levy=50)
        self.assertEqual(u.components(100, 100, True)["tax"], 50)
        self.assertEqual(u.components(100, 100, False)["tax"], 0)

    def test_missing_fx_and_incompatible_currency_fail_closed(self):
        with self.assertRaises(Problem):
            apply_equity(self.base, "IBKR-US")
        with self.assertRaises(Problem):
            apply_equity(self.base, "SAXO-BE-LSE-GOLD")
        with self.assertRaises(Problem):
            apply_equity(self.base, "KRAKEN-1", 0)
        with self.assertRaises(Problem):
            apply_equity(local(), "IBKR-US", 1)
        with self.assertRaises(Problem):
            apply_equity(local("GBX"), "SAXO-BE-LSE-GOLD", 0)
        with self.assertRaises(Problem):
            comparison(self.plan, ["IBKR-US", "ibkr-us"], 0)
        with self.assertRaises(Problem):
            comparison(self.plan, ["IBKR-US", "BOLERO-NASDAQ"], 25, out=self.d / "plan.json")
        self.assertEqual(apply_equity(self.base, "IBKR-US", 0).fx_bps, 0)

    def test_bolero_earliest_price_before_fee_jump(self):
        c = apply_equity(local(), "BOLERO-NASDAQ")
        self.assertEqual(c.break_even(244, 1, 0.01), 249)
        self.assertEqual(c.profit(244, 249, 1, "target"), 0)
        self.assertLess(c.profit(244, 250.01, 1, "target"), 0)
        self.assertEqual(c.break_even(246, 1, 0.01), 253.50)
        self.assertEqual(c.components(250, 1, False)["commission"], 2.5)
        self.assertEqual(c.components(250.01, 1, False)["commission"], 5)
        self.assertRaises(Problem, c.components, 250001, 1, False)
        self.assertRaises(Problem, c.break_even, 249999, 1, 0.01)

    def test_bad_fee_profiles(self):
        for e in [
            dict(maximum_quote=0.05),
            dict(buy_levy_bps=-1),
            dict(sell_bps=False),
            dict(brackets="a"),
            dict(brackets=[[1, 1, 0]]),
            dict(tariff="a/../b"),
            dict(per_share_quote=1e14),
        ]:
            self.assertRaises(Problem, Costs.from_dict, {**asdict(self.base), **e}, "USD")
        for b in [[[1, 0]], [[1, 1, 0], [1, 1, 0]], [[1, 1, 0], [2, 0, 0]]]:
            self.assertRaises(Problem, Costs.from_dict, {**asdict(local()), "brackets": b}, "USD")

    def test_roundtrip_plan(self):
        f = self.d / "quote.json"
        case = comparison(self.plan, ["BOLERO-NASDAQ"], 25, out=f)["cases"][0]
        self.assertEqual(parse_case(strictly_json(f))[0].costs.tariff, "BOLERO-NASDAQ")
        self.assertAlmostEqual(case["break_even_limit"], 378.64)
        self.assertRaises(Problem, comparison, self.plan, ["BOLERO-NASDAQ"], 25, out=f)
        self.assertNotEqual(case["target_net"], case["gross_target"])

    def test_no_silent_overwrite_of_card(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            target = self.d / "report.html"
            target.write_text("first")
            self.assertEqual(main(["demo", "--out", str(self.d)]), 2)
            self.assertEqual(target.read_text(), "first")

    def test_every_spot_fee_conserves_quote_currency(self):
        for r in catalogue()["spot"]:
            with self.subTest(id=r["id"]):
                currency = (r["quotes"] or ["USD"])[0]
                z = spot(
                    r["id"], currency, "0.003", "75000", "76200", ".01", "maker", "taker", extra=".1", slip=3
                )
                total = sum(Decimal(z[x]) for x in ("buy_fee", "sell_fee", "slippage", "other_quote", "net"))
                self.assertEqual(total, Decimal(z["gross"]))
                be = Decimal(z["break_even"])
                for p, works in [(be, True), (be - Decimal(".01"), False)]:
                    a = spot(
                        r["id"],
                        currency,
                        ".003",
                        "75000",
                        str(p),
                        ".01",
                        "maker",
                        "taker",
                        extra=".1",
                        slip=3,
                    )
                    self.assertEqual(Decimal(a["net"]) >= 0, works)

    def test_spot_nontrivial_examples(self):
        a = spot("BITVAVO-A-1", "EUR", 0.001, 80000, 80400, 0.01, "maker")
        self.assertEqual(Decimal(a["net"]), Decimal(".079"))
        self.assertEqual(a["break_even"], "80320.81")
        self.assertEqual(spot("KRAKEN-1", "USD", 1, 100, 104, 0.01)["sell_bps"], "80.000")
        self.assertLess(Decimal(spot("BTCM-BTC-1", "BTC", 1, ".1", ".2", ".0001", "maker")["buy_fee"]), 0)
        a = spot("CUSTOM", "USDT", 1, 100, 101, 0.01, maker=0, taker=10)
        self.assertEqual(Decimal(a["net"]), Decimal(".799"))

    def test_spot_invalid_inputs(self):
        for args in [
            ("BITVAVO-A-1", "USD", 1, 1, 2, 0.1),
            ("KRAKEN-1", "USD", 1, 1.02, 2, 0.1),
            ("CUSTOM", "EUR", 1, 1, 2, 0.1),
            ("IBKR-US", "USD", 1, 1, 2, 0.1),
            ("FINEX-1", "EUR", 0, 1, 1, 0.1),
            ("FINEX-1", "EUR", 1, 1, 1, 0.1, "other"),
        ]:
            self.assertRaises(Problem, spot, *args)
        self.assertRaises(Problem, spot, "FINEX-1", "EUR", 1, 10, 11, 0.01, taker=3)

    def test_all_new_commands_offline(self):
        for cmd in [
            ["fees", "--asset", "spot", "--search", "kraken"],
            ["compare", "--plan", str(SKILL / "assets/price-check.json"), "--tariff", "LIGHTYEAR-US"],
            [
                "spot",
                "--tariff",
                "KRAKEN-1",
                "--quote",
                "USD",
                "--entry",
                "10",
                "--exit",
                "12",
                "--quantity",
                ".03",
                "--tick",
                ".1",
            ],
        ]:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(cmd), 0)
                self.assertTrue(json.loads(out.getvalue()))
