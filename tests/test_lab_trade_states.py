"""Exercise the real workshop input and reset listeners without a browser or packages."""
import json
import os
import re
import subprocess
import unittest
from unittest.mock import patch

from base import ROOT
import build_lab
from test_fee_page import ResourceList


# Only the DOM operations used by the controller. The field defaults, handlers,
# language, fee catalogue and calculation engines all come from the page itself.
DOM = r"""
const assert = require("node:assert/strict");
class Element {
    constructor(attrs = {}) {
        this.attrs = {...attrs};
        this.id = attrs.id;
        this.type = attrs.type;
        this.value = this.defaultValue = attrs.value ?? "";
        this.checked = this.defaultChecked = "checked" in attrs;
        this.children = [];
        this.listeners = {};
        this.classList = {
            add: name => this[name] = true, remove: name => this[name] = false,
            toggle: (name, state) => this[name] = state
        };
    }
    set textContent(text) { this.text = String(text); this.children = []; }
    get textContent() { return (this.text ?? "") + this.children.map(n => n.textContent ?? n).join(" "); }
    setAttribute(name, val) { this.attrs[name] = String(val); }
    getAttribute(name) { return this.attrs[name] ?? null; }
    removeAttribute(name) { delete this.attrs[name]; }
    addEventListener(name, handler) { this.listeners[name] = handler; }
    append(...items) {
        this.children.push(...items);
        for (const item of items) if (item instanceof Element) item.parent = this;
    }
    get lastElementChild() {return this.children.at(-1);}
    focus() {this.focused = true;}
    remove() {this.parent.children.splice(this.parent.children.indexOf(this), 1);}
    add(item) { this.append(item); }
    replaceChildren(...items) { this.text = ""; this.children = items; }
    insertRow() { const row = new Element(); this.append(row); return row; }
    createTHead() { return this.insertRow(); }
    createTBody() { return this.insertRow(); }
}
class Option { constructor(text, value) { this.textContent = text; this.value = value; } }
const nodes = Object.fromEntries(page.ids.map(id => [id, new Element(page.controls[id] ?? {id})]));
const field = id => { assert.ok(nodes[id], "Missing #" + id); return nodes[id]; };
const location = {hash:"#trade", protocol:"file:"};
const window = new Element();
window.location = location;
const document = { documentElement: {lang: page.lang}, body: new Element(),
    getElementById: field, createElement: () => new Element() };
field("switcher").children = page.cases.map(hash => Object.assign(new Element(), {hash}));
for (const [view, fixed] of [["trade", page.trade], ["shock", ["free-cash", "shock-cap", "shock-base"]],
                            ["audit", ["audit-currency", "cut", "extra"]]]) {
    field("fields-" + view).querySelectorAll = tag => {
        if (tag === "details") return [];
        const rows = view === "trade" ? [] : field(view === "shock" ? "holdings" : "closes").children;
        const inputs = [...fixed.map(field), ...rows.flatMap(row => row.children.slice(1))];
        return tag === "input" ? inputs.filter(item => item.type) : inputs;
    };
}
"""

STATES = r"""
const fr = page.lang === "fr";
const text = id => field(id).textContent.replace(/\s+/g, " ");
const money = x => fr ? x.replace(".", ",") + " €" : "€" + x;
const entered = (id, value) => {
    const target = field(id);
    if (target.type === "checkbox") target.checked = value;
    else target.value = value;
    field("editor").listeners.input({target});
};
const reset = () => field("reset").listeners.click();
const marked = (...ids) => {
    for (const id of ["schedule", ...page.trade]) {
        const bad = ids.includes(id);
        assert.equal(field(id).getAttribute("aria-invalid"), bad ? "true" : null, id);
        const original = page.controls[id]["aria-describedby"];
        const expected = [original, bad && "trade-alert"].filter(Boolean).join(" ");
        assert.equal(field(id).getAttribute("aria-describedby"), expected || null, id);
    }
    assert.equal(field("trade-alert").hidden, !ids.length);
    assert.equal(!!text("trade-alert"), !!ids.length);
};
function valid(threshold, flat) {
    assert.equal(field("workshop").incomplete, false);
    assert.equal(text("number"), money(threshold));
    assert.ok(text("conclusion").includes("−" + money(flat)), text("conclusion"));
    for (const id of ["detail", "ledger"]) {
        assert.equal(field(id).hidden, false);
        assert.ok(text(id).length > 0);
    }
}
function stopped() {
    assert.equal(field("workshop").incomplete, true);
    for (const id of ["number", "picture", "detail", "ledger", "threshold-warning"]) assert.equal(text(id), "");
    for (const id of ["detail", "ledger", "threshold-warning"]) assert.equal(field(id).hidden, true);
    assert.equal(text("trade-alert"), text("conclusion"));
}
function paused() {
    assert.match(text("conclusion"), fr ? /suspendu/ : /paused/);
    assert.doesNotMatch(text("ledger"), /Manque |Shortfall |Aucun dépassement|No excess|Perte tolérée|Loss limit/);
}
const rate = fr ? "seuil de réussite" : "break-even win rate";
const scenario = present => {
    assert.equal(text("picture").includes("Gap") || text("picture").includes("gap"), present);
    assert.equal(text("detail").includes(rate), present);
};
valid("50.40", "4.00"); marked(); scenario(true);
for (const price of ["51.00", "48.00", "45.00"]) assert.ok(text("picture").includes(money(price)));
entered("funds", "1000"); entered("cap", "100");
assert.match(text("ledger"), /Aucun dépassement|No excess/);
entered("price", "60");
valid("60.40", "4.00"); marked("target"); paused(); scenario(false);
entered("target", "61");
valid("60.40", "4.00"); marked(); scenario(true);
entered("stop", ""); entered("gap", "0");
marked("stop", "gap"); paused(); scenario(false);
entered("stop", "48"); entered("gap", "48");
marked("gap");
entered("risk", false);
valid("60.40", "4.00"); marked(); scenario(false);
assert.ok(field("levels").hidden);
entered("risk", true);
marked("gap"); paused();
entered("gap", "45");
marked(); scenario(true);

// Bad optional money fields must never invalidate a valid stop or gap.
entered("funds", "-5"); entered("cap", "1.001");
marked("funds", "cap"); valid("60.40", "4.00"); paused(); scenario(true);
entered("funds", "600"); entered("cap", "1000000000.01");
marked("cap"); paused();
entered("cap", "0");
marked(); scenario(true);
assert.ok(text("ledger").includes((fr ? "Manque " : "Shortfall ") + money("2.00")));
reset();
valid("50.40", "4.00"); marked();

// No fallback to untaxed brokerage, even if a risk field is also invalid.
entered("tob", true);
valid("50.76", "7.50"); scenario(true);
assert.ok(text("picture").includes("−" + money("57.33")));
entered("target", "x");
valid("50.76", "7.50"); marked("target"); paused(); scenario(false);
entered("schedule", "BOLERO-DE");
stopped(); marked("schedule", "tob");
assert.match(text("trade-alert"), /Bruxelles|Brussels/);
entered("schedule", "BOLERO-BRU");
entered("quantity", "1"); entered("price", "243.27");
valid("249.99", "6.70"); marked("target");
assert.equal(field("threshold-warning").hidden, false);
assert.ok(text("threshold-warning").includes(money("250.01")));
assert.ok(text("threshold-warning").includes("−" + money("2.49")));
assert.ok(text("threshold-warning").includes(money("252.50")));
entered("target", "250000.01");
valid("249.99", "6.70"); marked("target"); paused();
entered("target", "251");
marked();
assert.match(text("detail"), /deux sorties sont déficitaires|Both exits lose money/);
entered("target", "260");
marked(); scenario(true);
entered("quantity", "0");
stopped(); marked("quantity");
entered("price", ""); entered("quantity", "1");
stopped(); marked("price");
entered("price", "50");
entered("schedule", "");
stopped(); marked("schedule");
reset();
marked(); valid("50.40", "4.00"); scenario(true);

entered("schedule", "BOLERO-DE"); entered("quantity", "1"); entered("price", "990");
valid(fr ? "1 000.00" : "1,000.00", "10.00");
assert.ok(text("threshold-warning").includes("−" + money("9.99")));
assert.ok(text("threshold-warning").includes(money(fr ? "1 010.00" : "1,010.00")));
assert.ok(text("detail").includes(fr ? "Nouveau seuil" : "Costs covered again"));
entered("price", "990.01");
assert.equal(text("threshold-warning"), "");
assert.ok(field("threshold-warning").hidden);
location.hash = "#flows"; window.listeners.hashchange();
marked(); assert.ok(field("threshold-warning").hidden);
location.hash = "#trade"; window.listeners.hashchange();
marked("target");
reset();
valid("50.40", "4.00"); marked(); scenario(true);

// A malformed ceiling must not conceal extra cash due on a very low resale.
entered("gap", "0.01"); entered("cap", "-1");
marked("cap"); paused(); scenario(true);
assert.ok(text("ledger").includes("Gap " + money("1.90")));
reset();
marked(); assert.ok(!text("ledger").includes("Gap " + money("1.90")));

// Recovery must restore the inputs, then recalculate, never replay a stale net.
const click = id => field(id).listeners.click();
const changePage = id => { location.hash = "#" + id; window.listeners.hashchange(); };
const available = id => !field(id).hidden;
const net = () => text("number");
entered("schedule", "BOLERO-DE");
entered("tob", true); stopped();
reset(); reset(); assert.ok(available("undo-reset"));
click("undo-reset"); stopped(); marked("schedule", "tob");
assert.equal(field("schedule").value, "BOLERO-DE");
reset(); entered("quantity", "20");
assert.ok(!available("undo-reset"));
click("undo-reset"); assert.equal(field("quantity").value, "20");
reset(); changePage("shock");
assert.ok(!available("undo-reset"));
field("shock-base").value = "displayed";
const holding = field("holdings").lastElementChild.children[3];
holding.value = "33,12";
entered("shock-cap", "600");
const previous = text("conclusion");
assert.ok(previous.includes(money("600.00")));
click("drop-line");
assert.equal(field("holdings").children.length, 1);
assert.ok(field("drop-line").disabled && field("undo-holding").focused);
click("undo-holding");
assert.equal(field("holdings").children.length, 2);
assert.equal(field("holdings").lastElementChild.children[3].value, "33,12");
assert.equal(text("conclusion"), previous);
reset(); click("undo-reset");
assert.equal(field("shock-base").value, "displayed");
assert.equal(text("conclusion"), previous);
click("drop-line"); entered("free-cash", "0");
assert.ok(!available("undo-holding"));
click("undo-holding");
assert.equal(field("holdings").children.length, 1);
changePage("audit");
field("closes").lastElementChild.children[2].value = "9.25";
entered("cut", "3");
const before = net();
assert.equal(before, "−" + money("15.25"), text("conclusion"));
click("remove"); assert.equal(field("cut").value, "");
click("undo-close"); assert.equal(field("cut").value, "3");
assert.equal(net(), before);
entered("audit-currency", "USD");
assert.equal(net(), ""); assert.ok(available("undo-unit"));
assert.equal(field("closes").lastElementChild.children[2].value, "");
entered("audit-currency", "GBP");
assert.equal(net(), ""); assert.ok(available("undo-unit"));
click("undo-unit");
assert.equal(field("audit-currency").value, "EUR");
assert.equal(field("closes").lastElementChild.children[2].value, "9.25");
assert.equal(field("cut").value, "3");
assert.equal(net(), before);
entered("audit-currency", "USD");
field("closes").lastElementChild.children[1].value = "2";
entered("extra", "3");
assert.ok(!available("undo-unit"));
reset(); click("undo-reset");
assert.equal(net(), "");
assert.equal(field("audit-currency").value, "USD");
assert.equal(field("closes").lastElementChild.children[1].value, "2");
assert.equal(field("extra").value, "3");
reset(); window.listeners.pagehide(); assert.ok(!available("undo-reset"));

// The shared link always opens with fictional figures, even after unrelated edits.
changePage("trade"); entered("price", "54"); entered("quantity", "7");
const oldResult = net();
changePage("cent");
assert.ok(available("cent-exercise") && available("cent-example"));
assert.ok(!available("worksheet") && !available("workshop") && !available("cent-error"));
assert.equal(field("language").href, (fr ? "./lab-en" : "./lab") + ".html#cent");
assert.equal(field("skip-question").href, "#cent-title");
assert.equal(field("cent-even").getAttribute("aria-pressed"), "true");
assert.equal(text("cent-net"), money("0.00"));
assert.ok(text("cent-first").includes(money("10.00")));
assert.ok(text("cent-first").includes(money(fr ? "1 010.00" : "1,010.00")));
assert.ok(text("cent-date").includes("2026-01"));
const comparison = text("cent-prices");
assert.ok(comparison.includes(fr ? "1 009,99" : "1,009.99"));
assert.ok(comparison.includes(fr ? "1 010,00" : "1,010.00"));
assert.ok(text("cent-risk").includes("−" + money("995.00")));
assert.ok(text("cent-source").includes("2026-01") && text("cent-source").includes("2026-12-21"));
for (const [id, gross, out, fees, due] of [
        ["cent-less", "9.99", "5.00", "10.00", "−" + money("0.01")],
        ["cent-even", "10.00", "5.00", "10.00", money("0.00")],
        ["cent-more", "10.01", "15.00", "20.00", "−" + money("9.99")]]) {
    click(id);
    assert.equal(text("cent-net"), due);
    assert.equal(text("cent-gross"), "+" + money(gross));
    assert.equal(text("cent-buy"), money("5.00"));
    assert.equal(text("cent-sell"), money(out));
    assert.equal(text("cent-math"), money(gross) + " − " + money(fees) + " = " + due);
    for (const other of ["cent-less", "cent-even", "cent-more"])
        assert.equal(field(other).getAttribute("aria-pressed"), String(other === id));
    assert.equal(location.hash, "#cent");
}
assert.ok(text("cent-why").includes(money("15.00")));
assert.equal(text("cent-prices"), comparison);
let printed = 0;
window.print = () => printed++;
click("print-cent"); assert.equal(printed, 1);
changePage("trade");
assert.equal(field("quantity").value, "7");
assert.equal(field("price").value, "54");
assert.equal(net(), oldResult);
assert.ok(!available("cent-exercise") && available("workshop"));
changePage("cent"); assert.equal(text("cent-net"), money("0.00"));
changePage("worksheet"); assert.ok(!available("cent-exercise") && available("worksheet"));
changePage("cent?price=100"); assert.ok(available("workshop") && !available("cent-exercise"));

"""


class TradeStates(unittest.TestCase):
    def test_controller_transitions_in_both_languages(self):
        self.exercise(STATES)

    def test_cent_exercise_fails_closed_if_the_required_row_disappears(self):
        catalogue = build_lab.config()
        catalogue["rows"] = [row for row in catalogue["rows"] if row["id"] != "BOLERO-DE"]
        with patch.object(build_lab, "config", return_value=catalogue):
            self.exercise(r"""
location.hash = "#cent"; window.listeners.hashchange();
assert.ok(field("cent-example").hidden && !field("cent-error").hidden);
assert.equal(field("cent-net").textContent, "");
location.hash = "#trade"; window.listeners.hashchange();
assert.ok(!field("workshop").hidden && field("number").textContent);
""")

    def exercise(self, states):
        env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "NODE_PATH")}
        for lang in ("fr", "en"):
            with self.subTest(lang=lang):
                body = build_lab.render(lang)
                parser = ResourceList()
                parser.feed(body)
                script, = re.findall(r"<script>(.*?)</script>", body, re.S)
                # Exclude any independent navigation code appended after the workshop.
                end = "\n}());"
                script = script[:script.index(end, script.index("function trade()")) + len(end)]
                trade = body.split('id="fields-trade"', 1)[1].split('id="fields-cadence"', 1)[0]
                page = dict(lang=lang, ids=parser.identifiers,
                            controls={a["id"]: a for _, a in parser.inputs if "id" in a},
                            trade=re.findall(r'<input[^>]* id="([^"]+)"', trade),
                            cases=[a["href"] for a in parser.links if a["href"].startswith("#")
                                   and "fields-" + a["href"][1:] in parser.identifiers])
                source = "const page = " + json.dumps(page) + ";\n" + DOM + script + states
                proc = subprocess.run(["node", "--input-type=commonjs", "-"], cwd=ROOT, env=env,
                                      input=source, encoding="utf-8", capture_output=True, timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr[:1500])
