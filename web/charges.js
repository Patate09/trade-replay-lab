/* Offline paper calculations for the dated EUR rows in build_demo.data().
 * Callers supply all fields. Only scope is a boolean, all amounts are ungrouped
 * decimal strings in euros. Display the source from the page's catalogue.
 *
 * Error codes: scope (missing consent), tariff (unsupported schedule), input
 * (wrong fields), quantity, price, levels (target, stop or gap), periods,
 * amounts (monthly contribution format), range (amount or tariff bounds),
 * budget (first unfunded order, numeric shortfall and timing in error.details).
 * No user text is returned on errors. */
function checkBelgian(row, input) {
    return calculateWorkshopCharges(row, input, true);
}

function checkBelgianFlat(row, input) {
    return calculateWorkshopCharges(row, input, true, true);
}

function checkCadence(row, input) {
    return calculateWorkshopCharges(row, input, false);
}

function workshopPricing(row, belgian) {
    "use strict";
    const scale = 10000n; // micro-euros per cent
    const limit = 100000000000n; // €1 billion in cents
    const fail = code => { throw new Error(code); };
    const max = (a, b) => a > b ? a : b;
    const ceil = (a, b) => (a + b - 1n) / b;
    function euros(micro) {
        const n = Number(micro);
        if (!Number.isSafeInteger(n)) fail("range");
        return n / 1000000;
    }

    function whole(raw, error) {
        if (typeof raw !== "string" || !/^[1-9][0-9]{0,8}$/.test(raw) || !BigInt(raw)) fail(error);
        return BigInt(raw);
    }
    function cents(raw, error) {
        const match = typeof raw === "string" && /^(0|[1-9][0-9]{0,9})(?:[.,]([0-9]{1,2}))?$/.exec(raw);
        if (!match) fail(error);
        const value = BigInt(match[1]) * 100n + BigInt((match[2] || "").padEnd(2, "0"));
        if (!value && (error !== "amounts" || match[1] !== "0")) fail(error);
        return value;
    }
    function band(upper, floor, rate) {
        if (!Number.isFinite(floor) || floor < 0 || !Number.isInteger(rate) || rate < 0 ||
            rate >= 10000 || (!floor && !rate)) fail("tariff");
        return { upper, minimum: floor ? cents(String(floor), "tariff") * scale : 0n, rate: BigInt(rate) };
    }
    function bandsFor(item) {
        if (!item || !item.fee || item.quote !== "EUR" || !item.market || !item.tier ||
            typeof item.id !== "string" || !item.id.startsWith(item.source + "-") ||
            !["SAXO-BE", "BOLERO"].includes(item.source)) fail("tariff");
        if (belgian && (item.market !== "Brussels" ||
            !["SAXO-BE-BRU-BRONZE", "SAXO-BE-BRU-SILVER", "SAXO-BE-BRU-GOLD", "BOLERO-BRU"].includes(item.id))) {
            fail("tariff");
        }
        const fee = item.fee;
        if (Object.keys(fee).some(k => !["commission_bps", "minimum_quote", "brackets"].includes(k))) fail("tariff");
        if (item.source === "SAXO-BE") {
            if (fee.brackets !== undefined || (belgian && fee.commission_bps > 8)) fail("tariff");
            return [band(belgian ? null : limit, fee.minimum_quote, fee.commission_bps)];
        }
        if (fee.commission_bps !== 0 || fee.minimum_quote !== 0 ||
            !Array.isArray(fee.brackets) || !fee.brackets.length) fail("tariff");
        let last = 0n;
        const bands = [];
        for (const part of fee.brackets) {
            if (!Array.isArray(part) || part.length !== 3 || !Number.isFinite(part[0]) ||
                (belgian && part[2] !== 0)) fail("tariff");
            const upper = cents(String(part[0]), "tariff");
            if (upper <= last) fail("tariff");
            bands.push(band(upper, part[1], part[2]));
            last = upper;
        }
        return bands;
    }
    const bands = bandsFor(row);
    function fee(value) {
        const b = bands.find(b => b.upper === null || value <= b.upper);
        if (!b) fail("range");
        return max(b.minimum, value * b.rate);
    }
    return { fail, cents, whole, fee, max, ceil, euros, scale, limit, bands };
}

/* A simultaneous repricing of fictional positions already held.
 * Compare two possible resales. Never add their fees or re-charge entry. */
function checkShock(row, input) {
    "use strict";
    const { fail, cents, whole, fee, max, euros, scale, limit } = workshopPricing(row, false);
    const exact = (obj, keys) => obj && typeof obj === "object" && !Array.isArray(obj) &&
        Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k));
    const withLimit = exact(input, ["cash", "positions", "basis", "loss_limit"]);
    if (!withLimit && !exact(input, ["cash", "positions"])) fail("input");
    if (withLimit && !["liquidation", "displayed"].includes(input.basis)) fail("basis");
    if (!Array.isArray(input.positions) || !input.positions.length || input.positions.length > 12) fail("positions");
    const balance = raw => {
        const amount = cents(raw, "amounts");
        if (amount > limit) fail("range");
        return amount * scale;
    };
    const cash = balance(input.cash);
    function sale(units, tick) {
        const centsValue = units * tick;
        const commission = tick === 0n ? 0n : fee(centsValue);
        const value = centsValue * scale;
        const credit = value - commission;
        return { unit_price: tick * scale, value, commission, credit, exit_debit: max(0n, -credit) };
    }
    const positions = [];
    let total = cash;
    for (const p of input.positions) {
        if (!exact(p, ["quantity", "current", "shocked"])) fail("positions");
        const units = whole(p.quantity, "quantity");
        const price = cents(p.current, "price");
        const stress = cents(p.shocked, "amounts");
        if (stress > price) fail("positions");
        total += units * price * scale;
        if (total > limit * scale) fail("range");
        const current = sale(units, price), shocked = sale(units, stress);
        positions.push({ quantity: Number(units), current, shocked,
            liquidation_loss: current.credit - shocked.credit, displayed_loss: current.value - shocked.credit });
    }
    function scenario(key) {
        const sum = name => positions.reduce((acc, p) => acc + p[key][name], 0n);
        const gross = cash + sum("value");
        const commission = sum("commission"), net = gross - commission;
        const required = sum("exit_debit");
        return { gross, commission, net, cash_required: required,
            cash_shortfall: max(0n, required - cash), final_shortfall: max(0n, -net) };
    }
    const current = scenario("current"), shocked = scenario("shocked");
    const liquidation = current.net - shocked.net, displayed = current.gross - shocked.net;
    let cap = null;
    if (withLimit) {
        const ceiling = balance(input.loss_limit);
        const loss = input.basis === "liquidation" ? liquidation : displayed;
        cap = { basis: input.basis, loss_limit: ceiling, loss,
            excess: max(0n, loss - ceiling), remaining: max(0n, ceiling - max(0n, loss)) };
    }
    // Only money is stored as BigInt. Preserve all six micro-euro decimals up
    // to the final display conversion, including on each side of a fee step.
    function report(x) {
        if (typeof x === "bigint") return euros(x);
        if (Array.isArray(x)) return x.map(report);
        if (!x || typeof x !== "object") return x;
        return Object.fromEntries(Object.entries(x).map(([k, v]) => [k, report(v)]));
    }
    return report({ cash, current, shocked, positions, liquidation_loss: liquidation, displayed_loss: displayed,
        zero: { net: cash, liquidation_loss: current.net - cash, displayed_loss: current.gross - cash },
        limit: cap, passive: current.net < 0n ? null : { capital: current.net, cash_net: 0n, final_cash: current.net } });
}

function calculateWorkshopCharges(row, input, belgian, flatOnly) {
    "use strict";
    const { fail, cents, whole, fee, max, ceil, euros, scale, limit, bands } = workshopPricing(row, belgian);
    if (!input || typeof input !== "object" || Array.isArray(input)) fail("input");
    if (belgian && (!Object.hasOwn(input, "scope") || input.scope !== true)) fail("scope");
    const fields = flatOnly ? ["quantity", "unit_price", "scope"] :
        belgian ? ["quantity", "unit_price", "target", "stop", "gap", "scope"] :
        ["monthly_quantity", "unit_price", "months", "monthly_budget", "group_months"];
    if (Object.keys(input).length !== fields.length || fields.some(k => !Object.hasOwn(input, k))) fail("input");

    const start = cents(input.unit_price, "price");
    const months = belgian ? 1n : whole(input.months, "periods");
    const block = belgian ? 1n : whole(input.group_months, "periods");
    if (!belgian && (block < 2n || block > months || months > 20n || months % block)) fail("periods");
    const count = whole(belgian ? input.quantity : input.monthly_quantity, "quantity");
    const units = count * months;
    const entry = units * start;
    const budget = belgian ? 0n : cents(input.monthly_budget, "amounts");
    if (units > 999999999n || entry > limit || months * budget > limit) fail("range");

    function tax(value) {
        if (!belgian) return 0n;
        // CDTD arts. 122–124, 204/2. One collection on each consideration.
        const rounded = (value * 35n + 5000n) / scale;
        return (rounded > 160000n ? 160000n : rounded) * scale;
    }

    // Both models have one resale. Use the actual number of separately billed
    // purchases for the debit. All calculations up to the receipt use integers.
    const entryTax = tax(entry);
    const resale = fee(entry);
    function position(buy) {
        const debit = entry * scale + buy + entryTax;
        const net = tick => tick * units * scale - fee(tick * units) - tax(tick * units) - debit;
        function outcome(tick) {
            const value = tick * units;
            const sell = fee(value), saleTax = tax(value);
            const costs = buy + sell + entryTax + saleTax;
            const gross = (value - entry) * scale;
            const result = {
                unit_price: euros(tick * scale), gross: euros(gross), exit_commission: euros(sell),
                costs: euros(costs), net: euros(gross - costs)
            };
            if (belgian) {
                result.value = euros(value * scale);
                result.exit_tob = euros(saleTax);
                result.credit = euros(value * scale - sell - saleTax);
                result.commissions = euros(buy + sell);
                result.tob = euros(entryTax + saleTax);
            }
            return result;
        }
        function threshold() {
            let first = null, later = null, recovery = null, lower = 0n;
            const step = units * scale;
            function coveredWithinBand(low, upper) {
                // Charges within a band never decrease. Skip only ticks unable
                // to cover today's debit even at the current sale charges.
                let tick = max(low, ceil(debit, step));
                while (upper === null || tick * units <= upper) {
                    const value = tick * units;
                    const required = debit + fee(value) + tax(value);
                    if (tick * step >= required) return tick;
                    tick = ceil(required, step);
                }
                return null;
            }
            for (const {upper} of bands) {
                const low = lower / units + 1n;
                if (upper !== null) lower = upper;
                if (upper !== null && low * units > upper) continue;
                if (first === null) {
                    first = coveredWithinBand(low, upper);
                    if (first === null) continue;
                    // One cent of tax rounding can undo a sub-cent gain on the
                    // next tick. Over €0.02 the ≤8 bp Brussels commission plus
                    // 35 bp tax and 1 cent rounding drift cannot erase the rise.
                    if (belgian && (upper === null || (first + 1n) * units <= upper) &&
                        net(first + 1n) < 0n) later = first + 1n;
                } else if (later === null && net(low) < 0n) {
                    later = low;
                }
                if (later !== null) {
                    recovery = coveredWithinBand(max(low, later + 1n), upper);
                    if (recovery !== null) break;
                }
            }
            if (first === null) {
                if (belgian) fail("range");
                return { break_even_price: null, at_break_even: null, previous_tick: null,
                    later_loss: null, recovery: null, rise_eur: null, rise_pct: null };
            }
            if (net(first) < 0n || net(first - 1n) >= 0n) fail("range");
            if (recovery !== null && (recovery <= later || net(recovery) < 0n ||
                net(recovery - 1n) >= 0n)) fail("range");
            const rise = (first - start) * units;
            const result = {
                break_even_price: euros(first * scale), at_break_even: outcome(first),
                previous_tick: outcome(first - 1n), later_loss: later === null ? null : outcome(later),
                recovery: recovery === null ? null : outcome(recovery),
                rise_eur: euros(rise * scale), rise_pct: Number(rise * 100n) / Number(entry)
            };
            if (belgian) {
                result.grid = "per_share";
                result.tick = 0.01;
                result.break_even_value = euros(first * step);
                result.rise_per_share = euros((first - start) * scale);
            }
            return result;
        }
        const base = {
            gross_entry: euros(entry * scale), entry_commission: euros(buy), debit: euros(debit),
            zero_value_net: euros(-debit), ...threshold()
        };
        return {base, outcome, net};
    }

    if (belgian) {
        const {base, outcome, net} = position(resale);
        const flat = outcome(start);
        const result = {
            base: { ...base, quantity: Number(units), unit_price: euros(start * scale), entry_tob: euros(entryTax),
                unchanged_net: flat.net, unchanged_credit: flat.credit },
            exits: { flat }, two_outcomes: null
        };
        if (flatOnly) return result;
        const target = cents(input.target, "levels");
        const stop = cents(input.stop, "levels");
        const gap = cents(input.gap, "levels");
        if (target <= start || stop >= start || gap >= stop) fail("levels");
        if (target * units > limit) fail("range");
        result.exits = { flat, target: outcome(target), stop: outcome(stop), gap: outcome(gap) };
        const gain = net(target), loss = -net(stop);
        result.two_outcomes = {
            status: gain > 0n ? "conditional" : gain === 0n ? "flat_target" : "impossible",
            rate: gain > 0n ? Number(loss) / Number(gain + loss) : null,
            gain: euros(gain), loss: euros(loss), assumes_only: ["target", "stop"]
        };
        return result;
    }

    const credit = entry * scale - resale;
    function plan(name, interval) {
        const orders = months / interval;
        const shares = interval * count;
        const charge = fee(shares * start);
        const buy = orders * charge;
        const {base} = position(buy);
        const report = {
            ...base, exit_commission: euros(resale), credit: euros(credit), gross: 0,
            costs: euros(buy + resale), net: euros(-buy - resale), orders: Number(orders),
            shares_per_order: Number(shares), interval: Number(interval), commission_per_order: euros(charge),
            schedule: [], share_months: 0
        };
        return {name, interval, shares, charge, buy, report, cash: 0n};
    }
    const monthly = plan("monthly", 1n), grouped = plan("grouped", block);
    function shortfall(plan, month, stage, available, required) {
        const error = new Error("budget");
        error.details = { plan: plan.name, month: Number(month), stage, available: euros(available),
            required: euros(required), shortfall: euros(required - available) };
        throw error;
    }
    // Both alternatives start empty. A later contribution or resale cannot
    // fund an earlier ticket. Check monthly first on a shared purchase date.
    for (let month = 1n; month <= months; month++) {
        for (const p of [monthly, grouped]) {
            const available = p.cash + budget * scale;
            const due = month % p.interval === 0n;
            const shares = due ? p.shares : 0n, charge = due ? p.charge : 0n;
            const debit = shares * start * scale + charge;
            if (debit > available) shortfall(p, month, "purchase", available, debit);
            p.cash = available - debit;
            p.report.share_months += Number(shares * (months - month));
            p.report.schedule.push({
                month: Number(month), available: euros(available), quantity: Number(shares),
                commission: euros(charge), debit: euros(debit), cash_left: euros(p.cash),
                shares_held: Number(month / p.interval * p.shares)
            });
        }
    }
    for (const p of [monthly, grouped]) {
        if (p.cash + credit < 0n) shortfall(p, months, "sale", p.cash, -credit);
        p.report.cash_left = euros(p.cash);
        p.report.final_cash = euros(p.cash + credit);
    }
    const passive = {
        currency: "EUR", months: Number(months), monthly_budget: euros(budget * scale),
        capital: euros(months * budget * scale), cash_net: 0, savings: null, unavailable: "missing_dates_and_sourced_rate"
    };
    return {
        months: Number(months), monthly_quantity: Number(count), unit_price: euros(start * scale),
        monthly_budget: passive.monthly_budget, group_months: Number(block), max_wait_months: Number(block - 1n),
        quantity: Number(units), total_budget: passive.capital, gross_entry: euros(entry * scale), passive,
        monthly: monthly.report, grouped: grouped.report, cost_difference: euros(monthly.buy - grouped.buy)
    };
}

/* Optional ceilings for a fully paid purchase. A sale can require cash too:
 * its costs may exceed its entire proceeds. Compare alternative fills separately. */
function checkCoverage(base, exits, budget, lossLimit) {
    "use strict";
    const micro = x => {
        if (!Number.isFinite(x) || !Number.isSafeInteger(Math.round(x * 1e6))) throw new Error("range");
        return BigInt(Math.round(x * 1e6));
    };
    function amount(raw) {
        if (typeof raw !== "string" || raw.length > 13) throw new Error("ceiling");
        const match = /^(0|[1-9]\d{0,9})(?:[.,](\d{1,2}))?$/.exec(raw);
        if (!match) throw new Error("ceiling");
        const cents = BigInt(match[1]) * 100n + BigInt((match[2] || "").padEnd(2, "0"));
        if (cents > 100000000000n) throw new Error("ceiling");
        return cents * 10000n;
    }
    const euros = n => Number(n) / 1e6;
    const available = budget === "" ? null : amount(budget);
    const cap = lossLimit === "" ? null : amount(lossLimit);
    const extra = {}, losses = {};
    let largest = 0n;
    for (const [key, fill] of Object.entries(exits)) {
        const credit = Object.hasOwn(fill, "credit") ? micro(fill.credit) : micro(fill.value) - micro(fill.exit_commission);
        if (credit < 0n) {
            extra[key] = euros(-credit);
            if (-credit > largest) largest = -credit;
        }
        if (cap !== null && -micro(fill.net) > cap) losses[key] = euros(-micro(fill.net) - cap);
    }
    const required = micro(base.debit) + largest;
    return {
        extra, required: euros(required), exceeded_by: losses,
        shortfall: available === null ? null : euros(required > available ? required - available : 0n),
        zero_excess: cap === null ? null : euros(-micro(base.zero_value_net) > cap ? -micro(base.zero_value_net) - cap : 0n)
    };
}

if (typeof module !== "undefined" && module.exports) module.exports = { checkBelgian, checkBelgianFlat, checkCadence, checkCoverage, checkShock };
