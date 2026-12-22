"""The offline copy must be reproducible, self-contained and use the live CLI's fee rows."""
import base64
import hashlib
import json
import re
from html.parser import HTMLParser
from unittest import TestCase

from base import ROOT, SKILL
import build_demo
import package
from fee_question import EXAMPLE, read_question
from before_buy import calculate


class ResourceList(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.remote, self.inputs, self.identifiers = [], [], [], []
        self.policy = None

    def handle_starttag(self, tag, attrs):
        info = dict(attrs)
        if "id" in info:
            self.identifiers.append(info["id"])
        if tag in {"form", "iframe", "embed", "object", "base", "video", "audio"}:
            self.remote.append(tag)
        if tag in {"input", "select"}:
            self.inputs.append((tag, info))
        if tag == "a":
            self.links.append(info)
        elif "href" in info and not info["href"].startswith("data:"):
            self.remote.append(tag)
        if any(name.startswith("on") or name in {"src", "srcset", "ping", "action", "formaction", "style"}
               for name in info):
            self.remote.append(tag)
        if tag == "meta" and info.get("http-equiv", "").casefold() == "content-security-policy":
            self.policy = info["content"]


class FeePage(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        cls.parser = ResourceList()
        cls.parser.feed(cls.html)

    def test_exact_standalone_file_can_be_rebuilt_from_lab_zip(self):
        self.assertEqual(self.html, build_demo.render())
        files = package.contents()
        for filename in ("web/template.html", "web/fees.js", "web/style.css", "web/page.js", "tools/build_demo.py",
                         "docs/.nojekyll", "docs/index.html"):
            self.assertIn(filename, files)
        self.assertNotIn("PRET_A_PUBLIER.md", files)
        self.assertNotIn("@@SCRIPT@@", self.html)
        self.assertNotIn("/*DATA*/", self.html)
        self.assertEqual(len(set(self.parser.identifiers)), len(self.parser.identifiers))

    def test_included_rates_and_sources_match_the_book_and_are_dated(self):
        book = json.loads((SKILL / "assets/fee-book.json").read_text(encoding="utf-8"))
        embedded = json.loads(re.search(r"const book = (\{[^\n]+\});", self.html)[1])
        self.assertEqual(embedded, build_demo.data())
        self.assertEqual(len(embedded["rows"]), 49)
        self.assertEqual(embedded["example"], read_question(EXAMPLE["fr"]).tariff)
        for row in embedded["rows"]:
            expected = next(r for r in book["equity"] if r["id"] == row["id"])
            self.assertEqual(row, expected)
            self.assertEqual(row["quote"], "EUR")
            source = embedded["sources"][row["source"]]
            ref = book["sources"][row["source"]]
            self.assertEqual(source["url"], ref["url"])
            self.assertTrue(source["url"].startswith("https://"))
            self.assertEqual(source["edition"], ref["version"])
            self.assertEqual(source["consulted_on"], ref["consulted_on"])
            self.assertEqual(source["dated"], ref["effective_from"] or "2026-01")
            self.assertEqual(source["review_due"], ref["next_review"])

    def test_resource_policy_only_allows_the_two_exact_embedded_blocks(self):
        policy = self.parser.policy.split("; ")
        for rule in ("default-src 'none'", "connect-src 'none'", "form-action 'none'",
                     "object-src 'none'", "base-uri 'none'"):
            self.assertIn(rule, policy)
        for block in ("script", "style"):
            content, = re.findall(f"<{block}>(.*?)</{block}>", self.html, re.S)
            checksum = base64.b64encode(hashlib.sha256(content.encode("utf-8")).digest()).decode("ascii")
            self.assertIn(f"{block}-src 'sha256-{checksum}'", policy)
        self.assertEqual(self.parser.remote, [])
        self.assertNotRegex(self.html, r"\b(fetch|sendBeacon|XMLHttpRequest|WebSocket|EventSource|localStorage|"
                                       r"sessionStorage|indexedDB|document\.cookie|innerHTML|eval|postMessage)\b")
        for tag, attrs in self.parser.inputs:
            if tag == "input":
                self.assertEqual(attrs.get("type"), "text")
                self.assertIn(attrs["inputmode"], ("decimal", "numeric"))
                self.assertEqual(attrs.get("autocomplete"), "off")
            self.assertNotIn("name", attrs)
        download, = [a for a in self.parser.links if "download" in a]
        self.assertEqual(download["href"], "./index.html")
        for link in self.parser.links:
            if link.get("target") == "_blank":
                self.assertIn("noreferrer", link["rel"].split())

    def test_visible_example_limitations_and_non_script_fallback(self):
        result = calculate(read_question(EXAMPLE["fr"]))
        self.assertEqual((result["debit"], result["unchanged_credit"], result["break_even_price"]), (502, 498, 50.4))
        fallback = self.html.split("<noscript>")[1].split("</noscript>")[0]
        for fragment in ("502 €", "498 €", "50,40 €", "+0,80 %", "01/10/2025", "21/12/2026", "sans revente"):
            self.assertIn(fragment, fallback)
        for fragment in ("Expérimental", "Aucun conseil financier", "Aucun ordre réel", "Taxes et autres frais exclus",
                         "courtage", "Fiscalité", "Ai-je bien compris", "Garder hors ligne"):
            self.assertIn(fragment.casefold(), self.html.casefold())
        for doc in ("README.fr.md", "README.md", "docs/install.md"):
            self.assertIn("https://patate09.github.io/trade-replay-lab/", (ROOT/doc).read_text(encoding="utf-8"))

    def test_resale_controls_are_optional_local_and_separate_from_the_fixed_challenge(self):
        body = self.html.split('<details id="scenario">', 1)[1].split("</details>", 1)[0]
        self.assertIn("<summary>Et si le cours bouge ?</summary>", body)
        self.assertEqual(re.findall(r'<button type="button" data-move="(-?\d+)"', body), ["-20", "-5", "0", "1", "5"])
        self.assertNotRegex(body, r"href=|<form\b")
        field, = [attrs for _, attrs in self.parser.inputs if attrs.get("id") == "scenario-price"]
        self.assertEqual((field["inputmode"], field["aria-describedby"]), ("decimal", "scenario-help"))
        for label in ("0 %", "0 €", "ni revente ni récupération", "Variation brute", "Courtage à l’achat",
                      "Courtage à la revente", "Résultat net", 'role="status"', 'id="scenario-result" hidden'):
            self.assertIn(label, body)
        self.assertLess(body.index('id="scenario-net"'), body.index('id="scenario-gross"'))
        self.assertLess(body.index('id="scenario-net"'), body.index('id="scenario-rebound"'))
        self.assertIn('id="scenario-rise" hidden', body)
        self.assertIn('id="scenario-check" class="note" hidden', body)
        self.assertLess(body.index('id="scenario-net"'), body.index('id="scenario-help"'))
        self.assertLess(self.html.index('<details id="scenario">'), self.html.index('id="defi"'))

    def test_only_the_fixed_original_exercise_is_reused_or_translated(self):
        block = self.html.split('<section id="replay-scenario"', 1)[1].split('</section>', 1)[0]
        self.assertIn("aucune de vos saisies", block)
        self.assertIn("$trade-replay", block)
        self.assertIn("python -B replay.py bilan --demo rebond", block)
        self.assertEqual(re.findall(r'href="([^"]+)"', block), [
            "./lab.html#rebound", "./lab-en.html#rebound",
            "https://github.com/Patate09/trade-replay-lab/blob/verificateur-frais/docs/install.md#codex-en-français",
        ])
        self.assertNotRegex(block, r"<form|<input|<textarea")
        links = self.html.split("function scenarioLinks()", 1)[1].split("function explore()", 1)[0]
        self.assertNotRegex(links, r"\.value|JSON|[?&]price|encodeURI|location\.(?:search|href)")
        self.assertIn('visible ? "./lab-en.html#rebound" : "./lab-en.html#trade"', links)

    def test_fixed_challenge_has_a_data_free_link_and_hides_the_solution(self):
        challenge = self.html.split('id="defi"', 1)[1].split("</section>", 1)[0]
        self.assertIn("Le cours monte de 1 %. Est-ce que je gagne ?", challenge)
        self.assertIn("indépendant de vos saisies", challenge)
        self.assertEqual(re.findall(r'href="([^"]+)"', challenge), ["#defi"])
        self.assertNotRegex(challenge, r"<(?:input|select|form)\b")
        before, after = challenge.split('<div id="defi-result" hidden>')
        self.assertEqual(re.findall(r'<button type="button" data-answer="(\w+)"', before),
                         ["gain", "even", "loss"])
        self.assertIn('aria-labelledby="defi-title"', before)
        self.assertIn('id="defi-feedback" tabindex="-1"', after)
        self.assertIn("Refaire l’essai", after)
        self.assertNotRegex(self.html, r"\b(?:clipboard|share|sendBeacon)\b")
