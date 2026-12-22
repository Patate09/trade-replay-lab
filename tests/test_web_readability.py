"""Read the actual self-contained documents. Exercise navigation without a browser dependency."""
import json
import os
import re
import subprocess
import unittest

from base import ROOT
import build_demo
import build_lab
import package
from test_fee_page import ResourceList


def pages():
    yield build_demo.render(), "later", 'id="input-title"'
    for lang in build_lab.PAGES:
        yield build_lab.render(lang), "threshold-warning", 'id="editor"'


def node(source):
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
    result = subprocess.run(["node", "--input-type=commonjs", "-"], cwd=ROOT, env=env,
                            input=source, encoding="utf-8", capture_output=True, timeout=30)
    if result.returncode:
        raise AssertionError(result.stderr[:1600])


class ReadingOrder(unittest.TestCase):
    def test_mobile_and_keyboard_order_delivers_the_warning_with_the_result(self):
        for html, warning, control in pages():
            start = html.index('id="answer"')
            end = html.index("</section>", start)
            summary = html[start:end]
            self.assertLess(end, html.index(control))
            self.assertIn('tabindex="-1"', summary)
            self.assertIn('role="status"', summary)
            self.assertIn('id="' + warning + '" class="warning" hidden', summary)
            self.assertIn('id="jump-answer" class="jump" href="#answer"', html)
            self.assertIn('aria-labelledby="out-title"', summary)
            if warning == "later":
                self.assertIn('class="table-wrap" tabindex="0" role="region"', html)
                self.assertIn('id="flat"', summary)
                self.assertIn('id="verdict"', summary)
            else:
                self.assertIn('<div id="picture"></div>', summary)
                self.assertIn('gauge.setAttribute("aria-hidden", "true")', html)
                self.assertIn('id="trade-alert" role="alert" hidden', html)

    def test_shared_local_styles_only_move_controls_with_explicit_motion_support(self):
        files = package.contents()
        for path in ("web/layout.css", "web/navigation.js"):
            self.assertIn(path, files)
        common = build_demo.load("layout.css")
        for html, _, _ in pages():
            css, = re.findall(r"<style>(.*?)</style>", html, re.S)
            self.assertIn(common, css)
            self.assertNotRegex(css, r"(?i)text-transform:\s*uppercase|text-shadow:|gradient\(|@import")
            self.assertNotIn('class="rings"', html)
            self.assertIn(":focus-visible", css)
            motion = "@media screen and (prefers-reduced-motion: no-preference)"
            self.assertIn(motion, css)
            permitted = css.split(motion)[1].split("\n}\n", 1)[0]
            self.assertIn("transition: transform", permitted)
            self.assertIn("details[open]", permitted)
            self.assertNotRegex(css.replace(permitted, ""), r"animation:|transition:|@keyframes")
            self.assertNotRegex(permitted, r"#number|#answer|#flat")

    def test_menu_works_by_keyboard_and_does_not_replace_links_or_intercept_modified_clicks(self):
        script = build_demo.load("navigation.js")
        for html, _, _ in pages():
            self.assertIn(script, html)
            parser = ResourceList()
            parser.feed(html)
            self.assertIn('aria-controls="switcher" hidden', html)
            nav = html.split("<nav ", 1)[1].split("</nav>", 1)[0]
            choices = re.findall(r'<a [^>]+>([^<]+)</a>', nav)
            self.assertEqual(len(choices), 6)
            self.assertEqual(sum(a.get("href", "").startswith("./") for a in parser.links
                                 if "download" in a), 1)
            node("const choices = " + json.dumps(choices) + ";\n" + r"""
const assert = require("node:assert/strict");
class Control {
    constructor() {this.handlers = {}; this.attrs = {}; this.focused = false;}
    setAttribute(k,v) {this.attrs[k] = v;}
    getAttribute(k) {return this.attrs[k];}
    addEventListener(k,f) {this.handlers[k] = f;}
    focus() {this.focused = true;}
}
const window = new Control(), picker = new Control(), selection = new Control(), switcher = new Control();
const document = {getElementById: id => ({picker, selection, switcher})[id]};
let current = choices[0];
switcher.querySelector = q => q === 'a[aria-current]' && current ? {textContent: current} : null;
const expanded = () => picker.attrs['aria-expanded'];
""" + script + r"""
assert.equal(expanded(), "false");
for (const label of choices) {
    picker.handlers.click();
    assert.equal(expanded(), "true");
    const link = {target: {closest: () => true}, button: 0};
    for (const key of ["ctrlKey", "altKey", "metaKey", "shiftKey", "defaultPrevented"]) {
        switcher.handlers.click({...link, [key]: true});
        assert.equal(expanded(), "true");
    }
    switcher.handlers.keydown({key: "Escape"});
    assert.equal(expanded(), "false");
    assert.equal(picker.focused, true);
    picker.focused = false;
    picker.handlers.click();
    switcher.handlers.click(link);
    assert.equal(picker.focused, true);
    assert.equal(expanded(), "false");
    current = label;
    window.handlers.hashchange();
    assert.equal(selection.textContent, label);
}
switcher.hidden = true;
window.handlers.hashchange();
assert.equal(picker.hidden, true);
assert.equal(selection.textContent, "");
switcher.hidden = false;
window.handlers.hashchange();
assert.equal(picker.hidden, false);
""")

    def test_home_controller_clears_a_previous_tariff_cliff_even_on_error(self):
        # Use the generated fee book, calculation and real view transitions.
        html = build_demo.render()
        js, = re.findall(r"<script>(.*?)</script>", html, re.S)
        book = re.search(r"const book = (\{[^\n]+\});", js)[1]
        node(build_demo.load("fees.js") + "\nconst book = " + book + ";\n" + r"""
const assert = require("node:assert/strict");
const elements = new Map(), get = id => {
    if (!elements.has(id)) elements.set(id, {
        classList: {toggle() {}}, removeAttribute(){}, setAttribute(){},
        replaceChildren(...items) {this.textContent = items.map(s => s.textContent ?? s).join("")}
    });
    return elements.get(id);
};
const put = (id, value) => get(id).textContent = value;
const document = {createElement: () => ({})};
const venue = {value: "BOLERO-DE"}, rate = {value: "BOLERO"};
const planCode = item => item.source;
const samples = [], here = {}, plans = {BOLERO:"Bolero"};
let purchase, byUnits = true;
function showSource() {}
function quiz() {}
function table() {}
function explore() {}
""" + js[js.index("    const number = new Intl.NumberFormat"):js.index("    const here =")] +
             js[js.index("    function render(r, row)"):js.index("    function mode(units)")] + r"""
get("quantity").value = "1";
get("price").value = "990";
update();
assert.equal(get("later").hidden, false);
assert.match(get("later").textContent, /−9,99/);
assert.match(get("verdict").textContent, /1\s000,00/);
get("price").value = "";
update();
assert.equal(purchase, null);
assert.equal(get("later").hidden, true);
assert.equal(get("later").textContent, "");
assert.equal(get("out-title").textContent, "Calcul suspendu");
get("price").value = "990.01";
update();
assert.equal(get("later").hidden, true);
assert.equal(get("later").textContent, "");
assert.match(get("verdict").textContent, /1\s010,01/);
byUnits = false;
get("amount").value = "990";
update();
assert.match(get("verdict").textContent, /total/);
assert.match(get("later").textContent, /−9,99/);
""")
