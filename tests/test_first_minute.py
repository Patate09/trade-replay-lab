"""The public first example must work from a clean lab or a standalone skill."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
from unittest.mock import patch

from base import Local, ROOT, SKILL
from common import Problem, RELEASE
from economics import Costs
from first_look import example_card, summary
from reconcile import line
from run import parser
from sample import sample_plan
from test_p2 import invoke
import release_check as release
import verify


CARD = ("card", "--profile", ".agents/skills/trade-replay/assets/example.json",
        "--symbol", "FICT", "--entry", "101.50", "--stop", "100.20", "--target", "103.45", "--qty", "5")


class FirstMinute(Local):
    def test_fict_matches_the_full_card_without_replay_or_journal(self):
        full = json.loads(release.run(ROOT, "replay.py", *CARD))
        release.check_fict(full, RELEASE)
        with patch("engine.simulate", side_effect=AssertionError), \
                patch("socket.socket.connect", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError), \
                patch("card.fresh_folder", side_effect=AssertionError):
            short = invoke("example")
        self.assertEqual(short, full)
        self.assertEqual(short["blocks"], ["gap_budget", "stress_budget"])
        self.assertFalse(short["includes_journal"])
        self.assertNotIn("sim", short)
        for cwd, script in ((ROOT, "replay.py"), (SKILL, "scripts/run.py")):
            with self.subTest(script=script):
                self.assertEqual(json.loads(release.run(cwd, script, "example", "--json")), full)

    def test_both_first_commands_show_the_deciding_amounts(self):
        for lang, readme, args in (("en", "README.md", []), ("fr", "README.fr.md", ["--lang", "fr"])):
            with self.subTest(lang=lang):
                page = (ROOT / readme).read_text(encoding="utf-8")
                command = " ".join(["python", "-B", "replay.py", "example", *args])
                # Never execute commands read from Markdown.
                self.assertEqual(re.search(r"```sh\n(.*?)\n```", page, re.S)[1], command)
                self.assertIn("python -B replay.py " + " ".join(CARD), page)
                self.assertIn("tests/test_first_minute.py", page)
                text = release.run(ROOT, "replay.py", "example", *args)
                self.assertEqual(text, release.run(SKILL, "scripts/run.py", "example", *args))
                self.assertTrue(text.startswith("BLOCK"))
                self.assertLessEqual(len(text.splitlines()), 20)
                self.assertLessEqual(max(map(len, text.splitlines())), 80)
                self.assertIn("fictif" if lang == "fr" else "fictional", text.lower())
                for token in ("FICT", "2025-03-03", "EUR", "USD", "1.13", "35.00", "36.13", "39.44",
                              "+1.32", "-1.01", "-13.50", "103.16", "103.19", "91.12", "0.00601831"):
                    self.assertIn(token.replace(".", ",") if lang == "fr" else token, text)
                for token in ("1.13", "36.13", "39.44", "1.32", "103.16", "91.12"):
                    self.assertIn(token.replace(".", ",") if lang == "fr" else token, page)

    def test_french_screen_uses_utf8_with_a_legacy_pipe_and_no_site_packages(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONTZPATH="")
        args = [sys.executable, "-B", "-S", ROOT / "replay.py", "example", "--lang", "fr"]
        out = subprocess.run(args, cwd=self.d, env=env, capture_output=True, check=True, timeout=30)
        self.assertIn("dépassement 1,13 EUR", out.stdout.decode("utf-8"))
        self.assertIn("Épargne", out.stdout.decode("utf-8"))
        self.assertEqual(list(self.d.iterdir()), [])

    def test_isolated_launchers_load_their_own_modules_from_another_directory(self):
        # Direct execution must not depend on path setup by the verification helper.
        elsewhere = self.d / "other folder"
        elsewhere.mkdir()
        (elsewhere / "agenda.py").write_text("raise AssertionError('unexpected module')\n", encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(elsewhere))
        original = release.run(ROOT, "replay.py", "bilan", "--demo", "rebond", "--json")
        self.assertEqual(json.loads(original)["rebound"]["rise_pct"], 26)
        modes = [("-I",)]
        if sys.version_info >= (3, 11):
            modes.append(("-E", "-P"))
        for mode in modes:
            for script in (ROOT / "replay.py", SKILL / "scripts/run.py"):
                with self.subTest(script=script, mode=mode):
                    cmd = [sys.executable, *mode, "-S", "-B", "-X", "utf8", script,
                           "bilan", "--demo", "rebond", "--json"]
                    p = subprocess.run(cmd, cwd=elsewhere, env=env, encoding="utf-8",
                                       capture_output=True, timeout=30)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    self.assertEqual(json.loads(p.stdout), json.loads(original))
        self.assertEqual([p.name for p in elsewhere.iterdir()], ["agenda.py"])

    def test_offline_checker_does_not_supply_script_or_working_directory(self):
        folder = self.d / "trusted test"
        folder.mkdir()
        check = folder / "flags.py"
        check.write_text(
            "import sys\nfrom pathlib import Path\n"
            "paths = {Path(p).resolve() for p in sys.path}\n"
            "print(bool(sys.flags.isolated and sys.flags.no_site and "
            "Path.cwd() not in paths and Path(__file__).parent.resolve() not in paths))\n",
            encoding="utf-8",
        )
        self.assertEqual(release.offline_entry(self.d, check), "True")

    def test_quiz_inputs_are_reproducible_in_both_languages_without_user_data(self):
        guide = (SKILL / "references/BRIEF.md").read_text(encoding="utf-8")
        section = guide.split("## Try a different example\n", 1)[1].split("\n## After a move", 1)[0]
        # Only parse literal JSON. Never run shell text from the guide.
        examples = re.findall(r"^```json\n(.*?)\n```$", section, re.M | re.S)
        self.assertEqual(len(examples), 3)
        results = []
        for i, example in enumerate(examples):
            pair = ("apports", "flows") if i == 1 else ("bilan", "brief")
            answers = []
            for launcher, cmd in zip((ROOT / "replay.py", SKILL / "scripts/run.py"), pair):
                args = [sys.executable, "-I", "-B", "-S", "-X", "utf8", launcher, cmd, "--stdin", "--json"]
                p = subprocess.run(args, cwd=self.d, input=json.dumps(json.loads(example)),
                                   capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(p.returncode, 0, p.stderr)
                data = json.loads(p.stdout)
                self.assertEqual((data["version"], data["paper_only"], data["synthetic"], data["currency"]),
                                 (RELEASE, True, False, "EUR"))
                answers.append(data)
            self.assertEqual(*answers)
            results.append(answers[0])
        a, b, c = results
        self.assertEqual(a["base"]["tariff"]["id"], "SAXO-BE-BRU-BRONZE")
        self.assertEqual(a["base"]["debit"], 202)
        self.assertEqual(a["rebound"], dict(state="below", from_price=40, to_price=51, rise_eur=44,
                                            rise_pct=27.5, at_price=0, prior_net=-.04))
        self.assertEqual([row["net"] for row in b["rows"]], [-200, 180])
        self.assertEqual((b["net"], b["gross"], b["costs"], b["cash"]["closing"]), (-20, None, None, 1450))
        base = c["base"]
        self.assertEqual((base["tariff"]["id"], base["tariff"]["edition"]), ("BOLERO-DE", "S101-2026-01"))
        self.assertEqual([(base[key]["unit_price"], base[key]["costs"], base[key]["net"])
                          for key in ("at_break_even", "later_loss", "recovery")],
                         [(500, 10, 0), (500.01, 20, -9.98), (505, 20, 0)])
        self.assertEqual(c["rebound"]["prior_net"], -.02)
        self.assertEqual(list(self.d.iterdir()), [])

    def test_no_files_even_in_a_recognized_sync_folder(self):
        here = self.d / "OneDrive" / "lab with spaces"
        here.mkdir(parents=True)
        for script in (ROOT / "replay.py", SKILL / "scripts/run.py"):
            self.assertTrue(release.run(here, script, "example", "--lang", "fr").startswith("BLOCK"))
        self.assertEqual(list(here.iterdir()), [])

    def test_no_custom_inputs_or_output_options_on_the_example(self):
        cli = parser()
        for args in (("--lang", "xx"), ("--out", "x"), ("--journal", "x"), ("--plan", "x"),
                     ("--profile", "x"), ("--qty", "6"), ("--download",), ("--lang", "fr", "--json")):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exc:
                    cli.parse_args(["example", *args])
                self.assertEqual(exc.exception.code, 2)

    def test_changed_budget_drives_the_screen_including_subcent_excess(self):
        for risk, state, gap, stress in ((34, "BLOCK", "2,13", "5,44"), (36.132, "BLOCK", "<0,01", "3,30"),
                                         (37, "BLOCK", "0,00", "2,44"), (44, "REVIEW", "0,00", "0,00")):
            raw = sample_plan()
            raw["profile"]["limits"]["risk"] = risk
            with self.subTest(risk=risk), patch("first_look.sample_plan", return_value=raw):
                card = example_card()
                text = summary(card, "fr").splitlines()
                self.assertTrue(text[0].startswith(state))
                self.assertTrue(text[1].endswith("dépassement " + gap + " EUR"))
                self.assertTrue(any("gap -39,44" in s and s.endswith("dépassement " + stress + " EUR")
                                    for s in text))
                self.assertNotIn("1,13 EUR", "\n".join(text))

    def test_example_does_not_relabel_other_inputs_as_fictitious(self):
        raw = sample_plan()
        for other in (None, {}, dict(raw, symbol="OTHER"), dict(raw, synthetic=False),
                      dict(raw, profile=[]), dict(raw, profile=dict(raw["profile"], synthetic=False))):
            with self.subTest(other=type(other)), patch("first_look.sample_plan", return_value=other):
                with self.assertRaises(Problem):
                    example_card()
        raw["profile"]["savings"]["accrual"] = "next_day"
        with patch("first_look.sample_plan", return_value=raw):
            card = example_card()
        with self.assertRaises(Problem):
            summary(card, "fr")

    def test_first_break_even_ticks_recompute_each_exit(self):
        card = example_card()
        costs = Costs.from_dict(card["costs"], "USD")
        for key, mode, price, previous, first in (
                ("break_even_limit", "target", 103.16, -.038785, .006397),
                ("break_even_market", "time", 103.19, -.043095, .002073)):
            with self.subTest(key=key):
                self.assertEqual(card["sizing"][key], price)
                for offset, expected in ((-.01, previous), (0, first)):
                    result = line(costs, 101.50, round(price + offset, 2), 5, mode)
                    self.assertAlmostEqual(result["net"], expected, places=6)

    def test_distribution_check_detects_omitted_or_changed_examples(self):
        launches = [(self.d, "script", "one"), (self.d, "script", "two")]
        card = {"state": "BLOCK"}
        good = [json.dumps(card), "BLOCK 1.13", "BLOCK 1,13"]
        with self.assertRaises(ValueError):
            release.check_examples([], card)
        for changed in (["{}", *good[1:]], [good[0], "BLOCK 1.13 changed", good[2]],
                        [*good[:2], "BLOCK 1,14"]):
            with self.subTest(changed=changed), patch.object(release, "run", side_effect=good + changed):
                with self.assertRaises(ValueError):
                    release.check_examples(launches, card)

    def test_distribution_check_detects_files_created_by_an_example(self):
        def simulate_write(root, launcher, command, *args):
            (root / "unexpected.json").write_bytes(b"{}")
            if "--json" in args:
                return "{}"
            return "BLOCK 1,13" if "fr" in args else "BLOCK 1.13"

        with patch.object(release, "run", side_effect=simulate_write):
            with self.assertRaisesRegex(ValueError, "modifié"):
                release.check_examples([(self.d, "script", "one")], {})

    def test_python_reuse_matches_the_reference_amounts(self):
        doc = json.loads(verify.run(self.d, sys.executable, "-B", ROOT / "examples/costs.py")[0])
        sizing = json.loads(release.run(ROOT, "replay.py", *CARD))["sizing"]
        self.assertEqual(doc, {key: sizing[key] for key in
                              ("gross_target", "target_friction", "target_net", "break_even_limit",
                               "stop_net", "gap_5_net", "risk_budget", "blocks")})
        self.assertEqual(list(self.d.iterdir()), [])
