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

    def test_fixed_links_only_and_four_exercises_in_both_languages(self):
        home = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        for lang, (body, parser) in self.pages.items():
            for case in ("flows", "trade", "cadence", "audit"):
                self.assertIn('href="#' + case + '"', body)
                self.assertIn('id="fields-' + case + '"', body)
                self.assertIn('href="./lab.html#' + case + '"', home)
            save, = [a for a in parser.links if "download" in a]
            self.assertEqual(save["href"], "./" + build_lab.PAGES[lang])
            other, = [a for a in parser.links if "hreflang" in a]
            self.assertNotEqual(other["hreflang"], lang)
            self.assertEqual(other["href"], "./" + build_lab.PAGES[other["hreflang"]])
        self.assertIn('href="./lab-en.html#trade"', home)
