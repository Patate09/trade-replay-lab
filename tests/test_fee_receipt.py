"""Verify the novice-facing promises in both launchers and both READMEs."""
import contextlib
import io
import json
import os
import re
from unittest.mock import patch

from base import Local, ROOT
from common import RELEASE
import package
import release_check as release
from fee_question import EXAMPLE
from fee_receipt import answer
from test_fee_question import BRUSSELS, ask, call


class FeeReceipts(Local):
    def test_exact_default_verdict_and_both_documented_transcripts(self):
        for command, lang, name, suffix in (("frais", "fr", "README.fr.md", " · TARIF À REVÉRIFIER"),
                                            ("fee-check", "en", "README.md", " · RECHECK TARIFF")):
            page = (ROOT / name).read_text(encoding="utf-8")
            # Trusted arguments only. Never run shell statements found in a document.
            question = EXAMPLE[lang]
            self.assertIn(f'$ python -B replay.py {command} "{question}"', page)
            for skill in (True, False):
                completed = call(self.d, command, question, skill=skill,
                                 env=dict(os.environ, PYTHONIOENCODING="cp1252"))
                self.assertEqual(completed.returncode, 0)
                line = completed.stdout.decode("utf-8").strip()
                self.assertEqual(len(line.splitlines()), 1)
                self.assertEqual(line, answer(ask("--demo"), lang))
                self.assertIn(line.removesuffix(suffix), page)
                self.assertIn("2025-10-01", line)
                self.assertIn(BRUSSELS, line)
                self.assertNotRegex(line, r"\b(BUY|SELL|PASS|ACHETER|VENDRE)\b")
        self.assertEqual(list(self.d.iterdir()), [])

    def test_command_help_is_utf8_before_parsing_even_with_old_windows_pipes(self):
        for skill in (True, False):
            result = call(self.d, "companies", "--help", skill=skill,
                          env=dict(os.environ, PYTHONIOENCODING="cp1252"))
            self.assertEqual(result.returncode, 0)
            self.assertIn("société", result.stdout.decode("utf-8"))

    def test_per_share_and_total_rises_are_never_swapped(self):
        demo = ask("--demo")
        line = answer(demo, "fr")
        self.assertIn("hausse minimale +0,80 % (+4,00 € au total)", line)
        self.assertIn("seuil 50,40 € par action", line)
        self.assertIn("à prix inchangé −4,00 €", line)
        self.assertIn("à zéro sans revente −502,00 €", line)
        result = call(self.d, "frais", "--demo", "--details")
        self.assertEqual(result.returncode, 0)
        output = result.stdout.decode("utf-8")
        self.assertEqual(output.splitlines()[0], line)
        for part in ("10 × 50,00 € = 500,00 €", "500,00 € + 2,00 € = 502,00 €", "498,00 € − 502,00 € = −4,00 €",
                     "50,00 € + 0,40 € = 50,40 €", "50,39 € → 3,90 € − 4,00 € = −0,10 €",
                     "50,40 € → 4,00 € − 4,00 € = 0,00 €", "Hors taxes", "EUR", "0,08 % × 504,00 €",
                     "2026-12-21", "2027-03-21", demo["tariff"]["url"]):
            self.assertIn(part, output)
        self.assertNotRegex(output, r"= 500,00 € \+")
        self.assertFalse(list(self.d.iterdir()))

    def test_amount_only_does_not_imply_a_share_price(self):
        result = ask("pour 500 €", "--tarif", BRUSSELS)
        text = answer(result, "fr", details=True)
        self.assertIn("504,00 € pour la ligne (théorique)", text)
        self.assertIn("quantité inconnue", text)
        self.assertNotIn("par action", text.lower())
        self.assertIn("503,99 € → 3,99 € − 4,00 € = −0,01 €", text)

    def test_never_round_away_a_loss_or_assume_the_debit_caps_all_losses(self):
        tiny = ask("1 action à 0,01 €", "--tarif", BRUSSELS)
        self.assertEqual((tiny["unchanged_net"], tiny["zero_value_net"]), (-4, -2.01))
        self.assertIn("ne sont pas un plafond", answer(tiny, "fr", details=True))
        near = ask("1 action à 2496,01 €", "--tarif", BRUSSELS)
        lines = answer(near, "fr", details=True)
        self.assertIn("−0,000008 €", lines)
        self.assertIn("≈ +", lines)
        self.assertNotIn("= ≈", lines)
        self.assertIn("Premier prix sans perte", lines)

    def test_bracket_range_and_expired_review_are_visible(self):
        q = ask("1 action à 990 €", "--tarif", "BOLERO-DE", "--date", "2035-01-01")
        fr = answer(q, "fr", details=True)
        en = answer(q, "en", details=True)
        for part in ("2026-01", "effet exacte inconnue", "perte possible", "TARIF À REVÉRIFIER"):
            self.assertIn(part, fr.splitlines()[0])
        self.assertIn("250,00 € < montant ≤ 1000,00 € → 5,00 €", fr)
        self.assertIn("1000,01 € → 10,01 € − 20,00 € = −9,99 €", fr)
        self.assertIn("1000,01 € → −9,99 € net · Frais de nouveau couverts à 1010,00 € → 0,00 € net", fr.splitlines()[0])
        self.assertIn("1010,00 € → 20,00 € − 20,00 € = 0,00 €", fr)
        self.assertIn("Costs covered again at €1010.00 → €0.00 net", en.splitlines()[0])
        self.assertIn("RECHECK TARIFF", en.splitlines()[0])
        self.assertIn(q["tariff"]["url"], en)
        self.assertEqual(answer(q, "en"), en.splitlines()[0])

    def test_500_and_100_euro_exercises_and_loss_scope(self):
        for count, pct, unit in ((10, 0.8, 50.4), (2, 4, 52)):
            with patch("socket.socket.connect", side_effect=AssertionError):
                q = ask(f"{count} actions à 50 €", "--tarif", BRUSSELS)
                self.assertEqual((q["rise_pct"], q["rise_eur"], q["break_even_price"]), (pct, 4, unit))
                self.assertEqual(q["zero_value_net"], -q["debit"])
                self.assertNotIn("return_forecast", q)
        self.assertIn("4,00 %", (ROOT / "docs/public.md").read_text(encoding="utf-8"))

    def test_install_check_has_no_site_or_hidden_network_dependency(self):
        archives = self.d/"fresh"
        clean = self.d/"installation sans dépendances"
        with contextlib.redirect_stdout(io.StringIO()):
            package.build(archives)
        release.verify_pair(archives, clean)
        copies = [(clean/release.LAB, "replay.py", "lab"), (clean/release.SINGLE, "scripts/run.py", "skill")]
        result = release.check_fee_install(copies, RELEASE)
        self.assertEqual(result["copies"], 2)
        self.assertTrue(result["no_site_packages"])
        self.assertTrue(result["python_sockets_blocked"])
        self.assertTrue(result["local_csv_checked"])
        self.assertTrue(result["ui_prompt_from_external_cwd"])
        with self.assertRaises(ValueError):
            release.check_fee_install(copies, "unknown")

    def test_offline_guard_blocks_socket_creation_before_any_connection(self):
        (self.d/"guard.py").write_text("import socket\nsocket.socket()\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "offline check: forbidden operation"):
            release.offline_entry(self.d, "guard.py")

    def test_installation_rejects_links_before_reading_any_linked_file(self):
        file = self.d/"file"
        file.write_text("test", encoding="utf-8")
        with patch("stat.S_ISLNK", return_value=True), patch("pathlib.Path.read_bytes", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "Lien"):
                release.installation_tree(self.d)

    def test_incomplete_never_prints_a_threshold_or_fake_source(self):
        for arg in ("--details", "--json"):
            r = call(self.d, "frais", "10 actions à 50 €", arg)
            self.assertEqual(r.returncode, 2)
            line = r.stdout.decode("utf-8")
            self.assertIsNone(re.search(r"https?://|hausse minimale|break_even|SAXO|BOLERO", line))
            if arg == "--json":
                self.assertEqual(json.loads(line)["reason"], "tariff")
