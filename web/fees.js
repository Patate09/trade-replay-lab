/* Dated EUR catalogue rows supplied by the caller. No I/O or defaults.
 * A cent times one basis point is exactly one micro-euro. All fee comparisons
 * use these integers. Only receipt values are converted to JSON numbers. */
function checkFees(row, quantity, price, scenario, mode) {
    "use strict";
    const scale = 10000n; // micro-euros per cent
    const limit = 100000000000n; // maximum gross entry or explicit resale, in cents
    const fail = code => { throw new Error(code); };
    const ceil = (a, b) => (a + b - 1n) / b;
    const max = (a, b) => a > b ? a : b;
    function euros(micro) {
        const value = Number(micro);
        if (!Number.isSafeInteger(value)) fail("range");
        return value / 1000000;
    }

    function parse(raw, kind) {
        if (typeof raw !== "string" || raw.length > 40 || /[\u0000-\u001f\u007f]/.test(raw)) fail(kind);
        const text = raw.replace(/[\u00a0\u202f]/g, " ").replace(/^ +| +$/g, "");
        const match = /^([0-9]{1,10}|[0-9](?: [0-9]{3}){3}|[0-9]{1,3}(?: [0-9]{3}){1,2})(?:[.,]([0-9]{1,2}))?$/.exec(text);
        if (!match || (kind === "quantity" && match[2])) fail(kind);
        const whole = BigInt(match[1].replace(/ /g, ""));
        const n = kind === "quantity" ? whole : whole * 100n + BigInt((match[2] || "").padEnd(2, "0"));
        if ((!n && kind !== "tariff" && kind !== "exit") || (kind === "quantity" && whole > 999999999n)) fail(kind);
        return n;
    }

    const units = quantity === null ? 1n : parse(quantity, "quantity");
    const start = parse(price, "price");
    const entry = units * start;
    if (entry > limit) fail("range");

    function cents(value) {
        if (!Number.isFinite(value) || value < 0) fail("tariff");
        return parse(String(value), "tariff");
    }
    function band(upper, minimum, bps) {
        const floor = cents(minimum) * scale;
        if (!Number.isInteger(bps) || bps < 0 || bps >= 10000 || (!floor && !bps)) fail("tariff");
        return { upper, floor, rate: BigInt(bps) };
    }
    function bandsFor(item) {
        if (!item || !item.fee || item.quote !== "EUR" ||
            !["SAXO-BE", "BOLERO"].includes(item.source) || typeof item.id !== "string" ||
            !item.id.startsWith(item.source + "-") || !item.market || !item.tier) fail("tariff");
        const fee = item.fee;
        if (Object.keys(fee).some(k => !["commission_bps", "minimum_quote", "brackets"].includes(k))) {
            fail("tariff");
        }
        if (item.source === "SAXO-BE") {
            if (fee.brackets !== undefined) fail("tariff");
            return [band(null, fee.minimum_quote, fee.commission_bps)];
        }
        if (fee.minimum_quote !== 0 || fee.commission_bps !== 0 ||
            !Array.isArray(fee.brackets) || !fee.brackets.length) fail("tariff");
        let last = 0n;
        const bands = [];
        for (const part of fee.brackets) {
            if (!Array.isArray(part) || part.length !== 3) fail("tariff");
            const upper = cents(part[0]);
            if (upper <= last) fail("tariff");
            bands.push(band(upper, part[1], part[2]));
            last = upper;
        }
        return bands;
    }

    const bands = bandsFor(row);
    function feeAt(total) {
        const applicable = bands.find(b => b.upper === null || total <= b.upper);
        if (!applicable) fail("range");
        return max(applicable.floor, total * applicable.rate);
    }
    const buy = feeAt(entry);
    const debit = entry * scale + buy;
    const net = total => total * scale - feeAt(total) - debit;
    const unitPrice = tick => quantity === null ? null : euros(tick * scale);

    function executedPrice() {
        if (!scenario || typeof scenario !== "object" || Object.keys(scenario).length !== 1) fail("exit");
        let raw; // hundredths of one cent
        if (Object.hasOwn(scenario, "move_pct") && [-20, -5, 0, 1, 5].includes(scenario.move_pct)) {
            raw = start * BigInt(100 + scenario.move_pct);
        } else if (Object.hasOwn(scenario, "exit")) {
            raw = parse(scenario.exit, "exit") * 100n;
        } else fail("exit");
        const tick = raw / 100n; // floor to the quoted cent, as in the Python brief
        if (raw && !tick) fail("below_tick");
        if (tick * units > limit) fail("range");
        return { raw, tick };
    }

    // Both exits use the original purchase. Starting at the observed tick
    // matters if a fee jump has already erased an earlier break-even.
    const observed = mode === "rebound" ? executedPrice().tick : null;
    const pending = state => ({
        state, from_price: euros(observed * scale), to_price: null,
        rise_eur: null, rise_pct: null, at_price: null, prior_net: null
    });
    if (observed === 0n) return pending("zero");
    if (observed !== null) {
        const current = net(observed * units);
        if (current >= 0n) return {
            ...pending("covered"), to_price: euros(observed * scale),
            rise_eur: 0, rise_pct: 0, at_price: euros(current)
        };
    }

    // In each band the proceeds must cover both the fixed minimum and the
    // proportional commission. Test the first reachable tick in later bands
    // separately, since a fee jump can turn a gain back into a loss.
    let first = null, later = null, recovery = null, lower = 0n;
    for (const { upper, floor, rate } of bands) {
        const low = max(lower / units + 1n, observed === null ? 1n : observed + 1n);
        if (upper !== null) lower = upper;
        if (upper !== null && low * units > upper) continue;
        if (first !== null && later === null) {
            if (net(low * units) >= 0n) continue;
            later = low;
        }
        // After the first loss, search the rest of this band and each later
        // band using the original debit. Never extrapolate the last tariff.
        const fixed = ceil(debit + floor, units * scale);
        const proportional = ceil(debit, units * (scale - rate));
        const from = later === null ? low : max(low, later + 1n);
        const tick = max(from, max(fixed, proportional));
        if (upper !== null && tick * units > upper) continue;
        if (first === null) {
            first = tick;
            if (observed !== null) break;
        }
        else {
            recovery = tick;
            break;
        }
    }
    if (observed !== null && (first === null || first * units > limit)) return pending("unavailable");
    if (first === null || net(first * units) < 0n || (first > 1n && net((first - 1n) * units) >= 0n)) {
        fail("range");
    }
    if (recovery !== null && (recovery <= later || net(recovery * units) < 0n ||
        net((recovery - 1n) * units) >= 0n)) fail("range");
    if (observed !== null) {
        const rise = (first - observed) * units;
        return {
            state: "below", from_price: euros(observed * scale), to_price: euros(first * scale),
            rise_eur: euros(rise * scale), rise_pct: Number(rise * 100n) / Number(observed * units),
            at_price: euros(net(first * units)), prior_net: euros(net((first - 1n) * units))
        };
    }

    function outcome(tick) {
        if (!tick) return null;
        const total = tick * units;
        const sale = feeAt(total);
        return {
            unit_price: unitPrice(tick), value: euros(total * scale),
            gross: euros((total - entry) * scale), exit_commission: euros(sale),
            costs: euros(buy + sale), net: euros(net(total))
        };
    }

    // Quote the requested exit on this purchase. Treating the exit as a new
    // purchase would also require its own break-even to fit inside the fee book.
    if (scenario !== undefined) {
        const { raw, tick } = executedPrice();
        // A zero valuation means no sale and no recovery. Never charge a second order.
        const exit = tick ? outcome(tick) : {
            unit_price: unitPrice(0n), value: 0, gross: euros(-entry * scale),
            exit_commission: 0, costs: euros(buy), net: euros(-debit)
        };
        return { ...exit, before_tick: euros(raw * 100n), rounded_down: raw % 100n !== 0n };
    }

    const rise = (first - start) * units;
    return {
        quantity: quantity === null ? null : Number(units), unit_price: unitPrice(start),
        gross_entry: euros(entry * scale), entry_commission: euros(buy),
        exit_commission_unchanged: euros(feeAt(entry)), debit: euros(debit),
        unchanged_credit: euros(entry * scale - feeAt(entry)),
        unchanged_net: euros(net(entry)), zero_value_net: euros(-debit),
        break_even_price: unitPrice(first), break_even_value: euros(first * units * scale),
        rise_pct: Number(rise * 100n) / Number(entry), rise_eur: euros(rise * scale),
        rise_per_share: unitPrice(first - start), at_break_even: outcome(first),
        previous_tick: outcome(first - 1n), later_loss: outcome(later), recovery: outcome(recovery)
    };
}

function checkRebound(row, quantity, unitPriceOrAmount, scenario) {
    // A finite fee book must cover the original purchase AND its first
    // break-even before a second threshold can be quoted (as in the brief).
    if (row && row.fee && row.fee.brackets) checkFees(row, quantity, unitPriceOrAmount);
    return checkFees(row, quantity, unitPriceOrAmount, scenario, "rebound");
}

if (typeof module !== "undefined" && module.exports) module.exports = { checkFees, checkRebound };
