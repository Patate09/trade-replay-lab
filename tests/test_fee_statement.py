"""Anonymous fictional CSVs only. No account data, external requests or brokers."""

import csv
import io
import json
import os
from unittest.mock import patch

from base import Local, ROOT
from common import Problem
from fee_question import EXAMPLE, QuestionError, read_question, resolve
from fee_statement import DEMO, EN, FR, MAX_BYTES, MAX_PURCHASES, parse_statement, read_local
from test_fee_question import BRUSSELS, ask, call


ITEM = "2025-01-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;" + BRUSSELS
VALID = FR + "\n" + ITEM + "\n"
MARKER = "FICTIVE_PRIVATE_MARKER"


class OfflineStatement(Local):
    def setUp(self):
        super().setUp()
        self.file = self.d.resolve() / (MARKER + " essai.csv")

    def read(self, text=VALID, *options):
        self.file.write_bytes(text.encode("utf-8"))
        return ask("--releve", str(self.file), *options)

    def test_receipt_replaces_the_buy_fee_and_keeps_provenance(self):
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError), \
                patch("engine.simulate", side_effect=AssertionError):
            data = self.read("\ufeff" + VALID.replace("\n", "\r\n"))
        self.assertNotIn(MARKER, json.dumps(data))
        self.assertFalse(data["synthetic"])
        self.assertTrue(data["paper_only"])
        self.assertEqual(data["scope"], "recorded_entry_and_exit_brokerage")
        self.assertEqual(data["statement"], dict(date="2025-01-21", line=2, source="local_csv", taxes=0,
                                                 other_fees=1, total_charges=3, exit_taxes_included=False))
        self.assertEqual(data["tariff"]["as_of"], "2026-12-21")
        self.assertEqual((data["entry_commission"], data["debit"], data["unchanged_credit"]), (2, 503, 498))
        self.assertEqual((data["unchanged_net"], data["rise_pct"], data["rise_eur"]), (-5, 1, 5))
        self.assertEqual((data["break_even_price"], data["zero_value_net"]), (50.5, -503))
        self.assertEqual(data["previous_tick"]["net"], -.1)
        self.assertEqual(data["at_break_even"]["net"], 0)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), ("\ufeff" + VALID.replace("\n", "\r\n")).encode())

    def test_all_installations_use_the_same_fake_csv_and_never_ask_for_a_login(self):
        demo = ask("--demo-releve")
        self.assertTrue(demo["synthetic"])
        self.assertEqual(demo["statement"]["date"], "2026-12-21")
        self.assertEqual((demo["gross_entry"], demo["entry_commission"], demo["debit"]), (500, 2, 503))
        for cmd, flag in (("frais", "--demo-releve"), ("fee-check", "--statement-demo")):
            for skill in (True, False):
                run = call(self.d, cmd, flag, "--json", skill=skill)
                self.assertEqual(run.returncode, 0)
                self.assertEqual(json.loads(run.stdout), demo)
        for file in ("README.fr.md", "README.md"):
            self.assertIn(DEMO.strip(), (ROOT/file).read_text(encoding="utf-8"))
        self.assertEqual(list(self.d.iterdir()), [])

    def test_readable_both_ways_no_recalculated_purchase_or_tax_rate(self):
        self.read()
        for cmd, option, words in (("frais", "--releve", ["Relevé local 2025-01-21", "50,50 €", "−5,00 €",
                                                            "autres frais 1,00 €", "Revente hors taxes"]),
                                    ("fee-check", "--statement", ["Local statement 2025-01-21", "€50.50",
                                                                    "−€5.00", "other fees €1.00", "Resale excludes"])):
            result = call(self.d, cmd, option, self.file, "--details")
            self.assertEqual(result.returncode, 0)
            output = result.stdout.decode("utf-8")
            self.assertNotIn(MARKER, output)
            self.assertNotIn("Commission à l’achat", output)
            for word in (*words, "2026-12-21", "2025-10-01", BRUSSELS):
                self.assertIn(word, output)
            self.assertEqual(result.stderr, b"")

    def test_headers_and_delimiters_are_explicit_and_unambiguous(self):
        for header in (FR, FR.replace("quantite", "quantité").replace("prix_unitaire", "prix unitaire"), EN):
            for delimiter in (";", ","):
                target = io.StringIO()
                writer = csv.writer(target, delimiter=delimiter)
                writer.writerow(header.split(";"))
                writer.writerow(ITEM.replace("ACHAT", "BUY").split(";"))
                with self.subTest(header=header, delimiter=delimiter):
                    self.assertEqual(self.read(target.getvalue())["debit"], 503)
        self.assertEqual(self.read((EN + "\n" + ITEM.replace("ACHAT", "BUY").replace(",", "."))
                                   .replace(";", ","))["state"], "ESTIMATE")

    def test_multiple_independent_purchases_require_an_explicit_physical_row(self):
        rows = VALID + ITEM.replace("10;50,00", "100;50,00") + "\n"
        self.assertEqual(self.read(rows)["reason"], "line")
        first = self.read(rows, "--ligne", "2")
        second = self.read(rows, "--row", "3")
        self.assertEqual((first["gross_entry"], second["gross_entry"]), (500, 5000))
        self.assertEqual(second["statement"]["line"], 3)
        for bad in ("0", "1", "4", "-1", "02", "1.5", "one"):
            self.assertEqual(self.read(rows, "--ligne", bad)["state"], "INCOMPLETE")
        self.assertEqual(self.read(rows.replace("100;50,00", "0;50,00"), "--ligne", "2")["state"], "INCOMPLETE")

    def test_unselected_rows_also_need_a_past_or_present_date_and_known_eur_code(self):
        for old, new, reason in (("2025-01-21", "2999-12-21", "when"),
                                 (BRUSSELS, "FICTIVE-PRIVATE-TEXT", "unknown"),
                                 (BRUSSELS, "SAXO-BE-NASDAQ-BRONZE", "currency")):
            with self.subTest(field=old, reason=reason):
                result = self.read(VALID + ITEM.replace(old, new) + "\n", "--ligne", "2")
                self.assertEqual(result["reason"], reason)
                self.assertNotIn(new, json.dumps(result))

    def test_no_guess_for_unverified_brokerage_or_incompatible_dates(self):
        for tag in ("IBKR-BE-EUR", "MISSING-X", "SAXO-BE-NASDAQ-BRONZE", "SYNTHETIC"):
            result = self.read(VALID.replace(BRUSSELS, tag))
            self.assertEqual(result["state"], "INCOMPLETE")
            self.assertNotIn("tariff", result)
        for d in ("2025-02-29", "21/12/2025", "2999-12-21", ""):
            self.assertIn(self.read(VALID.replace("2025-01-21", d))["reason"], ("when", "csv"))
        self.assertEqual(self.read(VALID, "--date", "2025-01-20")["reason"], "when")
        self.assertEqual(self.read(VALID, "--date", "2026-12-20")["reason"], "when")
        self.assertEqual(self.read(VALID, "--date", "2026-12-22")["tariff"]["as_of"], "2026-12-22")

    def test_strict_data_only_never_infer_a_zero_or_accept_free_text(self):
        for value in ("", " ", "2.123", "1e2", "+2", "-1", "NaN", "inf", "2 €", "=1+1", "2\n3", MARKER):
            for i in (2, 3, 5, 6, 7):
                fields = ITEM.split(";")
                fields[i] = value
                with self.subTest(value=value, column=i), self.assertRaises(QuestionError):
                    parse_statement(FR + "\n" + ";".join(fields))
        bad_examples = (VALID.replace("ACHAT", "VENTE"), VALID.replace("EUR", "USD"),
                        VALID.replace("10;50,00", "1,5;50,00"), VALID.replace("10;50,00", "0;0,00"),
                        VALID.replace("tarif\n", "tarif;nom\n").replace(BRUSSELS, BRUSSELS + ";" + MARKER),
                        VALID.replace("autres_frais", "taxes"), VALID.replace("autres_frais", MARKER),
                        VALID.replace("2,00", '"2,00'), VALID.replace("1,00", "\x00"), FR + "\n",
                        VALID + "\n", FR + "\n" + (ITEM + "\n") * (MAX_PURCHASES + 1))
        for sample in bad_examples:
            with self.subTest(example=sample[:85]):
                data = self.read(sample)
                self.assertEqual(data["state"], "INCOMPLETE")
                self.assertNotIn(MARKER, json.dumps(data))
                self.assertNotIn("gross_entry", data)

    def test_nonlocal_sync_and_unknown_forms_are_refused_before_open(self):
        paths = ["https://example.invalid/in.csv", "//server/private.csv", r"\\server\share\x.csv",
                 "file:///private.csv", "data:etc.csv", "../input.csv", "name.csv:other.csv", "a.pdf",
                 "a.csv.gz", "OneDrive - Test/a.csv", "Dropbox/a.csv", "Google Drive/a.csv"]
        with patch("socket.socket.connect", side_effect=AssertionError), \
                patch("os.open", side_effect=AssertionError):
            for bad in paths:
                with self.subTest(path=bad), self.assertRaisesRegex(QuestionError, "local"):
                    read_local(bad)
        self.assertEqual(ask("--releve", str(self.file))["reason"], "local")
        self.file.mkdir()
        self.assertEqual(ask("--releve", str(self.file))["reason"], "local")

    def test_nonregular_overlong_or_malformed_file_stays_private(self):
        for raw in (b"\xff\xfe", b"\x00", b"x" * (MAX_BYTES + 1)):
            self.file.write_bytes(raw)
            result = call(self.d, "frais", "--releve", self.file, "--json")
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(MARKER.encode(), result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["state"], "INCOMPLETE")
        self.file.write_bytes(VALID.encode())
        with patch("stat.S_ISLNK", return_value=True), patch("os.open", side_effect=AssertionError):
            with self.assertRaisesRegex(QuestionError, "local"):
                read_local(str(self.file))
        if os.name == "posix":
            alias = self.d/"alias.csv"
            alias.symlink_to(self.file)
            with self.assertRaisesRegex(QuestionError, "local"):
                read_local(str(alias))

    def test_incompatible_arguments_and_ambiguous_names_never_read_or_echo_input(self):
        with patch("fee_statement.read_local", side_effect=AssertionError):
            for pair in (("--demo",), ("--demo-releve",), ("--tarif", BRUSSELS), ("10 actions à 50 €",)):
                self.assertEqual(ask("--releve", str(self.file), *pair)["state"], "INCOMPLETE")
        for extra in (("--releve", "bad", MARKER + ".csv"), ("--releve", "name", "extra", MARKER + ".csv"),
                      ("--releve", "one.csv", "--statement", MARKER),
                      ("--releve", MARKER, "--ligne", "2", "--row", "3"),
                      ("--releve", MARKER, "--date", "2026-12-21", "--date", "2026-12-22")):
            r = call(self.d, "frais", *extra, "--json")
            self.assertEqual(r.returncode, 2)
            self.assertNotIn(MARKER.encode(), r.stdout + r.stderr)
            self.assertIn("guillemets", (r.stdout + r.stderr).decode("utf-8"))

    def test_bogus_debit_cannot_change_the_shared_engine(self):
        costs, _ = resolve(read_question(EXAMPLE["fr"]))
        for value in (0, -1, True, float("nan"), float("inf"), "502"):
            with self.assertRaises(Problem):
                costs.break_even(50, 10, .01, entry_debit=value)
        self.assertEqual(costs.break_even(50, 10, .01), 50.4)
