"""Offline teaching checks. These are internal examples, never independent usage."""
import importlib.util
import json
import shutil
import subprocess
import sys
from copy import deepcopy
from html.parser import HTMLParser
from unittest.mock import patch

from base import Local, ROOT, SKILL
from common import RELEASE
from first_look import example_card
import package
import release_check as release


def example_module(stem):
    spec = importlib.util.spec_from_file_location(stem, ROOT/"examples"/(stem+".py"))
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, "path", sys.path.copy()):
        spec.loader.exec_module(module)
    return module


lesson = example_module("lesson")
commission = example_module("commission")


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attributes = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)


class Lesson(Local):
    @classmethod
    def setUpClass(cls):
        cls.raw = release.run(ROOT, "examples/costs.py").encode()
        cls.row = json.loads(cls.raw)

    def invoke(self, raw, *args):
        return subprocess.run([sys.executable, "-I", "-B", "-S", "lesson.py", *args],
                              cwd=self.d, input=raw, capture_output=True, timeout=30)

    def test_isolated_consumer_accepts_the_eight_fields_without_the_lab(self):
        target = self.d/"lesson.py"
        shutil.copyfile(ROOT/"examples/lesson.py", target)
        source = target.read_bytes()
        sizing = example_card()["sizing"]
        self.assertEqual(self.row, {k: sizing[k] for k in lesson.EXPECTED})
        self.assertEqual(len(self.row), 8)
        for lang in ("fr", "en"):
            result = self.invoke(self.raw, "--lang", lang)
            self.assertEqual((result.returncode, result.stderr), (0, b""))
            text = result.stdout.decode("utf-8")
            self.assertTrue(text.startswith("BLOCK · gap_budget + stress_budget"))
            for token in ("+1.32", "-13.50", "-36.13", "35.00", "1.13", "22.63", "91.12", "103.16",
                          "0.00601831", "340 / 525600"):
                self.assertIn(token.replace(".", ",") if lang == "fr" else token, text)
        self.assertEqual(list(self.d.iterdir()), [target])
        self.assertEqual(target.read_bytes(), source)

    def test_budget_is_visible_before_the_answer_but_the_excess_is_hidden(self):
        for lang, budget, excess in (("en", "35.00 EUR", "1.13 EUR"), ("fr", "35,00 EUR", "1,13 EUR")):
            row = lesson.read_example(self.raw)
            for html, first in ((True, "<details>"), (False, "\n1. ")):
                prompt, answer = lesson.render(row, lang, html).split(first, 1)
                self.assertIn(budget, prompt)
                self.assertNotIn(excess, prompt)
                self.assertIn(excess, answer)

    def test_html_has_four_disclosures_and_no_active_or_remote_content(self):
        for lang in ("fr", "en"):
            with patch("socket.socket.connect", side_effect=AssertionError):
                html = lesson.render(lesson.read_example(self.raw), lang, True)
            page = Page()
            page.feed(html)
            self.assertEqual(page.tags.count("details"), 4)
            self.assertEqual(page.tags.count("summary"), 4)
            self.assertIn(("lang", lang), page.attributes)
            self.assertNotIn("url(", html.lower())
            self.assertIn("default-src 'none'", html)
            self.assertFalse({"script", "iframe", "a", "object", "form", "input", "link", "img"} & set(page.tags))
            self.assertFalse(any(k.startswith("on") or k in {"href", "src"} for k, _ in page.attributes))

    def test_contract_rejects_missing_changed_extra_and_nonfinite_fields(self):
        for key in self.row:
            other = dict(self.row)
            other.pop(key)
            for bad in (other, {**self.row, key: False}, {**self.row, key: str(self.row[key])}):
                with self.subTest(field=key), self.assertRaises(ValueError):
                    lesson.read_example(json.dumps(bad).encode())
        for data in (b"", b"[]", b"null", self.raw+b"0", b"\xff", b" "*4096+self.raw,
                     b'{"risk_budget":35,'+self.raw[1:], self.raw.replace(b"35.0", b"NaN"),
                     self.raw.replace(b"35.0", b"Infinity"), self.raw.replace(b"35.0", b"35.0000000000000001"),
                     json.dumps({**self.row, "extra": 0}).encode(),
                     json.dumps({**self.row, "blocks": ["gap_budget"]}).encode()):
            with self.assertRaises(ValueError):
                lesson.read_example(data)

    def test_bad_input_never_echoes_a_value_or_produces_a_lesson(self):
        shutil.copyfile(ROOT/"examples/lesson.py", self.d/"lesson.py")
        for raw in (b'{"extra":"TEST_MARKER"}', b"["*1500+b"]"*1500, self.raw+b" "*4096):
            result = self.invoke(raw, "--html")
            self.assertEqual((result.returncode, result.stdout), (2, b""))
            self.assertNotIn(b"TEST_MARKER", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
        for arg in ("--out", "--download", "--journal", "--profile", "--ht"):
            self.assertEqual(self.invoke(self.raw, arg).returncode, 2)

    def test_release_checks_fail_on_wrong_fields_or_a_fake_empty_run(self):
        card = example_card()
        with self.assertRaises(ValueError):
            release.check_reuse([], card, RELEASE, self.d/"none")
        with patch.object(release, "run", return_value="{}"), self.assertRaises(ValueError):
            release.check_reuse([ROOT], card, RELEASE, self.d/"invalid")

    def test_guide_and_packages_separate_lab_from_skill_and_private_returns(self):
        guide = (ROOT/"docs/reuse.md").read_text(encoding="utf-8")
        for command in ("python -B replay.py example", "python -B examples/commission.py",
                        "python -B examples/costs.py | python -B examples/lesson.py",
                        "node examples/costs.mjs | python -B examples/lesson.py"):
            self.assertIn(command, guide)
        for page in ("README.fr.md", "README.md", "CONTRIBUTING.md"):
            self.assertIn("docs/reuse.md", (ROOT/page).read_text(encoding="utf-8"))
        self.assertTrue({"examples/lesson.py", "examples/commission.py", "docs/reuse.md"} <= set(package.TOP))
        self.assertTrue(all("reuse.local" not in p for p in package.contents()))
        self.assertTrue(all("examples/" not in p for p in package.FILES))


class Commission(Local):
    def test_both_directions_at_all_six_notionals(self):
        with patch("socket.socket.connect", side_effect=AssertionError):
            report = commission.commission_checks()
        self.assertEqual(json.loads(release.run(self.d, ROOT/"examples/commission.py")), report)
        self.assertEqual(list(self.d.iterdir()), [])
        self.assertEqual(report["version"], RELEASE)
        self.assertFalse(report["live_terms_verified"])
        self.assertFalse(report["tax_included"])
        first, second = report["schedules"]
        self.assertEqual(first["effective_from"], "2025-10-01")
        self.assertIsNone(second["effective_from"])
        self.assertEqual(second["edition"], "S101-2026-01")
        for record, amounts, fees in (
                (first, ["1249.99", "1250.00", "1250.01"], ["1.000000", "1.000000", "1.000008"]),
                (second, ["999.99", "1000.00", "1000.01"], ["5.000000", "5.000000", "15.000000"])):
            self.assertEqual(record["consulted_on"], "2026-12-21")
            self.assertIsNone(record["effective_until"])
            self.assertEqual([x["notional"] for x in record["cases"]], amounts)
            for key in ("expected", "buy", "sell"):
                self.assertEqual([x[key] for x in record["cases"]], fees)
            guide = (ROOT/"docs/reuse.md").read_text(encoding="utf-8")
            self.assertIn(record["source"], guide)
        self.assertIn("S101", (SKILL/"references/FEES.md").read_text(encoding="utf-8"))

    def test_stale_source_or_wrong_side_fails_closed(self):
        row, ref = deepcopy(commission.find("equity", commission.SAXO))
        for key, wrong in (("consulted_on", "2024-01-01"), ("effective_from", None),
                           ("version", "changed"), ("effective_until", "2025-12-31")):
            with patch.object(commission, "find", return_value=(row, {**ref, key: wrong})), \
                    self.assertRaises(ValueError):
                commission.commission_checks()
        real_components = commission.Costs.components

        def wrong_sale(obj, price, qty, buy):
            if not buy and price == 1250.01:
                return {"commission": 1.0}
            return real_components(obj, price, qty, buy)

        with patch.object(commission.Costs, "components", wrong_sale), self.assertRaisesRegex(ValueError, "sell"):
            commission.commission_checks()
