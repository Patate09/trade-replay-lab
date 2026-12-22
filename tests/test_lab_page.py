"""Verify the shipped standalone pages, as distinct from the numerical engines."""
import json
import os
import re
import subprocess
import unittest

from base import ROOT
import build_lab
import package
from common import VERSION
from test_fee_page import ResourceList


class WorkshopPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {}
        for lang, name in build_lab.PAGES.items():
            body = (ROOT / "docs" / name).read_text(encoding="utf-8")
            parser = ResourceList()
            parser.feed(body)
            cls.pages[lang] = body, parser

    def test_exact_rebuild_from_source_in_the_lab_distribution(self):
        contents = package.contents()
        for name in ("web/lab.html", "web/lab.js", "web/lab.css", "web/fees.js", "web/charges.js",
                     "web/insights.js", "tools/build_lab.py", "docs/lab.html", "docs/lab-en.html"):
            self.assertIn(name, contents)
        for lang, (body, parser) in self.pages.items():
            self.assertEqual(body, build_lab.render(lang))
            self.assertIn(f'<html lang="{lang}">', body)
            self.assertIn("Trade Replay Lab · " + VERSION, body)
            self.assertIn("Sans conseil financier" if lang == "fr" else "No financial advice", body)
            self.assertNotIn("@@", body)
            self.assertNotIn("/*DATA*/", body)
            self.assertEqual(len(parser.identifiers), len(set(parser.identifiers)))
            self.assertIn("<noscript>", body)
            self.assertIn("−70 €" if lang == "fr" else "−€70", body)
            data = json.loads(re.search(r"const book = (\{[^\n]+\});", body)[1])
            self.assertEqual(data, build_lab.config())
            self.assertEqual(len(data["rows"]), 49)
            self.assertEqual(data["audit"], [["2.0", "4.0"], ["10.0", "4.0"], ["-10.0", "4.0"], ["4.0", "4.0"]])
            self.assertEqual(len(data["currencies"]), 17)
        with self.assertRaises(ValueError):
            build_lab.render("missing")

    def test_network_resources_forms_and_client_storage_are_absent(self):
        for body, parser in self.pages.values():
            self.assertEqual(parser.remote, [])
            self.assertNotRegex(body, r"\b(fetch|sendBeacon|XMLHttpRequest|WebSocket|EventSource|localStorage|"
                                      r"sessionStorage|indexedDB|document\.cookie|innerHTML|eval|postMessage|"
                                      r"URLSearchParams|clipboard|location\.search)\b")
            for tag, attrs in parser.inputs:
                self.assertEqual(attrs.get("autocomplete"), "off")
                self.assertNotIn("name", attrs)
                if tag == "input":
                    self.assertIn(attrs["type"], ("text", "checkbox"))
            for link in parser.links:
                if link.get("target") == "_blank":
                    self.assertIn("noreferrer", link["rel"].split())
            self.assertIn('input.autocomplete = "off"', body)
            self.assertIn('Object.hasOwn(lessons, name) ? name : "flows"', body)
            self.assertIn('+ page + "#" + active', body)
            self.assertNotIn('id="tob" type="checkbox" checked', body)
            self.assertIn('aria-describedby="tob-scope"', body)

    def test_single_embedded_script_and_stylesheet_match_csp(self):
        for body, parser in self.pages.values():
            policy = parser.policy.split("; ")
            for rule in ("default-src 'none'", "connect-src 'none'", "form-action 'none'",
                         "object-src 'none'", "base-uri 'none'"):
                self.assertIn(rule, policy)
            for tag in ("style", "script"):
                block, = re.findall(f"<{tag}>(.*?)</{tag}>", body, re.S)
                self.assertIn(f"{tag}-src '{build_lab.csp_hash(block)}'", policy)
            env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
            subprocess.run(["node", "--check"], cwd=ROOT, input=block, env=env, encoding="utf-8",
                           capture_output=True, timeout=30, check=True)

    def test_fixed_links_only_and_five_exercises_in_both_languages(self):
        home = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        for lang, (body, parser) in self.pages.items():
            for case in ("flows", "trade", "cadence", "audit", "shock"):
                self.assertIn('href="#' + case + '"', body)
                self.assertIn('id="fields-' + case + '"', body)
                self.assertIn('href="./lab.html#' + case + '"', home)
            save, = [a for a in parser.links if "download" in a]
            self.assertEqual(save["href"], "./" + build_lab.PAGES[lang])
            other, = [a for a in parser.links if "hreflang" in a]
            self.assertNotEqual(other["hreflang"], lang)
            self.assertEqual(other["href"], "./" + build_lab.PAGES[other["hreflang"]])
        self.assertIn('href="./lab-en.html#trade"', home)

    def test_rebound_is_a_fixed_keyboard_accessible_exercise_with_a_clean_link(self):
        for lang, (body, parser) in self.pages.items():
            with self.subTest(lang=lang):
                self.assertIn("#rebound", [link["href"] for link in parser.links])
                article = body.split('<article id="rebound-exercise"', 1)[1].split("</article>", 1)[0]
                self.assertIn('aria-labelledby="rebound-title"', article.split(">", 1)[0])
                self.assertRegex(article, r'<h1 [^>]*id="rebound-title"[^>]*tabindex="-1"')
                self.assertRegex(article, r'<[^>]+id="rebound-error"[^>]*role="alert"[^>]*hidden')
                self.assertIn('role="status"', article)
                self.assertIn('aria-atomic="true"', article)
                self.assertIn('role="group"', article)
                for key, pressed in (("ten", "true"), ("two", "false")):
                    button = re.search(r'<button [^>]*id="rebound-' + key + r'"[^>]*>', article)[0]
                    self.assertIn('type="button"', button)
                    self.assertIn(f'aria-pressed="{pressed}"', button)
                    self.assertNotRegex(button, r'disabled|tabindex="-1"')
                lesson = ResourceList()
                lesson.feed(article)
                self.assertFalse(lesson.inputs)
                self.assertIn("print-rebound", lesson.identifiers)
                self.assertIn("rebound-review", lesson.identifiers)
                self.assertIn("@media screen { #rebound-exercise .rebound-print { display: none } }", body)
                links = [a["href"] for a in lesson.links]
                self.assertIn("#trade", links)
                self.assertIn("https://patate09.github.io/trade-replay-lab/" + build_lab.PAGES[lang] + "#rebound", links)
                self.assertFalse(any("?" in url for url in links))
                self.assertIn("conseil financier" if lang == "fr" else "financial advice", article)
                self.assertIn("sans rachat" if lang == "fr" else "No buyback", article)
                command = "bilan --demo rebond" if lang == "fr" else "brief --demo rebound"
                self.assertIn("python -B replay.py " + command, article)
                # The public exercise can only use its two fixed choices and the embedded fee engine.
                block = body.split("const reboundButtons =", 1)[1].split("const prompts =", 1)[0]
                self.assertIn("function illustrateRebound(count)", block)
                self.assertIn("checkRebound(", block)
                self.assertNotRegex(block, r"\bvalue\s*\(|get\([^)]+\)\.value|\blocation\b|readInput|clipboard")
                style = body.split("<style>", 1)[1].split("</style>", 1)[0]
                height = re.search(r"#rebound-exercise \.cent-controls button\s*\{[^}]*min-height:\s*([\d.]+)rem",
                                   style)
                self.assertIsNotNone(height)
                self.assertGreaterEqual(float(height[1]), 2.75)
                self.assertRegex(style, r"@media screen and \(max-width: \d+px\)\s*\{\s*"
                                        r"\.rebound-balance\s*\{\s*grid-template-columns: 1fr;")

    def test_self_contained_downloads_keep_local_links_and_mit_notice(self):
        names = {"index.html", *build_lab.PAGES.values()}
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8").strip()
        for name in sorted(names):
            with self.subTest(page=name):
                body = (ROOT / "docs" / name).read_text(encoding="utf-8")
                parsed = ResourceList()
                parsed.feed(body)
                download, = [a for a in parsed.links if "download" in a]
                self.assertEqual(download["download"], name)
                self.assertEqual(download["href"], "./" + name)
                self.assertTrue(license_text in body, name)
                self.assertIn('id="offline-hint"', body)
                self.assertIn('location.protocol === "file:"', body)
                for a in parsed.links:
                    if a.get("href", "").startswith("./"):
                        self.assertIn(a["href"][2:].split("#")[0], names)

    def test_local_focus_shortcuts_keep_the_selected_exercise(self):
        # Exercise the actual focus handlers in each generated file. Changing the
        # hash to #answer used to lose the selected case on reload or copy.
        for lang, (body, parser) in self.pages.items():
            for control in ("skip-question", "jump-answer"):
                self.assertIn(control, parser.identifiers)
            script, = re.findall(r"<script>(.*?)</script>", body, re.S)
            start = script.index("function bindJump(")
            end = script.index('window.addEventListener("hashchange"', start)
            cases = sorted({a["href"] for a in parser.links if a["href"].startswith("#")
                            and "fields-" + a["href"][1:] in parser.identifiers})
            self.assertEqual(len(cases), 5)
            js = r"""
const assert = require("node:assert/strict");
const visits = [], clicks = {}, window = { location: {} };
const get = id => ({
    hidden: id === "worksheet",
    addEventListener(type, cb) { assert.equal(type, "click"); clicks[id] = cb; },
    focus() { visits.push("focus " + id); },
    scrollIntoView() { visits.push("scroll " + id); }
});
""" + script[start:end] + """
for (const name of """ + json.dumps(cases) + """) {
    window.location.hash = name;
    for (const [control, dest] of [["skip-question", "question"], ["jump-answer", "answer"]]) {
        visits.length = 0;
        clicks[control]({ preventDefault() { visits.push("prevent"); } });
        assert.deepEqual(visits, ["prevent", "focus " + dest, "scroll " + dest]);
        assert.equal(window.location.hash, name);
    }
}
"""
            env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
            with self.subTest(lang=lang):
                proc = subprocess.run(["node", "-"], cwd=ROOT, input=js, env=env, encoding="utf-8",
                                      capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr[:400])

    def test_portfolio_uses_the_same_fictional_cash_positions_and_basis_as_the_skill(self):
        from paper_shock import DEMO, calculate_shock
        ref = calculate_shock(DEMO)
        for lang, (body, parser) in self.pages.items():
            with self.subTest(lang=lang):
                self.assertTrue('href="#shock"' in body)
                self.assertIn('id="fields-shock"', body)
                self.assertIn('id="shock-base"', body)
                self.assertIn('value="liquidation"', body)
                self.assertIn('value="displayed"', body)
                self.assertIn('function checkShock(', body)
                self.assertIn('const r = checkShock(row, inputs)', body)
                data = json.loads(re.search(r"const book = (\{[^\n]+\});", body)[1])
                self.assertEqual(data["example"], DEMO["tariff"])
                self.assertEqual(data["holdings"], [[str(p["quantity"]), p["current"], p["shocked"]]
                                                    for p in DEMO["positions"]])
                values = {a["id"]: a.get("value") for _, a in parser.inputs}
                self.assertEqual(float(values["free-cash"]), ref["cash"])
                self.assertEqual(float(values["shock-cap"]), ref["limit"]["loss_limit"])
                self.assertIn("SHOCK.md", body)
                self.assertNotIn("window.location.hash =", body)

    def test_printable_challenges_are_fixed_and_exclude_answers_and_inputs(self):
        for lang, (body, parser) in self.pages.items():
            with self.subTest(lang=lang):
                self.assertIn("worksheet", parser.identifiers)
                self.assertIn('href="#worksheet"', body)
                article = body.split('<article id="worksheet"', 1)[1].split("</article>", 1)[0]
                sheet = article.split('<div class="sheet">', 1)[1]
                sheet = sheet.replace("\u00a0", " ")
                self.assertEqual(sheet.count("<section>"), 3)
                self.assertEqual(sheet.count("<td></td>"), 8)
                for fragment in ("2026", "Saxo", "Bronze", "MIT", "30", "500", "700", "20%",
                                 build_lab.PAGES[lang] + "#worksheet"):
                    self.assertIn(fragment, sheet.replace(" %", "%"))
                for fragment in ("<input", "<select", "<script", "699,60", "699.60", "704", "−70", "−€70",
                                 "−10", "−€10", "3 296", "3,296", "#answer", "classroom.md"):
                    self.assertNotIn(fragment, sheet)
                self.assertIn('name === "worksheet"', body)
                self.assertIn('get("workshop").hidden = sheet', body)
                self.assertIn('get("print-sheet").addEventListener("click", () => window.print())', body)
                self.assertIn(".lesson-mode header, .lesson-mode footer, .worksheet-tools { display: none }", body)
                self.assertIn("0,08 %" if lang == "fr" else "0.08%", sheet)

    def test_examples_are_reproducible_without_copying_any_form_input(self):
        for lang, (body, parser) in self.pages.items():
            self.assertIn("skill-question", parser.identifiers)
            anchor = "#codex-en-français" if lang == "fr" else "#codex"
            self.assertIn("verificateur-frais/docs/install.md" + anchor, body)
            block = body[body.index("const prompts = {"):body.index("function navigate()")]
            for term in ("value(", ".value", "location.", "window.", "readInput", "href", "clipboard"):
                self.assertNotIn(term, block)
            self.assertIn('"$trade-replay " + question', block)
            self.assertIn('"python -B replay.py " + command + " --demo"', block)
            self.assertIn("examplePrompt(active)", body)
            for pair in (("apports", "flows"), ("tob", "belgian-tax"), ("rythme", "cadence"),
                         ("robustesse", "robustness"), ("choc", "shock")):
                self.assertIn('t("%s", "%s")' % pair, block)
            self.assertIn("699,60 €", block)
            self.assertIn("€699.60", block)
