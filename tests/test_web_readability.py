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
    def test_rebound_changes_with_the_selected_exit_and_clears_stale_results(self):
        html = build_demo.render()
        js, = re.findall(r"<script>(.*?)</script>", html, re.S)
        book = re.search(r"const book = (\{[^\n]+\});", js)[1]
        moves = re.findall(r'data-move="(-?\d+)"', html)
        node(build_demo.load("fees.js") + "\nconst book = " + book + ";\n" +
             "const presets = " + json.dumps(moves) + ";\n" + r"""
const assert = require("node:assert/strict");
const el = () => ({
    events: {}, dataset: {}, attrs: {}, hidden: false, value: "",
    setAttribute(k,v) {this.attrs[k] = v;}, removeAttribute(k) {delete this.attrs[k];},
    addEventListener(name, fn) {this.events[name] = fn;}
});
const nodes = new Map(), get = id => {
    if (!nodes.has(id)) nodes.set(id, el());
    return nodes.get(id);
};
const put = (id, value) => get(id).textContent = value;
const text = name => get("scenario-" + name).textContent.replace(/\s+/g, " ");
const moves = presets.map(move => Object.assign(el(), {dataset: {move}}));
const exitField = get("scenario-price"), recovery = {discard() {}};
const location = {hash:"#scenario"};
put("terms", "review terms");
const here = {}, plans = {"SAXO-BE": "Saxo", BOLERO: "Bolero"};
let move = -5, purchase;
function buy(id, quantity, value) {
    const row = book.rows.find(r => r.id === id);
    purchase = {row, entry: checkFees(row, quantity, value)};
}
function enter(value) {exitField.value = value; exitField.events.input();}
""" + js[js.index("    const number = new Intl.NumberFormat"):js.index("    const here =")] +
             js[js.index("    function showRebound("):js.index("    function challenge()")] +
             js[js.index('    get("scenario").addEventListener("toggle"'):js.index('    get("reset").addEventListener("click"')] + r"""
buy(book.example, "10", "50");
get("scenario").open = true;
moves.find(b => b.dataset.move === "-20").events.click();
assert.equal(text("net"), "−104,00 €");
assert.equal(exitField.value, "40,00");
assert.equal(get("language").attrs.href, "./lab-en.html#rebound");
assert.equal(get("replay-scenario").hidden, false);
assert.equal(text("terms"), "review terms");
put("warning", "recheck tariff");
get("warning").hidden = false; scenarioLinks();
assert.equal(text("terms"), "review terms recheck tariff");
get("warning").hidden = true; scenarioLinks();
assert.equal(text("terms"), "review terms");
assert.match(text("rebound"), /\+26,00 %/);
assert.match(text("rise"), /40,00 € à 50,40 € par action.*\+104,00 € pour 10 actions/);
assert.match(text("check"), /\+25,00 % ramène à la valeur d’achat, soit −4,00 € net/);
assert.match(text("check"), /50,39 €.*−0,10 €.*0,00 €.*sans rachat/);
const expected = text("rise");
enter("40,00"); assert.equal(text("rise"), expected);
enter("51");
assert.equal(text("net"), "+6,00 €");
assert.match(text("rebound"), /déjà couverte/);
assert.ok(get("scenario-rise").hidden && get("scenario-check").hidden);
enter("0");
assert.match(text("rebound"), /zéro/);
assert.equal(text("sell"), "Aucune revente");
location.hash = "#defi"; scenarioLinks();
assert.equal(get("language").attrs.href, "./lab-en.html#trade");
assert.equal(get("replay-scenario").hidden, true);
location.hash = "#scenario"; scenarioLinks();
assert.equal(get("language").attrs.href, "./lab-en.html#rebound");
enter("0.001");
assert.ok(get("scenario-result").hidden && !get("scenario-error").hidden);
for (const key of ["rebound", "rise", "check", "net"]) assert.equal(text(key), "");
buy("BOLERO-DE", null, "990");
enter("1000,01");
assert.match(text("rise"), /1 010,00 € au total.*\+9,99 €/);
assert.doesNotMatch(text("check"), /ramène/);
assert.match(text("check"), /1 009,99 €.*−0,01 €/);
buy(book.example, "1", "49.99");
moves.find(b => b.dataset.move === "-20").events.click();
assert.match(text("rounding"), /39,992 €.*39,99 €/);
assert.match(text("rise"), /39,99 € à 53,99 €/);
buy(book.example, "10000", "0.02");
moves.find(b => b.dataset.move === "-20").events.click();
assert.match(text("rounding"), /Variation effective −50,00 %/);
assert.match(text("rebound"), /\+200,00 %/);
buy(book.example, "1", "998401278.97");
enter("999999999.99");
assert.match(text("rebound"), /Moins de 0,0001 %/);
assert.match(text("rise"), /1 000 000 000,00 € par action.*\+0,01 €/);
buy(book.example, "2", "500000000");
enter("400000000");
assert.match(text("rebound"), /limites du barème et du calcul/);
assert.ok(get("scenario-rise").hidden && get("scenario-check").hidden);
purchase = null; explore();
assert.ok(get("scenario").hidden && get("scenario-result").hidden);
assert.equal(get("language").attrs.href, "./lab-en.html#trade");
assert.ok(get("replay-scenario").hidden);
assert.equal(text("terms"), "");
assert.equal(text("rebound"), "");
""")

    def test_direct_scenario_link_uses_no_url_data_and_preserves_a_typed_price_on_return(self):
        js = build_demo.load("page.js")
        fragment = js[js.index("    function openScenario(fresh)"):js.index("    openScenario(true);")]
        node(r"""
const assert = require("node:assert/strict");
const location = {hash:"#scenario?price=9"};
let move = -5, runs = 0, target;
const panel = {open:false, hidden:false, scrollIntoView() {target="panel";}};
const answer = {scrollIntoView() {target="answer";}};
const get = id => id === "scenario" ? panel : answer;
const requestAnimationFrame = fn => fn();
function explore() {runs++;}
""" + fragment + r"""
openScenario(true);
assert.equal(runs, 0);
assert.equal(move, -5);
location.hash = "#scenario";
openScenario(true);
assert.ok(panel.open);
assert.equal(target, "panel");
assert.equal(move, -20);
move = null;
openScenario(false);
assert.equal(move, null);
panel.hidden = true;
openScenario(false);
assert.equal(target, "answer");
""")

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
        for path in ("web/layout.css", "web/navigation.js", "web/recovery.js"):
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

    def test_reset_restores_the_original_unit_and_recalculates_price_and_exit(self):
        html = build_demo.render()
        js, = re.findall(r"<script>(.*?)</script>", html, re.S)
        book = re.search(r"const book = (\{[^\n]+\});", js)[1]
        reset = js.index('    get("reset").addEventListener("click", () => {')
        node(build_demo.load("fees.js") + "\n" + build_demo.load("recovery.js") +
             "\nconst book = " + book + ";\n" + r"""
const assert = require("node:assert/strict");
const el = () => ({
    events: {}, value: "", hidden: true, open: false, focus() {this.focused = true;},
    replaceChildren(...items) {this.items = items;},
    setAttribute() {}, addEventListener(name, fn) {this.events[name] = fn;}
});
class Option { constructor(text, value) {this.value = value;} }
const nodes = new Map(), get = id => {
    if (!nodes.has(id)) nodes.set(id, el());
    return nodes.get(id);
};
const window = el(), rate = get("plan"), venue = get("market"), here = {};
const planCode = row => row.source + "/" + row.tier;
const example = book.rows.find(row => row.id === book.example);
const recovery = paperRecovery(get, ["undo-reset"]);
let byUnits = false, move = null, result;
function update() {
    recovery.discard();
    const row = book.rows.find(item => item.id === venue.value);
    result = checkFees(row, byUnits ? get("quantity").value : null,
        byUnits ? get("price").value : get("amount").value);
}
""" + js[js.index("    function markets("):js.index("    function showSource(")] +
             js[js.index("    function mode(units)"):js.index("    for (const [code, label]")] +
             js[reset:js.index('    get("units-mode").addEventListener', reset)] + r"""
get("quantity").value = "3"; get("price").value = "330,00";
get("amount").value = "990.00"; get("scenario-price").value = "1000,01";
get("scenario").open = true;
rate.value = "BOLERO/Standard"; markets("Germany");
update();
const before = result;
get("reset").events.click();
assert.ok(byUnits && result.quantity === 10 && !get("undo-reset").hidden);
get("reset").events.click();
get("undo-reset").events.click();
assert.ok(get("undo-reset").hidden && !byUnits && move === null);
assert.equal(get("scenario-price").value, "1000,01");
assert.ok(get("scenario").open && get("reset").focused);
assert.equal(rate.value, "BOLERO/Standard");
assert.equal(venue.value, "BOLERO-DE");
assert.deepEqual(result, before);
get("reset").events.click();
get("price").value = "64"; update();
get("undo-reset").events.click();
assert.equal(result.unit_price, 64);
assert.equal(result.quantity, 10);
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
const recovery = {discard() {}};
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
assert.match(get("later").textContent, /1\s010,00\s€ par action/);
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
assert.match(get("later").textContent, /1\s010,00\s€ au total/);
""")
