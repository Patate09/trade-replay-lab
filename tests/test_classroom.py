"""Verify the two printable worksheets against the offline demos they cite."""
import re
import unittest

from base import ROOT
from run import execute, parser


PAGE = ROOT / "docs/classroom.md"


class Classroom(unittest.TestCase):
    def test_readme_questions_have_direct_links_and_matching_paper_commands(self):
        implementations = []
        cli = parser()
        for filename, page, names in (
            ("README.fr.md", "lab.html", ("apports", "tob", "rythme", "robustesse", "choc")),
            ("README.md", "lab-en.html", ("flows", "belgian-tax", "cadence", "robustness", "shock")),
        ):
            intro = (ROOT / filename).read_text(encoding="utf-8").split("\n## ", 1)[0]
            self.assertIn("docs/classroom.md", intro)
            self.assertIn("docs/install.md#codex-en-français)" if ".fr." in filename else "docs/install.md#codex)", intro)
            self.assertIn(f"https://patate09.github.io/trade-replay-lab/{page}#worksheet", intro)
            self.assertIn("$trade-replay", intro)
            demos = []
            for name, anchor in zip(names, ("flows", "trade", "cadence", "audit", "shock")):
                self.assertIn(f"https://patate09.github.io/trade-replay-lab/{page}#{anchor}", intro)
                self.assertIn(f"`python -B replay.py {name} --demo`", intro)
                result = execute(cli.parse_args([name, "--demo", "--json"]))
                self.assertTrue(result["synthetic"] and result["paper_only"])
                self.assertEqual(result["state"], "ESTIMATE")
                demos.append(result)
            implementations.append(demos)
            flows, tax, cadence, audit, shock = demos
            amounts = [(flows["change"], 0), (flows["net"], 0), (tax["exits"]["stop"]["net"], 2),
                       (tax["exits"]["gap"]["net"], 2), (cadence["monthly"]["costs"], 0),
                       (cadence["grouped"]["costs"], 0), (audit["net"], 0), (audit["net_without_best"], 0),
                       (shock["liquidation_loss"], 2), (shock["displayed_loss"], 0)]
            for value, places in amounts:
                formatted = f"{abs(value):.{places}f}"
                expected = formatted.replace(".", ",") + " €" if ".fr." in filename else "€" + formatted
                self.assertIn(expected, intro)
        self.assertEqual(*implementations)

    def test_bilingual_worksheets_match_the_demos_and_keep_answers_folded(self):
        page = PAGE.read_text(encoding="utf-8")
        cli = parser()
        for language, flows, audit, lab in (("Français", "apports", "robustesse", "lab.html"),
                                            ("English", "flows", "robustness", "lab-en.html")):
            with self.subTest(language=language):
                section = page.split("## " + language + "\n", 1)[1].split("\n## ", 1)[0]
                sheet, folded = section.split("<details>")
                key, notes = folded.split("</details>")
                self.assertIn(f"https://patate09.github.io/trade-replay-lab/{lab}#flows", notes)
                self.assertEqual(re.findall(r"`([a-z]+) --demo`", notes), [flows, audit])
                a, b = [execute(cli.parse_args([name, "--demo", "--json"])) for name in (flows, audit)]
                self.assertTrue(a["synthetic"] and b["synthetic"])
                fr = language == "Français"

                def eur(value, places=0):
                    amount = f"{abs(value):,.{places}f}"
                    return amount.replace(",", " ").replace(".", ",") + " €" if fr else "€" + amount

                shock = execute(cli.parse_args(["choc" if fr else "shock", "--demo", "--json"]))
                self.assertIn(lab + "#worksheet", sheet)
                for amount, places in ((shock["current"]["net"], 2), (shock["shocked"]["net"], 0),
                                       (shock["liquidation_loss"], 2), (shock["displayed_loss"], 0)):
                    self.assertIn(eur(amount, places), key)
                    self.assertNotIn(eur(amount, places), sheet)
                self.assertIn(eur(a["change"]), sheet)
                self.assertIn(f"| {a['start']} | {eur(a['opening'])} ", sheet)
                for row in a["rows"]:
                    sign = "+" if row["flow"] > 0 else ""
                    self.assertIn(f"| {row['date']} | {eur(row['value'])} | {sign}{eur(row['flow'])} |", sheet)
                self.assertIn(eur(a["cash"]["closing"]), key)
                self.assertIn(eur(a["rows"][0]["closing"]), key)
                self.assertIn(eur(a["net"]), key)
                self.assertNotIn(eur(a["net"]), sheet)
                equations = key.replace(" ", "").replace(",", "").replace("−", "-")
                self.assertIn(f"{a['closing']:g}-{a['opening']:g}-{a['flows']:g}={a['net']:g}", equations)
                self.assertIn(f"{a['rows'][0]['net']:g}+{a['rows'][1]['net']:g}={a['net']:g}", equations)

                self.assertIn(" | ".join(eur(row["exit"], 2) for row in b["rows"]), sheet)
                self.assertIn(eur(b["rows"][0]["entry_commission"]), sheet)
                self.assertEqual(sheet.count("…"), 2 * b["count"])
                self.assertIn(eur(b["rows"][-1]["break_even_price"], 2), key)
                self.assertIn("−" + eur(b["net_without_best"]), key)
                for code, label in (("gross", "Brut" if fr else "Gross"),
                                    ("costs", "Courtage" if fr else "Brokerage"), ("net", "Net")):
                    values = [row[code] for row in b["rows"]] + [b[code]]
                    cells = [("+" if x > 0 and code != "costs" else "") + f"{x:g}".replace("-", "−") for x in values]
                    self.assertIn("| " + " | ".join([label, *cells]) + " |", key)
                for field in ("effective_from", "consulted_on"):
                    self.assertIn(b["tariff"][field], notes)

    def test_relative_sources_are_available_offline(self):
        links = re.findall(r"\]\((\.\./[^)]+)\)", PAGE.read_text(encoding="utf-8"))
        self.assertEqual({link.split("/")[-1] for link in links},
                         {"SKILL.md", "FLOWS.md", "AUDIT.md", "FEES.md", "SHOCK.md", "LICENSE"})
        for link in links:
            self.assertTrue((PAGE.parent / link).is_file(), link)
