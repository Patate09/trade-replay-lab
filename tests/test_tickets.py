"""Synthetic examples only. Exercise the command boundary and the independent sale assumptions."""
import json
import subprocess
import sys
from unittest.mock import patch

from base import Local, ROOT, SKILL
from paper_tickets import EXERCISES, TERMS, answer, calculate_tickets
from test_brief import request


def row(quantity, price):
    return dict(quantity=quantity, unit_price=price)


class Tickets(Local):
    def test_cost_basis_and_resale_threshold_are_three_different_values(self):
        data = calculate_tickets(EXERCISES["average"])
        self.assertEqual((data["weighted_entry"], data["paid_per_share"], data["break_even_price"]),
                         (49.6, 50, 50.2))
        self.assertEqual((data["gross"], data["costs"], data["net"]), (4, 6, -2))
        self.assertEqual((data["debit"], data["credit"], data["zero_value_net"]), (500, 498, -500))
        self.assertEqual(data["rise_eur"], 6)
        self.assertEqual(data["previous_tick"]["net"], -.1)
        self.assertIn("49,60 €", answer(data, "fr"))
        self.assertIn("€50.20", answer(data, "en"))

    def test_separate_resales_can_erase_a_gain_at_identical_gross_proceeds(self):
        with patch("socket.socket.connect", side_effect=AssertionError), patch("sqlite3.connect", side_effect=AssertionError):
            data = request(EXERCISES["exits"], "lots")
        self.assertEqual((data["gross_entry"], data["gross_exit"], data["net"]), (500, 505, -1))
        self.assertEqual((data["break_even_price"], data["rise_pct"]), (50.6, 1.2))
        self.assertEqual([x["commission"] for x in data["sales"]], [2, 2])
        self.assertEqual(data["single_sale"], dict(unit_price=50.5, exit_commission=2, net=1, separate_fee_difference=2))
        self.assertIsNone(data["single_unavailable"])
        self.assertFalse(data["synthetic"])
        self.assertIsNone(data["passive"]["savings"])
        self.assertIn("Same gross", answer(data, "en"))

    def test_off_grid_mean_is_never_promoted_to_a_tradable_price(self):
        data = calculate_tickets(dict(**TERMS, buys=[row(1, "10.01"), row(2, 10)], sales=[row(1, 13), row(2, 11)]))
        self.assertAlmostEqual(data["weighted_entry"], 30.01 / 3)
        self.assertEqual(data["gross_entry"], 30.01)
        self.assertEqual(data["break_even_price"], 12.67)
        self.assertEqual(data["at_break_even"]["net"], 0)
        self.assertIsNone(data["single_sale"])
        self.assertEqual(data["single_unavailable"], "average_between_ticks")
        self.assertIn("entre deux centimes", answer(data, "fr"))

    def test_range_edges_and_later_loss_do_not_discard_observable_scenarios(self):
        data = calculate_tickets(dict(TERMS, tariff="BOLERO-DE", buys=[row(1, 990)], sales=[row(1, "1000.01")]))
        self.assertEqual((data["break_even_price"], data["later_loss"]["net"], data["net"]), (1000, -9.99, -9.99))
        self.assertEqual((data["recovery"]["unit_price"], data["recovery"]["net"]), (1010, 0))
        self.assertIn("Retour en perte", answer(data, "fr"))
        top = dict(TERMS, tariff="BOLERO-BRU", buys=[row(2, 125000)])
        edge = calculate_tickets(dict(top, sales=[row(2, 125000)]))
        self.assertEqual(edge["net"], -640)
        self.assertIsNone(edge["break_even_price"])
        self.assertIsNone(edge["recovery"])
        self.assertIn("seuil commun indisponible", answer(edge, "fr"))
        above = calculate_tickets(dict(top, sales=[row(1, 150000)] * 2))
        self.assertIsNone(above["single_sale"])
        self.assertEqual(above["single_unavailable"], "outside_schedule")
        self.assertIsNotNone(above["break_even_price"])
        self.assertIn("outside documented", answer(above, "en"))
        self.assertEqual(request(dict(top, sales=[row(2, 125001)]), "lots")["reason"], "range")

    def test_loss_at_last_common_tick_preserves_the_sale_and_does_not_extrapolate(self):
        for tariff in ("BOLERO-BRU", "BOLERO-PAR"):
            with self.subTest(tariff=tariff):
                data = calculate_tickets(dict(TERMS, tariff=tariff,
                    buys=[row(843, 296), row(606, 296), row(1, "6.50")],
                    sales=[row(843, "296.55"), row(607, "296.55")]))
                self.assertEqual((data["debit"], data["net"]), (429448, -.50))
                for key, price, net in (("previous_tick", 296.53, -14.50), ("at_break_even", 296.54, 0),
                                        ("later_loss", 296.55, -.50)):
                    self.assertEqual((data[key]["unit_price"], data[key]["net"]), (price, net))
                self.assertIsNone(data["recovery"])  # 843 × 296.56 = 250000.08, beyond the last fee band.
                self.assertIn("aucun rattrapage dans la plage documentée", answer(data, "fr"))
                self.assertIn("no recovery within the documented range", answer(data, "en"))

    def test_first_recovery_is_local_and_the_next_fee_jump_can_erase_it(self):
        def case(price):
            return calculate_tickets(dict(TERMS, tariff="BOLERO-DE", buys=[row(399, "4.93")],
                                          sales=[row(200, price), row(199, price)]))

        data = case("5.03")
        for key, price, net in (("at_break_even", 5, 2.93), ("later_loss", 5.01, -3.08), ("recovery", 5.02, .91)):
            self.assertEqual((data[key]["unit_price"], data[key]["net"]), (price, net))
        self.assertEqual((data["net"], case("5.05")["net"]), (-5.10, 2.88))
        fr, en = answer(data, "fr"), answer(data, "en")
        self.assertIn("−5,10 € net", fr.splitlines()[0])
        self.assertIn("5,02 € → 0,91 € net", fr)
        self.assertIn("Un autre palier", fr)
        self.assertIn("−€5.10 net", en.splitlines()[0])
        self.assertIn("A later fee step", en)

    def test_second_sale_changes_band_during_recovery_search(self):
        # A separate purchase adds €2.50. Recovery now requires both resale fee jumps.
        data = calculate_tickets(dict(TERMS, tariff="BOLERO-DE",
                                      buys=[row(1, "4.93"), row(398, "4.93")],
                                      sales=[row(200, "5.04"), row(199, "5.04")]))
        self.assertEqual((data["break_even_price"], data["at_break_even"]["net"]), (5, .43))
        self.assertEqual((data["later_loss"]["unit_price"], data["later_loss"]["net"]), (5.01, -5.58))
        self.assertEqual(data["net"], -3.61)
        self.assertEqual(data["recovery"], dict(unit_price=5.05, gross=47.88, exit_commission=30,
                                                 costs=47.50, net=.38))

    def test_compare_exact_debit_and_horizon_only_for_matching_dates(self):
        # Fictional public URL and rate for a finite arithmetic check.
        savings = dict(annual_pct="3.65", currency="EUR", source="https://example.org/hypothesis",
                       published="2026-12-01", valid_from="2026-12-01", valid_until="2027-01-31",
                       value_from="2026-12-23", value_until="2027-01-02", tax_pct=20, fees_eur="0.10")
        data = dict(EXERCISES["average"], start="2026-12-22", end="2027-01-02", savings=savings)
        record = request(data, "tickets")
        self.assertEqual(record["passive"]["capital"], 500)
        self.assertEqual(record["passive"]["savings"]["net"], .30)
        self.assertEqual(record["passive"]["net_minus_savings"], -2.30)
        self.assertEqual(record["tariff"]["sale_as_of"], "2027-01-02")
        self.assertIn(savings["source"], answer(record, "fr"))
        bad = request(dict(data, savings=dict(savings, published="2027-01-02")), "tickets")
        self.assertIsNone(bad["passive"]["savings"])
        self.assertNotIn("net_minus_savings", bad["passive"])

    def test_no_extra_fields_short_sales_identifiers_or_partial_positions(self):
        for bad in (dict(account="USD"), dict(quote="USD"), dict(buys=[]), dict(sales=[]), dict(sales=None),
                    dict(buys=[row(1, 2)] * 21), dict(sales=[row(1, 2)] * 21), dict(buys=[row(10, -1)]),
                    dict(sales=[row(9, 50)]), dict(sales=[row(11, 50)]), dict(buys=[row(True, 10)]),
                    dict(buys=[row("1.5", 49)]), dict(sales=[row(10, "0.001")]), dict(sales=[row(10, 0)]),
                    dict(buys=[row(10, 100000001)]), dict(sales=[row(10, 100000001)]),
                    dict(buys=[dict(row(10, 20), name="FAKE-PRIVATE")]), dict(sales=[dict(row(10, 50), id="FAKE-PRIVATE")]),
                    dict(filename="FAKE-PRIVATE"), dict(orders=True), dict(leverage=2), dict(end="2026-12-23"),
                    dict(tariff="FAKE-PRIVATE"), dict(tariff="SAXO-BE-NASDAQ-BRONZE")):
            with self.subTest(case=bad):
                result = request(dict(EXERCISES["average"], **bad), "lots")
                self.assertEqual(result["state"], "INCOMPLETE")
                self.assertNotIn("net", result)
                self.assertNotIn("FAKE-PRIVATE", json.dumps(result))
        raw = json.dumps(EXERCISES["average"]).encode()
        duplicate = request(raw.replace(b'"quantity": 2', b'"quantity": 1, "quantity": 2'), "tickets")
        self.assertEqual(duplicate["state"], "INCOMPLETE")

    def test_both_languages_from_a_foreign_directory_no_transcript_written(self):
        for command, label, expected in (("lots", "moyenne", -2), ("tickets", "average", -2),
                                         ("lots", "sorties", -1), ("tickets", "exits", -1)):
            main = ROOT/"replay.py" if command == "lots" else SKILL/"scripts/run.py"
            args = [sys.executable, "-B", "-S", str(main), command, "--demo", label]
            p = subprocess.run([*args, "--json"], cwd=self.d, capture_output=True, timeout=20)
            data = json.loads(p.stdout)
            self.assertEqual(p.returncode, 0)
            self.assertTrue(data["paper_only"] and data["synthetic"])
            self.assertEqual(data["net"], expected)
            output = subprocess.run(args, cwd=self.d, capture_output=True, timeout=20)
            self.assertEqual(output.returncode, 0)
            self.assertIn(data["tariff"]["url"], output.stdout.decode())
            bad = subprocess.run([*args, "--file", "FAKE-PRIVATE"], cwd=self.d, capture_output=True, timeout=20)
            self.assertEqual(bad.returncode, 2)
            self.assertNotIn(b"FAKE-PRIVATE", bad.stdout + bad.stderr)
        self.assertEqual(list(self.d.iterdir()), [])
