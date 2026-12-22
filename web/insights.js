/* No I/O. Cash movements in integer cents. Unit returns and drawdowns use
 * ratios of BigInts until the boundary where numbers are shown to the reader. */
function insightMath() {
    "use strict";
    const fail = code => { throw new Error(code); };
    function fields(item, required, optional = []) {
        if (item === null || typeof item !== "object" || Array.isArray(item) ||
            !required.every(k => Object.hasOwn(item, k)) ||
            Object.keys(item).some(k => !required.includes(k) && !optional.includes(k))) fail("input");
    }
    function cents(value, signed = false) {
        if (typeof value !== "string" || value.length > 14 || /[\s]/.test(value)) fail("amount");
        const match = /^(-?)(0|[1-9]\d{0,9})(?:[.,](\d{1,2}))?$/.exec(value);
        if (!match || (match[1] && !signed)) fail("amount");
        const n = BigInt(match[2]) * 100n + BigInt((match[3] || "").padEnd(2, "0"));
        if (n > 100000000000n) fail("amount");
        return match[1] ? -n : n;
    }
    // Maximum sum of 100 amounts or 24 indexed ratios fits the display range.
    const money = n => Number(n) / 100;
    const ratio = (a, b) => Number(a) / Number(b);
    const percent = (a, b) => ratio(100n * a, b);
    function day(raw) {
        if (typeof raw !== "string" || raw.length !== 10 || raw.startsWith("0000") ||
            !/^\d{4}-\d{2}-\d{2}$/.test(raw)) fail("date");
        const d = new Date(raw + "T00:00:00Z");
        if (!Number.isFinite(d.getTime()) || d.toISOString().slice(0, 10) !== raw) fail("date");
        return d.getTime() / 86400000;
    }
    return { fail, fields, cents, money, ratio, percent, day };
}

function checkFlows(input) {
    "use strict";
    const { fail, fields, cents, money, ratio, percent, day } = insightMath();
    fields(input, ["start", "currency", "opening", "rows"]);
    const { currency, start, rows } = input;
    if (!"EUR USD GBP CHF CAD AUD NZD HKD SGD INR BRL MXN PLN SEK NOK DKK ZAR".split(" ").includes(currency)) {
        fail("currency");
    }
    if (!Array.isArray(rows) || !rows.length || rows.length > 24) fail("count");
    const opening = cents(input.opening);
    if (!opening) fail("amount");
    let before = opening, cash = opening, flows = 0n, net = 0n, costs = 0n;
    let last = day(start), unavailable = null, withCosts = false;
    let a = 1n, b = 1n, drawA = 1n, drawB = 1n, worstA = 1n, worstB = 1n;
    const results = [];
    for (let i = 0; i < rows.length; i++) {
        const row = rows[i];
        fields(row, ["date", "value", "flow"], ["costs"]);
        const end = day(row.date);
        if (end <= last) fail("date");
        if (i === 0) withCosts = Object.hasOwn(row, "costs");
        if (withCosts !== Object.hasOwn(row, "costs")) fail("costs");
        const value = cents(row.value), flow = cents(row.flow, true);
        const fee = withCosts ? cents(row.costs) : 0n;
        const after = value + flow;
        if (after < 0n || (value === 0n && flow) || (i < rows.length - 1 && !after)) fail("restart");
        const movement = value - before;
        net += movement;
        costs += fee;
        cash += flow;
        flows += flow;
        if (cash < 0n && !unavailable) unavailable = row.date;
        // Ratio to starting index, and separately to the latest peak. Reset
        // the latter at a new high to avoid a product of two long histories.
        a *= value;
        b *= before;
        drawA *= value;
        drawB *= before;
        if (drawA >= drawB) drawA = drawB = 1n;
        if (drawA * worstB < worstA * drawB) [worstA, worstB] = [drawA, drawB];
        results.push({
            date: row.date, before: money(before), value: money(value), flow: money(flow), closing: money(after),
            net: money(movement), costs: withCosts ? money(fee) : null,
            gross: withCosts ? money(movement + fee) : null,
            return_pct: percent(movement, before), index_level: ratio(a, b), total_loss: a === 0n,
            twr_pct: percent(a - b, b), drawdown_pct: percent(drawB - drawA, drawB)
        });
        before = after;
        last = end;
    }
    const shortfall = net < 0n ? -net : 0n;
    return {
        currency, start, end: rows.at(-1).date, opening: money(opening), days: last - day(start),
        closing: money(before), flows: money(flows), net_contributions: money(opening + flows),
        cash: { closing: unavailable ? null : money(cash), net: unavailable ? null : 0, unavailable_at: unavailable },
        change: money(before - opening), net: money(net), costs: withCosts ? money(costs) : null,
        gross: withCosts ? money(net + costs) : null, rows: results, shortfall: money(shortfall),
        recovery_pct: !shortfall ? 0 : before ? percent(shortfall, before) : null,
        index_level: ratio(a, b), total_loss: a === 0n, twr_pct: percent(a - b, b),
        max_drawdown_pct: percent(worstB - worstA, worstB),
        index_recovery_pct: drawA ? percent(drawB - drawA, drawA) : null
    };
}

function checkAudit(input) {
    "use strict";
    const { fail, fields, cents, money, ratio } = insightMath();
    fields(input, ["currency", "closes"], ["split_after", "extra_cost_per_close"]);
    if (!["EUR", "USD", "GBP", "CHF", "CAD"].includes(input.currency)) fail("currency");
    if (!Array.isArray(input.closes) || input.closes.length < 1 || input.closes.length > 100) fail("count");
    const trades = Array.from(input.closes, row => {
        fields(row, ["gross", "costs"]);
        return { gross: cents(row.gross, true), costs: cents(row.costs) };
    });
    const after = input.split_after;
    if (Object.hasOwn(input, "split_after") && (!Number.isInteger(after) || after < 1 || after >= trades.length)) {
        fail("split");
    }
    const rows = [];
    function measure(list, extra, trace = false) {
        const n = list.length, count = BigInt(n);
        let gross = 0n, costs = 0n, net = 0n, peak = 0n, drop = 0n, squares = 0n;
        let sums = 0n, decline = 0n, biggest = 0n, best = null, bestCount = 0;
        let wins = 0, gains = 0, ties = 0, erased = 0, run = 0, longest = 0;
        for (const trade of list) {
            const fee = trade.costs + extra, result = trade.gross - fee;
            gross += trade.gross;
            costs += fee;
            net += result;
            squares += result * result;
            if (trade.gross > 0n) {
                wins++;
                if (result <= 0n) erased++;
            }
            if (result > 0n) {
                gains++;
                sums += result;
            } else if (!result) ties++;
            if (best === null || result > best) {
                best = result;
                bestCount = 1;
            } else if (result === best) bestCount++;
            run = result < 0n ? run + 1 : 0;
            decline = run ? decline - result : 0n;
            if (run > longest) longest = run;
            if (decline > biggest) biggest = decline;
            if (net > peak) peak = net;
            if (peak - net > drop) drop = peak - net;
            if (trace) rows.push({
                gross: money(trade.gross), costs: money(fee), net: money(result),
                cumulative_net: money(net), drawdown: money(peak - net)
            });
        }
        const losses = sums - net;
        return {
            count: n, gross: money(gross), costs: money(costs), net: money(net),
            positive_gross: wins, positive_net: gains, ties, losses: n - gains - ties,
            gross_winners_not_positive_net: erased, best_net: money(best), best_count: bestCount,
            net_without_best: money(net - best), depends_on_best: net > 0n ? net - best <= 0n : null,
            mean_net: ratio(net, 100n * count), net_stddev: Math.sqrt(Number(count * squares - net * net)) / (100 * n),
            longest_loss_streak: longest, largest_streak_loss: money(biggest), max_drawdown: money(drop),
            profit_factor: losses ? ratio(sums, losses) : null,
            extra_cost_to_erase_per_close: net > 0n ? ratio(net, 100n * count) : null,
            small_sample: n < 30
        };
    }
    function split(extra) {
        if (!after) return null;
        const initial = measure(trades.slice(0, after), extra);
        const control = measure(trades.slice(after), extra);
        const change = Math.round(control.max_drawdown * 100) - Math.round(initial.max_drawdown * 100);
        return { after, initial, control, drawdown_change: change / 100, drawdown_worsened: change > 0 };
    }
    let stress = null;
    if (Object.hasOwn(input, "extra_cost_per_close")) {
        const extra = cents(input.extra_cost_per_close);
        stress = { ...measure(trades, extra), split: split(extra),
                   extra_cost_per_close: money(extra), additional_costs: money(extra * BigInt(trades.length)) };
    }
    return { currency: input.currency, ...measure(trades, 0n, true), rows, split: split(0n), stress };
}

if (typeof module !== "undefined" && module.exports) module.exports = { checkFlows, checkAudit };
