"""Offline statement control. Invented ledger rows, Decimal and a minute-by-minute reference."""

import json
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D, localcontext

from check_p0 import RELEASE
from common import digest
from reconcile import settlement
from review import summarize_period
from review_sample import entries


# The exercise calendar deliberately includes weekends and ISO year boundaries.
SLOTS = [(15, 20, "target", "110"), (15, 25, "stop", "90"),
         (20, 30, "time", "100.10"), (25, 30, "gap", "65.12")]


def close(got, expected):
    if got is None or abs(D(str(got)) - expected) > D("1e-10"):
        raise AssertionError((got, str(expected)))


def reference(fee, mode, price):
    """One unit. Side-specific slippage, spread and tax. Never call the engine for this reference."""
    buy = D("100.05")
    sell = price if mode == "target" else price * D(".9995")
    debit = buy * D("1.0004") + fee
    credit = sell * D(".9996") - fee
    exposed_price = D(100) + (0 if mode == "target" else price)
    return dict(debit=debit, credit=credit, gross=price - 100, net=credit - debit, cost=price - 100 - credit + debit,
                commission=fee * 2, spread=exposed_price * D(".0002"), slippage=exposed_price * D(".0003"),
                tax=(buy + sell) * D(".0004"), fx=D(0), overrun=max(D(0), debit - credit - 30))


def fixture():
    source = entries()
    expected, ledger = {}, []
    for i in range(365):
        day = (date(2025, 1, 1) + timedelta(days=i)).isoformat()
        base = "USD" if i % 3 == 2 else "EUR"
        fee = D(i % 49 + 1) / 100
        for n, seed in enumerate((0, 1, 0, 1, 2, 3, 4)):
            row = deepcopy(source[seed])
            ledger.append(row)
            p = row["plan"]
            key = row["id"] = p["id"] = digest(["control", i, n])
            p["date"] = day
            p["symbol"] = row["symbol"] = "CTRL-" + str(n)
            p["costs"].update(base=base, quote=base)
            for name in ("fx_entry", "fx_exit"):
                p["sizing"]["basis"][name]["as_of"] = day
            p["sizing"]["passive"]["savings"].update(currency=base, fees_base=.05, tax_pct=15,
                                                     as_of=day, valid_until=day)
            if n >= 4:
                if n != 6:
                    shadow = row["counterfactual"]
                    shadow["through"] = day + "T10:20"
                    shadow["result"]["reconciliation"]["rate"]["as_of"] = day
                continue
            start, end, cause, text = SLOTS[n]
            if n >= 2:
                p["version"] = "trade-replay/0.4.0"
            p["at"] = f"10:{start}"
            p["costs"].update(minimum_quote=float(fee), tax_bps=4, slippage_bps=3, spread_bps=4)
            observation = dict(status="stop" if cause == "gap" else cause, cause=cause,
                               price=float(text), bar_start=f"10:{end-5}", bar_end=f"10:{end}",
                               assumed_fill=True, priced=True)
            row["result"] = settlement(p, observation, row["hypothesis"])
            row["through"] = day + "T" + observation["bar_end"]
            expected[key] = dict(base=base, date=day, version=p["version"], start=start, end=end,
                                 **reference(fee, cause, D(text)))
    return ledger, expected


def subtotal(got, items):
    if len(items) != got["count"] or set(items) != set(got["ids"]):
        raise AssertionError("Mismatched or duplicate case IDs")
    for name in ("gross", "cost", "net", "overrun"):
        field = "overrun_amount" if name == "overrun" else name
        close(got[field], sum(r[name] for r in items.values()))
    for name in ("commission", "tax", "slippage", "spread", "fx"):
        close(got["charges"][name], sum(r[name] for r in items.values()))
    positive = sum(row["net"] > 0 for row in items.values())
    close(got["win_rate"], D(positive)/len(items))
    close(got["overrun_count"], sum(row["overrun"] > 0 for row in items.values()))


def check():
    ledger, expected = fixture()
    report = summarize_period(ledger, "annual", "2025", demo=True)
    if report["counts"] != dict(closed=1460, rejected=730, open=365, unresolved=0, unpriced=0, cancelled=0, revised=0, total=2555):
        raise AssertionError(report["counts"])
    if report["rejection_counts"] != dict(favorable=365, unfavorable=365, neutral=0, unknown=0):
        raise AssertionError(report["rejection_counts"])
    days = flow_count = 0
    for base in ("EUR", "USD"):
        selected = {k: v for k, v in expected.items() if v["base"] == base}
        sums = report["currencies"][base]
        subtotal(sums, selected)
        coverage = report["coverage"][base]
        sessions = len(selected) // 4
        if (coverage["counts"]["open"] != sessions or coverage["counts"]["rejected"] != 2 * sessions
                or set(coverage["ids"]["closed"]) != set(selected)):
            raise AssertionError("Excluded cases do not match the sampled days")
        if len(sums["rules"]) != 2:
            raise AssertionError("Versions merged")
        for rule, aggregate in sums["rules"].items():
            subtotal(aggregate, {k: v for k, v in selected.items() if v["version"] == rule.split(" / ")[0]})
            if set(coverage["rules"][rule]["ids"]["closed"]) != set(aggregate["ids"]):
                raise AssertionError("Mismatched rule population")
        interest, peak = D(0), D(0)
        for day in sums["passive"]["days"]:
            days += 1
            cases = {k: v for k, v in selected.items() if v["date"] == day["date"]}
            subtotal(sums["dates"][day["date"]], cases)
            # Sample each minute independently, with no change events, sorting or intervals from the product.
            active = [sum(v["debit"] for v in cases.values() if v["start"] <= m < v["end"]) for m in range(15, 30)]
            close(day["peak_capital"], max(active))
            close(day["capital_minutes"], sum(active))
            peak = max(peak, max(active))
            value = sum(active) * D(".02") / 525600 * D(".85") - D(".05")
            close(day["net_interest"], value)
            interest += value
            remaining = {(key, leg) for key in cases for leg in ("entry", "exit")}
            for flow in day["flows"]:
                remaining.remove((flow["id"], flow["leg"]))
                row = cases[flow["id"]]
                entry = flow["leg"] == "entry"
                close(flow["amount"], -row["debit"] if entry else row["credit"])
                if flow["at"] != row["date"] + "T10:" + str(row["start" if entry else "end"]):
                    raise AssertionError("Wrong transaction date")
                flow_count += 1
            if remaining:
                raise AssertionError("Incomplete day")
        close(sums["passive"]["net_interest"], interest)
        close(sums["passive"]["peak_capital"], peak)
    weeks = defaultdict(list)
    for row in ledger:
        y, w, _ = date.fromisoformat(row["plan"]["date"]).isocalendar()
        weeks[f"{y:04d}-W{w:02d}"].append(row)
    checked = set()
    for week, batch in weeks.items():
        data = summarize_period(batch, "weekly", week, demo=True)
        for base, sums in data["currencies"].items():
            cases = {r["id"]: expected[r["id"]] for r in batch if r["id"] in expected
                     and expected[r["id"]]["base"] == base}
            subtotal(sums, cases)
            if checked.intersection(cases):
                raise AssertionError("A case appeared twice")
            checked.update(cases)
    if checked != set(expected) or days != 365 or flow_count != 2920:
        raise AssertionError("Annual and weekly scopes disagree")
    return dict(version=RELEASE, synthetic=True, paper_only=True, days=days, weeks=len(weeks),
                currencies=2, rule_versions=2, flows=flow_count, minutes=days*15, **report["counts"])


if __name__ == "__main__":
    with localcontext() as context:
        context.prec = 42
        print(json.dumps(check()))
