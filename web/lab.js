/* Local-only controller. Navigation and share links contain known lesson names only. */
(function () {
    "use strict";
    const book = /*DATA*/null;
    const fr = document.documentElement.lang === "fr";
    const t = (a, b) => fr ? a : b;
    const get = id => document.getElementById(id);
    const value = id => get(id).value;
    const set = (id, x) => { get(id).textContent = x; };
    const ledger = get("ledger"), detail = get("detail");
    const recovery = paperRecovery(get, ["undo-reset", "undo-unit", "undo-close", "undo-holding"]);
    let seriesUnit = "EUR";
    const locale = t("fr-FR", "en-GB");
    const count = new Intl.NumberFormat(locale, { maximumFractionDigits: 6 });
    const decimals = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 6 });
    const sign = x => x < 0 ? "−" : x > 0 ? "+" : "";
    const num = (x, signed = false) => (signed ? sign(x) : x < 0 ? "−" : "") + decimals.format(Math.abs(x));
    const cash = (x, unit = "EUR", signed = false) => {
        const digits = decimals.format(Math.abs(x));
        const marker = signed ? sign(x) : x < 0 ? "−" : "";
        return marker + (unit === "EUR" ? t(digits + " €", "€" + digits) : digits + " " + unit);
    };
    const pct = (x, signed = false) => {
        if (x === null) return t("impossible à partir de zéro", "impossible from zero");
        if (x && Math.abs(x) < 0.000001) return (x < 0 ? "> −" : "< ") + num(0.000001) + " %";
        return (x === Number(x.toFixed(6)) ? "" : "≈ ") + num(x, signed) + t(" %", "%");
    };
    function factor(x) {
        if (x === null) return t("Aucune perte", "No losses");
        const rounded = Number(x.toFixed(6));
        if (x && !rounded) return "< " + num(0.000001);
        if (rounded === 1 && x !== 1) return x < 1 ? "< 1" : "> 1";
        return (rounded === x ? "" : "≈ ") + num(x);
    }
    const euro = x => cash(x, "EUR", true);
    const lessons = {
        flows: [t("Mon compte a augmenté. Ai-je gagné de l’argent ?", "My balance went up. Did I make money?"),
                t("Un dépôt change le solde. Retirez-le du calcul pour mesurer le résultat.",
                  "A deposit changes the balance. Take it out of the calculation to measure the result."), flows],
        trade: [t("À quel prix est-ce que je récupère ma mise ?", "What price covers all the costs I entered?"),
                t("Un stop peut être franchi sans vente à ce prix. Comparez les pertes possibles.",
                  "A stop can fill below its trigger price. Compare the two losses."), trade],
        cadence: [t("Combien coûtent mes achats réguliers ?", "What do regular purchases cost me?"),
                  t("Même budget, même cours et même revente. Seul le calendrier des achats change.",
                    "Same cash, price and final sale. Only the purchase dates change."), cadence],
        audit: [t("Mes gains résistent-ils aux frais ?", "Do my gains survive the fees?"),
                t("Regardez le net de chaque opération, puis retirez la meilleure pour tester le résultat.",
                  "Check each net result, then take out one best close to see how much it mattered."), audit],
        shock: [t("Si tout baisse ensemble, combien me reste-t-il ?", "What if my holdings fall together?"),
                t("Comparez le solde affiché au montant récupérable après la vente de chaque ligne. Les achats sont déjà payés.",
                  "Compare the displayed balance with net proceeds from selling each holding separately. Past purchases are already paid."), shock]
    };
    const pageTitle = document.title;
    let active = "flows";
    const page = t("lab.html", "lab-en.html"), other = t("lab-en.html", "lab.html");
    const archive = "https://github.com/Patate09/trade-replay-lab/blob/verificateur-frais/.agents/skills/trade-replay/references/";
    function el(name, content, cls) {
        const node = document.createElement(name);
        if (content !== undefined) node.textContent = content;
        if (cls) node.className = cls;
        return node;
    }
    function note(parent, text) { parent.append(el("p", text, "note")); }
    function link(parent, text, href) {
        const a = el("a", text + " ↗");
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        parent.append(a);
    }
    function section(name, labels, rows, parent = detail) {
        const group = el("div", undefined, "group");
        group.append(el("h3", name));
        const table = el("table");
        table.setAttribute("aria-label", name);
        const head = table.createTHead().insertRow();
        for (const label of labels) {
            const th = el("th", label);
            th.scope = "col";
            head.append(th);
        }
        const body = table.createTBody();
        for (const row of rows) {
            const tr = body.insertRow();
            const th = el("th", row[0]);
            th.scope = "row";
            tr.append(th);
            for (const x of row.slice(1)) tr.append(el("td", x));
        }
        const box = el("div", undefined, "scroll");
        box.setAttribute("tabindex", "0");
        box.setAttribute("role", "region");
        box.setAttribute("aria-label", name);
        box.append(table);
        group.append(box);
        parent.append(group);
        return group;
    }
    function evidence(...paragraphs) {
        const group = el("div", undefined, "group");
        group.append(el("h3", t("Hypothèses et sources", "Assumptions and sources")));
        for (const p of paragraphs) note(group, p);
        detail.append(group);
        return group;
    }
    function show(title, headline, conclusion, bars, entries) {
        set("out-title", title);
        set("number", headline);
        get("number").className = headline.length > 18 ? "small" : headline.length > 12 ? "mid" : "";
        set("conclusion", conclusion);
        const scale = Math.max(0.01, ...bars.map(x => Math.abs(x[1])));
        const picture = get("picture");
        for (const [label, amount, formatted] of bars) {
            const bar = el("div", undefined, "bar");
            const gauge = el("meter");
            gauge.setAttribute("aria-hidden", "true");
            gauge.min = 0;
            gauge.max = scale;
            gauge.value = Math.abs(amount);
            gauge.className = amount < 0 ? "loss" : "neutral";
            bar.append(el("span", label), gauge, el("strong", formatted));
            picture.append(bar);
        }
        const list = el("dl");
        for (const [label, result] of entries) {
            const row = el("div");
            row.append(el("dt", label), el("dd", result));
            list.append(row);
        }
        ledger.append(list);
    }
    const names = { Brussels: "Bruxelles", Lisbon: "Lisbonne", Germany: "Allemagne", Spain: "Espagne",
        Frankfurt: "Francfort", Finland: "Finlande", Austria: "Autriche", Vienna: "Vienne",
        Athens: "Athènes", "BME Spain": "Espagne (BME)" };
    function rowFor(id) { return book.rows.find(r => r.id === id); }
    function label(row) {
        if (!book.sources?.[row.source]?.provider) return row.id;
        return ((fr && row.source === "SAXO-BE") ? "Saxo Belgique" : book.sources[row.source].provider) + " · " + row.tier + " · " + (fr && names[row.market] || row.market);
    }
    function pricing(row) {
        const { commission_bps: bps, minimum_quote: min, brackets } = row.fee;
        if (brackets) return t("Courtage par tranches, à chaque opération.", "Fees vary by order size.");
        return t("Par ordre, ", "Per order, ") + pct(bps / 100) + t(" du montant, minimum ", " of value, minimum ") + cash(min) + ".";
    }
    function source(parent, row) {
        const ref = book.sources[row.source];
        const stamp = ref.effective_from ? t("effet ", "effective ") : t("édition ", "edition ");
        note(parent, label(row) + " · " + stamp + ref.dated + t(" · consulté le ", " · consulted ") + ref.consulted_on
            + t(" · fin inconnue · à revérifier, échéance de revue ", " · end unknown · verify terms, review due ") + ref.review_due + ".");
        link(parent, t("Barème officiel", "Official schedule"), ref.url);
        if (row.fee.brackets) {
            const box = el("details");
            box.append(el("summary", t("Voir les tranches", "Show fee bands")));
            for (const [limit, fixed, bps] of row.fee.brackets) {
                note(box, t("Jusqu’à ", "Up to ") + cash(limit) + " · " + cash(fixed)
                    + (bps ? t(" ou ", " or ") + pct(bps / 100) + t(" si supérieur", " if higher") : ""));
            }
            parent.append(box);
        }
    }

    function flows() {
        const unit = value("flow-currency");
        const amount = x => cash(x, unit), delta = x => cash(x, unit, true);
        const r = checkFlows({
            currency: unit, start: "2026-01-02", opening: value("opening"),
            rows: [{ date: "2026-01-30", value: value("mark"), flow: value("flow").replace(/^\+(?=\d)/, "") }, { date: "2026-02-27", value: value("closing"), flow: "0" }]
        });
        const [a, b] = r.rows;
        const words = r.flows < 0 ? t("retrait", "withdrawal") : t("versement", "deposit");
        show(t("Résultat hors versements et retraits", "Result excluding deposits and withdrawals"),
            delta(r.net), t("Le solde varie de ", "The balance changed by ") + delta(r.change) + t(", dont un ", ", including a ")
                + words + t(" de ", " of ") + amount(Math.abs(r.flows)) + ".",
            [[t("Solde au départ", "Opening"), r.opening, amount(r.opening)],
             [t("Après le flux", "After transfer"), a.closing, amount(a.closing)],
             [t("Solde final", "Closing"), r.closing, amount(r.closing)]],
            [[t("Avant le mouvement", "Before the transfer"), delta(a.net)],
             [t("Après le mouvement", "After the transfer"), delta(b.net)],
             [t("Résultat sur 56 jours", "Result over 56 days"), delta(r.net)]]);
        note(ledger, amount(r.closing) + " − " + amount(r.opening) + " − (" + delta(r.flows) + ") = " + delta(r.net));
        if (r.shortfall) note(ledger, t("Pour combler la perte sans nouveau flux ni coût, il manque ",
            "To close the loss without further flows or charges, the shortfall is ") + amount(r.shortfall) +
            " (" + pct(r.recovery_pct) + ").");
        note(ledger, r.cash.unavailable_at
            ? t("Impossible de financer le retrait avec les seules espèces de départ.",
                "Opening cash alone could not fund the withdrawal.")
            : t("Les mêmes flux en espèces, sans intérêt ni frais, laisseraient ",
                "The same flows held in cash with no interest or fees would leave ") + amount(r.cash.closing) + ".");
        const g = section(t("Chaque période séparément", "Each period separately"),
            [t("Date", "Date"), t("Départ", "Start"), t("Avant flux", "Pre-flow"), t("Flux", "Flow"), t("Fin", "End")],
            r.rows.map(row => [row.date, num(row.before), num(row.value), num(row.flow, true), num(row.closing)]));
        note(g, t("Valeurs en ", "Values in ") + unit + t(", déjà nettes des frais prélevés. Brut et frais inconnus. Le retrait ou l’apport intervient après la première évaluation.",
            ", after charges already taken. Gross and fees unknown. The transfer follows the first valuation."));
        const index = !r.total_loss && r.twr_pct < 0 && Math.round(r.twr_pct * 1e6) === -1e8
            ? "> −100 %" : pct(r.twr_pct, true);
        const draw = !r.total_loss && Math.round(r.max_drawdown_pct * 1e6) === 1e8
            ? "< 100 %" : pct(r.max_drawdown_pct);
        const z = section(t("Performance indépendante du montant versé", "Time-weighted performance"),
            [t("Mesure", "Measure"), t("Résultat", "Result")], [
                [t("Performance des deux périodes liées", "Linked two-period return"), index],
                [t("Repli maximal de l’indice aux dates observées", "Index drawdown at observed dates"), draw],
                [t("Hausse du dernier niveau jusqu’au sommet", "Rise from the last index level back to the peak"),
                 pct(r.index_recovery_pct)]
            ]);
        note(z, "(" + num(a.value) + " / " + num(a.before) + ") × (" + num(b.value) + " / " + num(b.before) +
            ") − 1 → " + index + ". " + t("Le retour au sommet de l’indice et le montant à récupérer dans le compte mesurent deux choses différentes.",
            "The index recovery and the money shortfall answer different questions."));
        const ref = evidence(t("Un seul flux extérieur le 30 janvier. Pas de conversion ni de fiscalité recalculée. Aucun taux d’épargne daté. Les variations entre deux observations sont inconnues.",
            "One external flow on January 30. No FX or tax recalculation. No dated savings rate. Changes between valuations are unknown."));
        link(ref, t("Méthode et limites", "Method and limits"), archive + "FLOWS.md");
    }

    // Preserve each field's existing instructions, including the scope of TOB.
    const tradeDescriptions = new Map();
    function tradeAlert(fields, message) {
        set("trade-alert", message);
        get("trade-alert").hidden = false;
        for (const id of fields) {
            const field = get(id), previous = field.getAttribute("aria-describedby");
            tradeDescriptions.set(field, previous);
            field.setAttribute("aria-invalid", "true");
            field.setAttribute("aria-describedby", previous ? previous + " trade-alert" : "trade-alert");
        }
    }

    function tradeAmount(id) {
        try {
            return insightMath().cents(value(id));
        } catch (error) {
            if (error.message !== "amount") throw error;
            return null;
        }
    }

    function afterLoss(plan) {
        if (!plan.later_loss) return "";
        return plan.recovery ? t(" Frais à nouveau couverts à ", " Costs covered again at ") +
            cash(plan.recovery.unit_price) + t(" par action.", " per share.")
            : t(" Aucun nouveau seuil trouvé dans le barème.", " No further break-even found in this schedule.");
    }
    function trade() {
        const row = rowFor(value("schedule"));
        const quantity = value("quantity"), price = value("price"), taxed = get("tob").checked;
        if (!/^[1-9]\d{0,8}$/.test(quantity)) throw new Error("quantity");
        const p = tradeAmount("price");
        if (!p) throw new Error("price");
        if (taxed && row.market !== "Brussels") throw new Error("scope");

        // Validate the purchase and the requested tax treatment independently.
        // A bad optional exit must never select a cheaper tax regime.
        const purchase = { quantity, unit_price: price, scope: true };
        const test = exit => checkFees(row, quantity, price, { exit });
        const { base, exits } = taxed ? checkBelgianFlat(row, purchase)
            : { base: checkFees(row, quantity, price), exits: { flat: test(price) } };
        const requested = get("risk").checked, issues = {};
        let odds;
        if (requested) {
            const x = tradeAmount("target"), y = tradeAmount("stop"), z = tradeAmount("gap");
            if (!x || x <= p) issues.target = t("L’objectif doit dépasser le prix d’achat.", "Target must exceed the entry price.");
            if (!y || y >= p) issues.stop = t("Le stop doit être positif et inférieur au prix d’achat.",
                "Stop must be positive and below the entry price.");
            if (!z || (y && z >= y)) issues.gap = t("Le prix après gap doit être positif et inférieur au stop.",
                "Gap fill must be positive and below the stop.");
            if (!Object.keys(issues).length) {
                const target = value("target"), stop = value("stop"), gap = value("gap");
                try {
                    if (taxed) {
                        const result = checkBelgian(row, { ...purchase, target, stop, gap });
                        Object.assign(exits, result.exits);
                        odds = result.two_outcomes;
                    } else {
                        Object.assign(exits, { target: test(target), stop: test(stop), gap: test(gap) });
                        const gain = exits.target.net, loss = -exits.stop.net;
                        odds = { gain, loss, rate: gain > 0 ? loss / (gain + loss) : null };
                    }
                } catch (error) {
                    // The purchase fits. Only the higher target can exceed its tariff.
                    if (error.message !== "range") throw error;
                    issues.target = t("L’objectif dépasse les limites du calcul ou du barème.",
                        "Target exceeds the calculation or fee schedule limits.");
                }
            }
        }
        const risk = requested && !Object.keys(issues).length;
        for (const id of ["funds", "cap"]) {
            if (value(id) !== "" && tradeAmount(id) === null) {
                issues[id] = (id === "funds" ? t("Disponible", "Available cash") : t("Perte tolérée", "Loss limit")) +
                    t(" · Entrez un montant positif ou nul au centime, ou laissez vide.",
                      " · Enter a nonnegative amount to cents, or leave blank.");
            }
        }
        const invalid = Object.keys(issues);
        const pause = requested && !risk
            ? t("Objectif, stop, gap et contrôle du budget suspendus.", "Target, stop, gap and budget checks paused.")
            : invalid.length ? t("Contrôle du budget et de la perte tolérée suspendu.", "Budget and loss limit checks paused.") : "";
        if (pause) tradeAlert(invalid, pause + " " + Object.values(issues).join(" "));
        const { flat, target: up, stop: down, gap: miss } = exits;
        const bars = risk ? [[t("Objectif à ", "Target at ") + cash(up.unit_price), up.net, euro(up.net)],
                      [t("Stop à ", "Stop at ") + cash(down.unit_price), down.net, euro(down.net)],
                      [t("Après gap à ", "After gap at ") + cash(miss.unit_price), miss.net, euro(miss.net)]] :
                     [[t("Même prix", "Flat"), flat.net, euro(flat.net)],
                      [t("Pas précédent", "Prior tick"), base.previous_tick.net, euro(base.previous_tick.net)],
                      [t("Au seuil", "At threshold"), base.at_break_even.net, euro(base.at_break_even.net)]];
        const title = taxed ? t("Seuil par action avec courtage et TOB", "Break-even per share with brokerage and TOB")
            : t("Seuil par action, courtage seul", "Break-even per share, brokerage only");
        show(title, cash(base.break_even_price),
            pct(base.rise_pct, true) + t(" de hausse, soit ", " rise, or ") + euro(base.rise_eur) +
            t(" au total. À prix inchangé, ", " in total. Unchanged, ") + euro(flat.net) + "." + (pause ? " " + pause : ""),
            bars, [[t("Débit à l’achat", "Entry debit"), cash(base.debit)],
                   [t("Crédit à prix inchangé", "Unchanged sale credit"), cash(base.unchanged_credit)],
                   [t("À zéro sans revente", "At zero without a sale"), euro(base.zero_value_net)]]);
        // Keep a warning about negative sale proceeds even with a paused budget.
        const cover = checkCoverage(base, exits, pause ? "" : value("funds"), pause ? "" : value("cap"));
        const labels = { flat: t("Inchangé", "Flat"), target: t("Objectif", "Target"), stop: "Stop", gap: "Gap" };
        const items = obj => Object.entries(obj).map(([k, x]) => labels[k] + " " + cash(x)).join(" · ");
        if (Object.keys(cover.extra).length) note(ledger,
            t("Les frais de ces ventes dépassent le produit de la vente. Espèces à ajouter au débit initial selon la sortie · ",
              "Sale charges exceed the proceeds. Additional cash beyond the initial debit by exit · ") +
              items(cover.extra) + ". " + t("Besoin total le plus élevé ", "Largest total cash need ") + cash(cover.required) + ".");
        if (cover.shortfall !== null) note(ledger,
            t("Budget de ", "Budget of ") + cash(Number(value("funds").replace(",", "."))) +
            t(" · Besoin pour les cas affichés ", " · Cash needed for the scenarios shown ") + cash(cover.required) +
            t(" · Manque ", " · Shortfall ") + cash(cover.shortfall) + ".");
        if (cover.zero_excess !== null) {
            const breaches = items(cover.exceeded_by);
            note(ledger, t("Perte tolérée ", "Loss limit ") + cash(Number(value("cap").replace(",", "."))) +
                (breaches ? t(" · Dépassement par sortie ", " · Excess loss by exit ") + breaches :
                    t(" · Aucun dépassement sur les reventes testées", " · No excess on the resales tested")) +
                t(". À zéro sans revente, dépassement ", ". At zero without a sale, excess ") + cash(cover.zero_excess) +
                t(". Cette limite n’est pas une protection.", ". This limit offers no protection."));
        }
        if (risk) note(ledger, t("Le stop est un seuil de déclenchement. La perte après ce gap peut encore être dépassée.",
            "A stop is a trigger. The loss can exceed this gap scenario."));
        if (base.later_loss) {
            const later = base.later_loss;
            set("threshold-warning", t("Le net repasse sous zéro à ", "Net falls below zero again at ") +
                cash(later.unit_price) + " (" + euro(later.net) + ")." + afterLoss(base));
            get("threshold-warning").hidden = false;
        }
        const rows = [[t("Inchangé", "Flat"), flat], [t("Centime précédent", "Prior cent"), base.previous_tick],
                      [t("Point mort", "Break-even"), base.at_break_even]];
        if (base.later_loss) rows.push([t("Retour en perte", "Loss again"), base.later_loss]);
        if (base.recovery) rows.push([t("Nouveau seuil", "Costs covered again"), base.recovery]);
        if (risk) rows.push([t("Objectif", "Target"), up], ["Stop", down], ["Gap", miss]);
        const g = section(t("Sorties possibles en euros", "Possible exits in euros"),
            [t("Sortie", "Exit"), t("Cours", "Price"), t("Brut", "Gross"), t("Courtage", "Brokerage"),
             ...(taxed ? ["TOB"] : []), t("Coûts", "Costs"), "Net"],
            rows.map(([name, v]) => [name, num(v.unit_price), num(v.gross, true),
                num(taxed ? v.commissions : v.costs), ...(taxed ? [num(v.tob)] : []), num(v.costs), num(v.net, true)]));
        note(g, t("Brut = quantité × (sortie − entrée). Net = brut − coûts des deux sens. ",
                  "Gross = shares × (exit − entry). Net = gross − both sides’ costs. ")
            + t("Achat de ", "Purchase of ") + count.format(base.quantity) + " × " + cash(base.unit_price)
            + " + " + cash(base.entry_commission) + (taxed ? " + " + cash(base.entry_tob) + " TOB" : "")
            + " = " + cash(base.debit) + ".");
        if (risk) note(g, t("Si les deux seules sorties sont l’objectif et le stop, sans gap ni autre sortie, ",
                  "With only target and stop exits, no gaps or other exits, ") +
            (odds.rate !== null
                ? t("seuil de réussite = ", "break-even win rate = ") + num(odds.loss) + " / (" + num(odds.gain)
                  + " + " + num(odds.loss) + ") ≈ " + pct(odds.rate * 100).replace("≈ ", "") + "."
                : odds.gain === 0 ? t("seul un objectif atteint à chaque fois équilibre le net.",
                  "only hitting the target every time breaks even.")
                : t("l’équilibre est impossible. Les deux sorties sont déficitaires.",
                    "break-even is impossible. Both exits lose money.")));
        const ref = evidence(t("Compte et cotation EUR au taux 1. Actions entières au comptant, pas de 0,01 €. Frais de marché, écart achat-vente, glissement et arrondis du courtier exclus. Horizon et taux d’épargne absents.",
            "EUR account and quotes at 1. Fully paid whole shares, €0.01 tick. Excludes market fees, spread, slippage and broker rounding. Horizon and savings rate missing."),
            taxed ? t("TOB sur quantité × prix exécuté hors courtage, séparément à l’achat et à la vente, même en perte. Taux de 0,35 % depuis le 08/01/2018, plafond de 1 600 € depuis le 01/01/2017. Demi-centime arrondi vers le haut. Avant impôt et retenue éventuelle sur les plus-values et autres impôts.",
                "Belgian TOB applies to shares × fill price before commission at purchase and sale, even at a loss. Rate of 0.35% from 2018-01-08, capped at €1,600 from 2017-01-01. Half cents round up. Before capital gains tax, possible withholding and other taxes.")
                : t("Courtage seul. TOB et tous les impôts exclus. Fiscalité personnelle inconnue.",
                    "Brokerage only. TOB and all other taxes excluded. Personal tax status unknown."));
        source(ref, row);
        if (taxed) link(ref, t("Code belge, vérifié le 22/12/2026", "Belgian code, checked 2026-12-22"),
            "https://www.ejustice.just.fgov.be/eli/loi/1927/03/02/1927030201/justel");
        link(ref, t("Stop et exécution · SEC 2026-08-18", "Stops and fills · SEC 2026-08-18"),
            "https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-15");
    }

    function cadence() {
        const row = rowFor(value("schedule"));
        const r = checkCadence(row, { monthly_quantity: value("units"), unit_price: value("fixed"),
            months: value("months"), monthly_budget: value("budget"), group_months: value("block") });
        const { monthly: m, grouped: b, cost_difference: spread } = r;
        const month = t("Mensuel", "Monthly"), group = t("Groupé", "Grouped");
        const both = [[month, m], [group, b]];
        const price = plan => plan.break_even_price ? cash(plan.break_even_price) : t("Hors barème", "Outside schedule");
        show(t("Écart de courtage à cours fixe", "Fee difference at a fixed price"), cash(Math.abs(spread)),
            (spread === 0 ? t("Même courtage.", "Equal brokerage.")
                : spread > 0 ? t("Le rythme mensuel coûte plus cher.", "Monthly purchases cost more.")
                : t("Le rythme groupé coûte plus cher.", "Grouped purchases cost more."))
                + t(" Certains achats sont décalés de ", " Some purchases are delayed by ")
                + (r.max_wait_months === 1 ? t("1 mois.", "1 month.") : t("1 à ", "1 to ") + r.max_wait_months + t(" mois.", " months.")),
            both.map(([name, plan]) => [name, plan.costs, cash(plan.costs)]),
            [[t("Versements au total", "Total contributions"), cash(r.total_budget)],
             [t("Actions avant la revente", "Shares before resale"), count.format(r.quantity)],
             [t("Solde final mensuel", "Final cash, monthly"), cash(m.final_cash)],
             [t("Solde final groupé", "Final cash, grouped"), cash(b.final_cash)]]);
        note(ledger, t("Un prix différent à la date d’achat peut annuler l’écart ou rendre un calendrier impossible.",
            "A different price on a purchase date can erase the difference or leave a cash shortfall."));
        const g = section(t("Une revente au même prix pour chaque scénario", "One flat-price sale per scenario"),
            [t("Rythme", "Plan"), t("Achats", "Buys"), t("Brut", "Gross"), t("Coûts", "Costs"), "Net", t("Seuil unitaire", "Break-even")],
            both.map(([name, plan]) => [name, plan.orders + " × " + cash(plan.commission_per_order),
                  cash(plan.gross), cash(plan.costs), euro(plan.net), price(plan)]));
        note(g, t("Coûts = nombre d’achats × courtage par achat + revente unique de ",
            "Costs = purchase count × fee per purchase + one final sale fee of ") + cash(m.exit_commission) + ".");
        for (const [name, plan] of both) {
            let text = name + t(" · À zéro sans revente ", " · At zero without a sale ") + euro(plan.zero_value_net) + ".";
            if (plan.break_even_price) {
                text += " " + cash(plan.previous_tick.unit_price) + " → " + euro(plan.previous_tick.net) + " net. "
                    + price(plan) + " → " + euro(plan.at_break_even.net) + " net (" + euro(plan.rise_eur) + ", " + pct(plan.rise_pct, true) + ").";
            }
            if (plan.later_loss) text += t(" Nouvelle perte à ", " Loss again at ") + cash(plan.later_loss.unit_price) +
                " (" + euro(plan.later_loss.net) + ")." + afterLoss(plan);
            note(g, text);
        }
        const history = el("details");
        history.append(el("summary", t("Vérifier chaque mois", "Check every month")));
        const schedule = section(t("Ordres et solde avant la revente, en euros", "Orders and cash before sale, in euros"),
            [t("Mois", "Month"), t("Qté mensuelle", "Monthly qty"), t("Solde", "Cash"),
             t("Qté groupée", "Grouped qty"), t("Solde", "Cash")],
            m.schedule.map((a, i) => [a.month, a.quantity, num(a.cash_left),
                b.schedule[i].quantity, num(b.schedule[i].cash_left)]));
        history.append(schedule);
        g.append(history);
        const ref = evidence(t("Hypothèses constantes, sans réinvestissement. Les mêmes versements en espèces, sans frais ni rémunération, donnent ",
            "Constant assumptions, no reinvestment. The same contributions in cash without fees or interest give ") + cash(r.total_budget) + ". "
            + t("Il manque les dates et un taux d’épargne sourcé.", "Dates and a sourced savings rate are missing."),
            t("Compte et cotation EUR au taux 1. Pas de 0,01 €. Courtage seul. Fiscalité inconnue. TOB, autres taxes, écart de cotation et glissement exclus.",
              "EUR account and quotes at 1. €0.01 tick. Brokerage only. Tax status unknown. Excludes TOB, other taxes, spread and slippage."));
        source(ref, row);
        link(ref, t("Méthode et limites", "Method and limits"), archive + "CADENCE.md");
    }

    function shock() {
        const row = rowFor(value("schedule"));
        const positions = Array.from(get("holdings").children, line => ({
            quantity: line.children[1].value, current: line.children[2].value, shocked: line.children[3].value
        }));
        const inputs = { cash: value("free-cash"), positions };
        if (value("shock-cap") !== "") {
            inputs.basis = value("shock-base");
            inputs.loss_limit = value("shock-cap");
        }
        const r = checkShock(row, inputs);
        const now = r.current, after = r.shocked;
        const names = [t("Au cours actuel", "Current prices"), t("Après le choc", "After the shock")];
        const unavailable = now.cash_shortfall > 0 || after.cash_shortfall > 0;
        const explanation = [
            [t("Solde affiché au départ", "Displayed starting balance"), cash(now.gross)],
            [t("Baisse depuis ce solde", "Drop from displayed balance"), cash(r.displayed_loss)],
            [t("Écart depuis le net actuel", "Loss from current net"), cash(r.liquidation_loss)]
        ];
        let summary = t("Écart de ", "Difference of ") + cash(r.displayed_loss) +
            t(" avec le solde brut affiché. ", " from the displayed gross balance. ");
        if (r.limit) {
            const l = r.limit;
            const basis = l.basis === "liquidation" ? t("net actuel", "current net") : t("brut affiché", "displayed gross");
            explanation.push([t("Limite depuis le ", "Limit from ") + basis, cash(l.loss_limit)]);
            summary = t("Depuis le ", "From ") + basis + t(", perte de ", ", loss of ") + cash(l.loss) + ". ";
            if (l.loss < 0) summary = t("Le net augmente de ", "Net proceeds rise by ") + cash(-l.loss)
                + t(" car les frais baissent. ", " because fees fall. ");
            const ceiling = cash(l.loss_limit);
            if (l.excess) summary += t("Limite de ", "The ") + ceiling
                + t(" dépassée de ", " limit is exceeded by ") + cash(l.excess) + ".";
            else if (l.remaining === 0) summary += t("Limite atteinte à ", "At the limit of ") + ceiling + ".";
            else if (!unavailable) summary += cash(l.remaining)
                + t(" avant la limite de ", " left before the limit of ") + ceiling + ".";
        }
        if (unavailable) summary = t("Solde théorique. Il manque des espèces si les débits passent en premier. ",
            "Theoretical balance. Insufficient cash if debits settle first. ") + summary;
        show(t("Reste après le choc et les frais", "Left after the shock and fees"), cash(after.net), summary,
            [[t("Net actuel", "Current net"), now.net, cash(now.net)],
             [t("Après choc", "Shocked net"), after.net, cash(after.net)],
             [t("Titres à zéro", "Shares at zero"), r.cash, cash(r.cash)]], explanation);

        const table = section(t("Deux reventes possibles, en euros", "Two alternative resales, in euros"),
            [t("Hypothèse", "Scenario"), t("Brut avec espèces", "Gross with cash"), t("Courtage", "Brokerage"), "Net"],
            [now, after].map((s, i) => [names[i], num(s.gross), num(s.commission), num(s.net)]));
        note(table, t("Chaque scénario inclut une seule fois les ", "Each scenario includes the same ") + cash(r.cash)
            + t(" d’espèces disponibles. Aucun achat passé à déduire. ", " of available cash once. Past purchases are already paid. ")
            + cash(now.net) + " − " + cash(after.net) + " = " + cash(r.liquidation_loss)
            + t(" depuis le net actuel. ", " from current net. ") + cash(now.gross) + " − " + cash(after.net)
            + " = " + cash(r.displayed_loss) + t(" depuis le brut affiché.", " from displayed gross."));
        if (r.positions.some(p => p.liquidation_loss < 0)) note(table, t(
            "Une perte négative signifie que le courtage diminue plus que la valeur de la ligne. Vérifiez le palier ou l’absence de vente à zéro.",
            "A negative loss means fees fell more than the holding’s value. Check the fee step or a zero write-off without a sale."));
        const rows = r.positions.flatMap((position, i) => [position.current, position.shocked].map((side, j) => [
            (i + 1) + " · " + names[j], count.format(position.quantity) + " × " + num(side.unit_price),
            num(side.value), num(side.commission), num(side.credit),
            j === 0 ? "—" : num(position.liquidation_loss)
        ]));
        const items = section(t("Combien pèse chaque ligne ?", "How much does each holding contribute?"),
            [t("Ligne", "Holding"), t("Quantité × cours", "Shares × price"), t("Brut", "Gross"),
             t("Courtage", "Brokerage"), t("Crédit", "Credit"), t("Perte depuis le net", "Loss from net")], rows);
        note(items, t("Montants en euros. Le crédit vaut le brut moins le courtage. Un crédit négatif demande des espèces. Une ligne à zéro ne rapporte rien et ne déclenche aucune vente.",
            "Amounts in euros. Credit equals gross less commission. Negative credit requires cash. Worthless holdings have no proceeds and no sale."));
        if (now.cash_required || after.cash_required) {
            const funding = section(t("Espèces à prévoir avant encaissements", "Cash needed before proceeds"),
                [t("Hypothèse", "Scenario"), t("Débits", "Debits"), t("Manque au départ", "Starting shortfall"),
                 t("Déficit final", "Final shortfall")],
                [now, after].map((s, i) => [names[i], cash(s.cash_required), cash(s.cash_shortfall), cash(s.final_shortfall)]));
            note(funding, t("Les débits sont déjà déduits du net. Le manque au départ suppose que tous les débits arrivent avant les encaissements.",
                "Debits are already included in the net. The initial shortfall assumes all debits settle before any proceeds."));
        }
        const ref = evidence(
            r.passive ? t("Comparaison instantanée. Le net courant conservé en espèces sans intérêt ni frais reste à ",
                "Instant comparison. Current net held as cash without fees or interest stays at ") + cash(r.passive.capital) + "." :
                t("Net courant négatif. Aucun capital positif à comparer.", "Current net is negative. No positive amount for a cash comparison."),
            t("Choc fictif simultané. Actions entières en ligne au comptant. Un ordre de vente par ligne à cours positif. EUR/EUR au taux 1. Pas de 0,01 €. Fiscalité inconnue. TOB, autres taxes, écart de cotation et glissement exclus. La limite ne protège pas contre une perte plus grande.",
              "Simultaneous fictional shock. Fully paid whole shares online. One sale for each positive-price holding. EUR/EUR at 1. €0.01 tick. Tax status unknown. Excludes Belgian transaction tax, other taxes, spread and slippage. A loss limit cannot prevent a larger loss."));
        source(ref, row);
        link(ref, t("Méthode et limites", "Method and limits"), archive + "SHOCK.md");
    }

    function audit() {
        const currency = value("audit-currency");
        seriesUnit = currency;
        const delta = x => cash(x, currency, true), amount = x => cash(x, currency);
        const closes = Array.from(get("closes").children, line => ({
            gross: line.children[1].value.replace(/^\+(?=\d)/, ""), costs: line.children[2].value
        }));
        const inputs = { currency, closes };
        if (value("cut")) inputs.split_after = Number(value("cut"));
        if (value("extra") !== "") inputs.extra_cost_per_close = value("extra");
        const r = checkAudit(inputs);
        const share = x => x + "/" + r.count;
        const useDemo = currency === "EUR" && closes.length === book.audit.length && r.rows.every(
            (v, i) => v.gross === Number(book.audit[i][0]) && v.costs === Number(book.audit[i][1]));
        show(t("Résultat net cumulé", "Total net result"), delta(r.net),
            t("Clôtures positives avant frais ", "Positive closes before costs ") + share(r.positive_gross)
            + t(", après frais ", ", after costs ") + share(r.positive_net) + ".",
            [[t("Brut", "Gross"), r.gross, delta(r.gross)],
             [t("Coûts", "Costs"), -r.costs, delta(-r.costs)],
             ["Net", r.net, delta(r.net)]],
            [[t("Meilleur net", "Best net close"), delta(r.best_net)],
             [t("Sans cette clôture", "Without that close"), delta(r.net_without_best)],
             [t("Repli maximal du net", "Largest net drawdown"), amount(r.max_drawdown)],
             [t("Pertes consécutives au maximum", "Longest losing streak"), r.longest_loss_streak]]);
        if (r.depends_on_best) note(ledger, t("Retirer une seule meilleure clôture suffit à effacer le surplus net.",
            "Removing one best close erases the net surplus."));
        if (r.stress) note(ledger, t("En ajoutant ", "Adding ") + amount(r.stress.extra_cost_per_close)
            + t(" de frais à chaque clôture, il reste ", " to each close leaves ") + delta(r.stress.net) + " net.");
        if (r.small_sample || (r.split && (r.split.initial.small_sample || r.split.control.small_sample))) {
            note(ledger, t("Échantillon réduit. Les fréquences observées ne prédisent pas la suite.",
                "Small sample. Observed counts cannot predict future outcomes."));
        }
        const g = section(t("Du brut au net", "From gross to net") + " · " + currency,
            ["#", t("Brut", "Gross"), t("Coûts", "Costs"), "Net", t("Net cumulé", "Running net"), t("Repli", "Drawdown")],
            r.rows.map((v, i) => [i+1, num(v.gross, true), num(v.costs), num(v.net, true), num(v.cumulative_net, true), num(v.drawdown)]));
        note(g, t("Somme des bruts − somme des coûts", "Total gross − total costs") + " = " +
            amount(r.gross) + " − " + amount(r.costs) + " = " + amount(r.net) + ".");
        if (r.split) {
            const { initial, control } = r.split;
            const split = section(t("Deux groupes, chacun repart de zéro", "Two groups, each starting at zero"),
                [t("Groupe", "Group"), t("Clôtures", "Closes"), "Net", t("Repli maximal", "Max drawdown")],
                [[t("Initial", "First"), initial.count, delta(initial.net), amount(initial.max_drawdown)],
                [t("Contrôle", "Control"), control.count, delta(control.net), amount(control.max_drawdown)]]);
            note(split, t("Fixez la coupure avant de regarder les résultats. Un découpage choisi après coup peut tromper.",
                "Pick the split before seeing results. A split chosen afterwards can mislead."));
        }
        const f = section(t("Vérification de la série", "Check the series"),
            [t("Mesure", "Measure"), t("Résultat", "Result")],
            [[t("Moyenne nette par clôture", "Mean net per close"), amount(r.mean_net)],
             [t("Écart-type descriptif sur n", "Population standard deviation"), amount(r.net_stddev)],
             [t("Somme des gains nets / pertes nettes absolues", "Sum of net gains / absolute net losses"),
              factor(r.profit_factor)],
             [t("Résultats nuls", "Ties"), r.ties]]);
        if (r.net > 0) note(f, t("Un surcoût uniforme par clôture de ", "An extra charge per close of ") +
            amount(r.net) + " / " + r.count + " ≈ " + amount(r.extra_cost_to_erase_per_close) +
            t(" efface le surplus.", " erases the surplus."));
        const ref = evidence(t("Opérations successives sans capitalisation. Le repli est la baisse du net cumulé depuis son sommet aux seules clôtures. Pas de mesure des pertes entre ces dates.",
            "Consecutive trades with no compounding. Drawdown is the fall from a running net peak at closes only. No measure of losses between closes."),
            t("Coûts déclarés pour les deux sens dans la même devise. Aucune taxe ou conversion ajoutée. Pas de comparaison d’épargne sans capital, dates et taux sourcé.",
              "Declared round-trip costs in one currency. No additional tax or conversion. A savings comparison needs capital, dates and a sourced rate."));
        if (useDemo) {
            note(ref, t("Exemple sur 10 actions achetées 50 € puis revendues à 50,20 €, 51 €, 49 € ou 50,40 €. Chaque aller-retour comporte 2 € de courtage par sens, hors taxes, glissement et autres frais.",
                "Example with 10 shares at €50 and separate exits at €50.20, €51, €49 or €50.40. Each round trip includes €2 brokerage per side, excluding tax, slippage and other costs."));
            source(ref, rowFor(book.example));
        }
        link(ref, t("Méthode et limites", "Method and limits"), archive + "AUDIT.md");
    }

    function errorText(error) {
        const d = error.details;
        if (error.message === "budget" && d) {
            const title = d.plan === "monthly" ? t("Mensuel", "Monthly") : t("Groupé", "Grouped");
            return title + t(" · Mois ", " · Month ") + d.month +
                (d.stage === "sale" ? t(" · revente", " · sale") : t(" · achat", " · purchase")) +
                " · " + cash(d.available) + t(" disponibles pour ", " available, ") + cash(d.required) +
                t(" requis. Il manque ", " required. Shortfall ") + cash(d.shortfall) + ".";
        }
        const codes = {
            positions: t("Indiquez de 1 à 12 lignes. Un prix après choc doit être compris entre zéro et le cours actuel.",
                "Use 1 to 12 holdings. Each shocked price must be between zero and the current price."),
            ceiling: t("Vérifiez le budget et la perte tolérée. Chacun doit être positif ou nul, au centime, ou vide.",
                "Check the budget and loss limit. Use a zero or positive amount to cents, or leave blank."),
            levels: t("Vérifiez les prix. L’objectif doit dépasser l’entrée. Le stop est sous l’entrée et le prix après gap est entre zéro et le stop.",
                "Check the prices. Target must exceed entry. Stop must be below entry and the gap price between zero and stop."),
            scope: t("Cette taxe exige le cas décrit à Bruxelles. Vérifiez la place ou décochez la case pour le courtage seul.",
                "This tax requires the stated Brussels case. Check the venue or untick for brokerage only."),
            tariff: t("Vérifiez le tarif et la place.", "Check the schedule and venue."),
            periods: t("Choisissez entre 2 et 20 mois. La durée doit être divisible par la taille du groupe (au moins 2 mois).",
                "Use 2 to 20 months. The group must cover at least 2 months and divide the whole period."),
            quantity: t("Indiquez un nombre entier positif d’actions.", "Use a positive whole share count."),
            split: t("La coupure doit laisser au moins une opération de chaque côté.", "Leave at least one close on each side."),
            range: t("Le prix, le total ou le seuil dépasse les limites du calcul ou du barème.",
                     "The price, value or threshold is outside the calculation or schedule."),
            restart: t("Vérifiez le retrait. Le solde doit rester positif avant la dernière période. Recommencez séparément après un solde nul.",
                "Check withdrawals. The balance must stay positive until the last period. Start a new series after zero.")
        };
        return Object.hasOwn(codes, error.message) ? codes[error.message] :
            t("Vérifiez les montants. Remplissez chaque champ requis, avec deux décimales au plus et sans séparateur de milliers.",
              "Check amounts. Fill every required field with up to two decimals and no thousands separator.");
    }
    function clear() {
        for (const id of ["picture", "ledger", "detail"]) get(id).replaceChildren();
        for (const id of ["out-title", "number", "conclusion"]) set(id, "");
        for (const id of ["threshold-warning", "trade-alert"]) {
            get(id).hidden = true;
            set(id, "");
        }
        for (const [field, previous] of tradeDescriptions) {
            field.removeAttribute("aria-invalid");
            if (previous === null) field.removeAttribute("aria-describedby");
            else field.setAttribute("aria-describedby", previous);
        }
        tradeDescriptions.clear();
    }
    function render() {
        clear();
        get("workshop").classList.remove("incomplete");
        get("levels").hidden = !get("risk").checked;
        detail.hidden = ledger.hidden = false;
        try {
            const row = rowFor(value("schedule"));
            set("terms", row && row.fee ? pricing(row) : "");
            if (active === "trade" && !row?.fee) throw new Error("tariff");
            lessons[active][2]();
        } catch (error) {
            clear();
            detail.hidden = ledger.hidden = true;
            get("workshop").classList.add("incomplete");
            set("out-title", t("Calcul suspendu", "Calculation paused"));
            let message = errorText(error);
            if (active === "trade") {
                const fields = { quantity: ["quantity"], price: ["price"], tariff: ["schedule"],
                    scope: ["schedule", "tob"], range: ["quantity", "price"] };
                if (error.message === "price") message = t("Indiquez un prix d’achat positif, au centime.",
                    "Enter a positive purchase price to cents.");
                tradeAlert(fields[error.message] || [], message);
            }
            set("conclusion", message);
        }
    }
    // Preserve the exact input strings (including incomplete amounts). Rebuild
    // the dynamic choices before restoring them, then price the result again.
    function beforeReplacement(focus) {
        const scope = get("fields-" + active);
        const rowBox = active === "audit" ? get("closes") : active === "shock" ? get("holdings") : null;
        const rows = rowBox ? Array.from(rowBox.children) : [];
        const fields = Array.from(scope.querySelectorAll("input, select"), field =>
            ({field, raw: field.id === "audit-currency" ? seriesUnit : field.value, checked: field.checked}));
        const panels = Array.from(scope.querySelectorAll("details"), panel => [panel, panel.open]);
        const schedule = value("schedule");
        return () => {
            if (rowBox) rowBox.replaceChildren(...rows);
            if (active === "audit") cuts();
            if (active === "shock") updateHoldings();
            for (const {field, raw, checked} of fields) {
                field.value = raw;
                if (field.type === "checkbox") field.checked = checked;
            }
            for (const [panel, open] of panels) panel.open = open;
            if (Object.hasOwn(selected, active)) {
                selected[active] = schedule;
                get("schedule").value = schedule;
            }
            render();
            get(focus).focus();
        };
    }
    function resetInputs() {
        const fields = get("fields-" + active);
        for (const input of fields.querySelectorAll("input")) {
            input.value = input.defaultValue;
            if (input.type === "checkbox") input.checked = input.defaultChecked;
        }
        for (const box of fields.querySelectorAll("details")) box.open = false;
        if (Object.hasOwn(selected, active)) get("schedule").value = book.example;
        if (active === "shock") resetHoldings();
        if (active === "flows") get("flow-currency").value = "EUR";
        if (active === "audit") {
            get("audit-currency").value = "EUR";
            fillCloses(book.audit);
            get("cut").value = "2";
        }
        render();
    }
    function addClose(gross = "", costs = "") {
        const n = get("closes").children.length + 1;
        if (n > 20) return;
        const line = el("div", undefined, "audit-line");
        line.append(el("span", n));
        for (const [label, amount, mode] of [[t("Brut", "Gross"), gross, "text"],
                                            [t("Coûts", "Costs"), costs, "decimal"]]) {
            const input = el("input");
            input.type = "text";
            input.autocomplete = "off";
            input.inputMode = mode;
            input.value = fr ? amount.replace(".", ",") : amount;
            input.setAttribute("aria-label", label + " " + n);
            line.append(input);
        }
        get("closes").append(line);
    }
    function cuts() {
        const n = get("closes").children.length, cut = get("cut"), old = cut.value;
        cut.replaceChildren(new Option(t("Aucune coupure", "No split"), ""));
        for (let i = 1; i < n; i++) cut.add(new Option(t("Après la clôture ", "After close ") + i, String(i)));
        cut.value = old && +old < n ? old : "";
        get("add").disabled = n >= 20;
        get("remove").disabled = n <= 1;
    }
    function fillCloses(list) {
        get("closes").replaceChildren();
        for (const [gross, costs] of list) addClose(gross, costs);
        cuts();
    }
    function updateHoldings() {
        const size = get("holdings").children.length;
        get("drop-line").disabled = size <= 1;
        get("add-line").disabled = size >= 12;
    }
    function addHolding(quantity = "", current = "", shocked = "") {
        const n = get("holdings").children.length + 1;
        if (n > 12) return;
        const line = el("div", undefined, "hold-line");
        line.append(el("span", n));
        for (const [label, raw, mode] of [[t("Quantité", "Shares"), quantity, "numeric"],
                                          [t("Cours actuel", "Current price"), current, "decimal"],
                                          [t("Après choc", "After shock"), shocked, "decimal"]]) {
            const field = el("input");
            field.type = "text";
            field.autocomplete = "off";
            field.inputMode = mode;
            field.value = fr ? raw.replace(".", ",") : raw;
            field.setAttribute("aria-label", label + t(" · ligne ", " · holding ") + n);
            line.append(field);
        }
        get("holdings").append(line);
        updateHoldings();
    }
    function resetHoldings() {
        get("holdings").replaceChildren();
        for (const values of book.holdings) addHolding(...values);
        get("shock-base").value = "liquidation";
    }
    get("add-line").addEventListener("click", () => {
        recovery.discard();
        addHolding();
        render();
        get("holdings").lastElementChild.children[1].focus();
    });
    get("drop-line").addEventListener("click", () => {
        const rows = get("holdings");
        if (rows.children.length <= 1) return;
        const removed = rows.lastElementChild;
        removed.remove();
        updateHoldings();
        render();
        recovery.offer("undo-holding", () => {
            rows.append(removed);
            updateHoldings();
            render();
            removed.children[1].focus();
        });
        if (get("drop-line").disabled) get("undo-holding").focus();
    });
    resetHoldings();
    const selected = { trade: book.example, cadence: book.example, shock: book.example };
    // Fixed exercises only. Changing a price, currency or budget never changes
    // this text. There is deliberately no link that sends a question to a service.
    // A fixed public exercise. Never import or overwrite the workshop's inputs.
    const centButtons = ["cent-less", "cent-even", "cent-more"];
    function illustrateCent(index) {
        const row = rowFor("BOLERO-DE");
        const origin = get("cent-source");
        if (!origin.children.length && row && book.sources[row.source]) {
            source(origin, row);
            set("cent-date", t("édition ", "edition ") + book.sources[row.source].dated);
        }
        get("cent-error").hidden = true;
        let base, above, prior;
        try {
            base = checkFees(row, "1", "990");
            above = checkFees(row, "1", "990", {exit: "1000.01"});
            // Refuse to show the lesson if a future catalogue no longer supports it.
            if (!origin.children.length || !book.sources[row.source].dated || row.market !== "Germany" ||
                row.tier !== "Standard" || !base.recovery || base.previous_tick?.net !== -0.01 ||
                base.break_even_price !== 1000 || base.at_break_even.net !== 0 ||
                base.later_loss?.unit_price !== above.unit_price || above.net >= 0) throw new Error("step");
            const tick = Math.round(base.recovery.unit_price * 100) - 1;
            prior = checkFees(row, "1", "990", {exit: (tick / 100).toFixed(2)});
            if (prior.net >= 0 || prior.unit_price <= above.unit_price) throw new Error("recovery");
        } catch {
            get("cent-example").hidden = true;
            get("cent-error").hidden = false;
            return;
        }
        const exits = [base.previous_tick, base.at_break_even, above];
        const sale = exits[index];
        const prices = get("cent-prices");
        if (!prices.children.length) {
            section(t("Cinq prix de revente en euros", "Five sale prices in euros"),
                [t("Prix", "Price"), t("Brut", "Gross"), t("Frais d’achat", "Buy fee"), t("Frais de vente", "Sale fee"), "Net"],
                [...exits, prior, base.recovery].map(x => [num(x.unit_price), num(x.gross, true),
                    num(base.entry_commission), num(x.exit_commission), num(x.net, true)]), prices);
        }
        centButtons.forEach((id, i) => get(id).setAttribute("aria-pressed", String(index === i)));
        ["cent-low", "cent-mid", "cent-high"].forEach((id, i) => set(id, cash(exits[i].unit_price)));
        set("cent-net", euro(sale.net));
        get("cent-net").classList.toggle("loss", sale.net < 0);
        const fee = cash(base.at_break_even.exit_commission);
        const why = [
            t("il manque un centime pour couvrir les frais.", "you are one cent short of covering both fees."),
            t("les deux frais sont juste couverts. Essayez un centime de plus.",
              "the gain just covers both fees. Try one cent more."),
            t("le courtage de vente passe de ", "the sale fee jumps from ") + fee +
                t(" à ", " to ") + cash(above.exit_commission) + "."
        ];
        set("cent-why", t("À ", "At ") + cash(sale.unit_price) + ", " + why[index]);
        set("cent-gross", euro(sale.gross));
        set("cent-buy", cash(base.entry_commission));
        set("cent-sell", cash(sale.exit_commission));
        set("cent-math", cash(sale.gross) + " − " + cash(sale.costs) + " = " + euro(sale.net));
        const rise = decimals.format(Number(base.rise_pct.toFixed(4)));
        set("cent-first", t("Premier point mort à ", "First break-even at ") + cash(base.break_even_price) +
            " (" + euro(base.rise_eur) + ", ≈ +" + rise + t(" %).", "%).") +
            t(" Un centime de plus suffit à repasser en perte.", " Another cent turns that into a loss.") + afterLoss(base));
        set("cent-risk", t("Débit initial ", "Entry debit ") + cash(base.unit_price) + " + " +
            cash(base.entry_commission) + " = " + cash(base.debit) +
            t(". À prix inchangé, ", ". At an unchanged price, ") + euro(base.unchanged_net) +
            t(". À zéro sans revente, ", ". At zero without a sale, ") + euro(base.zero_value_net) + ".");
        get("cent-example").hidden = false;
    }
    centButtons.forEach((id, index) => get(id).addEventListener("click", () => illustrateCent(index)));

    const reboundButtons = ["rebound-ten", "rebound-two"];
    function illustrateRebound(count) {
        const prices = get("rebound-prices"), origin = get("rebound-source");
        get("rebound-review").hidden = true;
        // Only a fixed sample may follow a language change, never editor content.
        get("language").href = "./" + other + (count === 2 ? "#rebound-pair" : "#rebound");
        prices.replaceChildren();
        origin.replaceChildren();
        try {
            // This lesson is tied to one reviewed schedule, never the active editor.
            const row = rowFor("SAXO-BE-BRU-BRONZE"), ref = book.sources?.[row?.source];
            const today = new Date().toISOString().slice(0, 10);
            const validDate = day => typeof day === "string" && /^\d{4}-\d\d-\d\d$/.test(day) &&
                new Date(day + "T00:00:00Z").toISOString().slice(0, 10) === day;
            if (![10, 2].includes(count) || !ref || row.source !== "SAXO-BE" || row.market !== "Brussels" ||
                row.tier !== "Bronze" || row.quote !== "EUR" || row.fee.minimum_quote !== 2 ||
                row.fee.commission_bps !== 8 || ref.provider !== "Saxo Belgium" ||
                ref.url !== "https://www.home.saxo/-/media/documents/regional/fr-be/liste-des-tarifs-negocier.pdf?revision=0e03e61d-fc44-405b-b811-b7d62c5b9205" ||
                ref.effective_from !== "2025-10-01" || ref.dated !== ref.effective_from ||
                ref.edition !== ref.dated || ref.effective_until !== null ||
                !validDate(ref.consulted_on) || !validDate(ref.review_due) ||
                ref.consulted_on < ref.dated || today < ref.consulted_on || ref.review_due <= ref.consulted_on) {
                throw new Error("schedule");
            }
            // A review reminder is not proof of expiry. Keep this dated example clearly marked.
            get("rebound-review").hidden = today < ref.review_due;
            const qty = String(count), move = {move_pct: -20};
            const base = checkFees(row, qty, "50");
            const low = checkFees(row, qty, "50", move);
            const flat = checkFees(row, qty, "50", {exit: "50"});
            const rise = checkRebound(row, qty, "50", move);
            const prior = base.previous_tick, end = base.at_break_even;
            const sales = [low, flat, prior, end];
            if (rise.state !== "below" || rise.from_price !== low.unit_price || low.unit_price !== 40 ||
                base.entry_commission !== 2 || sales.some(s => s.exit_commission !== 2 || s.costs !== 4) ||
                flat.net !== -4 || rise.to_price !== end.unit_price || rise.at_price !== 0 || end.net !== 0 ||
                prior.net !== rise.prior_net || prior.net !== -count / 100 || rise.rise_eur !== -low.net ||
                rise.rise_pct !== rise.rise_eur * 100 / low.value) throw new Error("example");

            const size = qty + t(" actions", " shares"), back = pct(100 * (flat.value - low.value) / low.value, true);
            const write = (id, message) => set("rebound-" + id,
                fr ? message.replace(/(\d) ([€%])/g, "$1\u00a0$2") : message);
            write("net", euro(low.net));
            write("rise", pct(rise.rise_pct, true));
            write("return", back + t(" ramène le cours à ", " brings the price back to ") + cash(flat.unit_price) +
                t(". Après courtage, il reste ", ". After brokerage, that leaves ") + euro(flat.net) + t(" net.", " net."));
            write("target", t("Pour ", "For ") + size + t(", le seuil est de ", ", break-even is ") +
                cash(rise.to_price) + t(" par action. Depuis ", " per share. From ") +
                cash(rise.from_price) + t(", cela représente ", ", that takes ") +
                euro(rise.rise_eur) + " ÷ " + cash(low.value) + " = " + pct(rise.rise_pct, true) + ".");
            write("why", t("Le minimum par ordre s’applique à l’achat et à la vente. Les ", "The minimum fee applies on both orders. The ") +
                cash(flat.costs) + t(" de frais représentent ", " in fees work out to ") +
                cash(flat.costs / count) + t(" par action.", " per share."));
            section(t("Quatre prix de vente en euros", "Four sale prices in euros") + " · " + size,
                [t("Prix", "Price"), t("Brut", "Gross"), t("Frais", "Fees"), "Net"],
                sales.map(s => [num(s.unit_price), num(s.gross, true), num(s.costs), num(s.net, true)]), prices);
            write("check", t("À ", "At ") + cash(prior.unit_price) +
                t(", le net est encore de ", ", the net result is still ") + euro(prior.net) +
                t(". Un centime de plus par action donne ", ". One cent more per share gives ") + cash(end.net) + t(" net.", " net."));
            write("fees", t("Brut = ", "Gross = ") + qty + t(" × (prix de vente − ", " × (sale price − ") +
                cash(base.unit_price) + t("). Net = brut − ", "). Net = gross − ") + cash(base.entry_commission) +
                t(" à l’achat − ", " to buy − ") + cash(flat.exit_commission) + t(" à la vente. ", " to sell. ") + pricing(row));
            write("risk", t("Débit à l’achat ", "Cash paid ") + cash(base.gross_entry) + " + " +
                cash(base.entry_commission) + " = " + cash(base.debit) +
                t(". À zéro sans revente ni récupération, le résultat serait de ",
                  ". At zero, with no sale or recovery, the result would be ") + euro(base.zero_value_net) + ".");
            source(origin, row);
        } catch {
            get("rebound-example").hidden = get("rebound-review").hidden = true;
            prices.replaceChildren();
            origin.replaceChildren();
            for (const id of ["net", "rise", "return", "target", "why", "check", "fees", "risk"]) set("rebound-" + id, "");
            get("rebound-error").hidden = false;
            return;
        }
        reboundButtons.forEach((id, index) => get(id).setAttribute("aria-pressed", String(count === (index ? 2 : 10))));
        get("rebound-error").hidden = true;
        get("rebound-example").hidden = false;
    }
    reboundButtons.forEach((id, index) => get(id).addEventListener("click", () => illustrateRebound(index ? 2 : 10)));

    const prompts = {
        flows: [t("apports", "flows"),
            t("Dans l’exemple fictif du versement, pourquoi mon solde augmente-t-il alors que je perds de l’argent ?",
              "In the fictional deposit example, how can the balance rise while the portfolio loses money?"),
            t("Solde +430 €, versement +500 €, résultat −70 €.", "Balance +€430, deposit +€500, result −€70.")],
        trade: [t("tob", "belgian-tax"),
            t("Rejoue uniquement l’exemple fictif de TOB belge. Compare le seuil, le stop et le prix après le gap.",
              "Run only the fictional Belgian transaction tax example. Explain the threshold, stop and gap fill."),
            t("Dans l’exemple initial, cochez la TOB belge. Seuil 50,76 €, perte après gap 57,33 €.",
              "In the initial example, tick Belgian tax. Threshold €50.76, gap loss €57.33.")],
        cadence: [t("rythme", "cadence"),
            t("Rejoue l’exemple fictif des achats réguliers. Combien coûte chaque rythme et combien de temps faut-il attendre ?",
              "In the fictional recurring purchase example, how much does each schedule cost and how long is the delay?"),
            t("Courtage 26 € et 10 €. Attente de deux mois au plus.", "Fees €26 and €10. Up to two months of waiting.")],
        audit: [t("robustesse", "robustness"),
            t("Dans la série fictive de quatre opérations, combien reste-t-il après frais et sans la meilleure opération ?",
              "Check the fictional four-trade example after costs and again without the best trade."),
            t("Net −10 €. Sans la meilleure clôture, −16 €.", "Net −€10. Without the best close, −€16.")],
        shock: [t("choc", "shock"),
            t("Rejoue l’exemple fictif du choc de portefeuille. Pourquoi le point de départ change-t-il la réponse pour une limite de 700 € ?",
              "In the fictional portfolio shock example, why does the €700 limit depend on the starting balance?"),
            t("Perte de 699,60 € depuis le net courant et de 704 € depuis le brut affiché.",
              "Loss of €699.60 from current net and €704 from displayed gross.")]
    };
    function examplePrompt(id) {
        const [command, question, expected] = prompts[id];
        set("skill-question", "$trade-replay " + question);
        set("example-command", "python -B replay.py " + command + " --demo");
        set("example-control", expected);
    }
    let previousRoute;
    function navigate() {
        recovery.discard();
        const name = window.location.hash.slice(1);
        const cent = name === "cent";
        const rebound = name === "rebound" || name === "rebound-pair";
        const sheet = name === "worksheet" || cent || rebound;
        const heading = cent ? "cent-title" : rebound ? "rebound-title" : "sheet-title";
        const from = previousRoute;
        previousRoute = name;
        document.title = sheet ? get(heading).textContent + " · Trade Replay Lab" : pageTitle;
        document.body.classList.toggle("lesson-mode", sheet);
        get("workshop").hidden = sheet;
        get("intro").hidden = sheet;
        get("switcher").hidden = sheet;
        get("worksheet").hidden = !sheet || cent || rebound;
        get("cent-exercise").hidden = !cent;
        get("rebound-exercise").hidden = !rebound;
        get("skip-question").href = sheet ? "#" + heading : "#question";
        if (cent) illustrateCent(1);
        if (rebound) illustrateRebound(name === "rebound-pair" ? 2 : 10);
        if (sheet) {
            get("language").href = "./" + other + "#" + name;
            if ((cent || rebound) && from !== undefined) get(heading).focus();
            return;
        }
        active = Object.hasOwn(lessons, name) ? name : "flows";
        const [title, subtitle] = lessons[active];
        examplePrompt(active);
        set("question", title);
        document.title = title + " · Trade Replay Lab";
        set("subtitle", subtitle);
        if (from === "cent" || from === "rebound" || from === "rebound-pair") get("question").focus();
        get("language").href = "./" + other + "#" + active;
        get("example-link").href = "https://patate09.github.io/trade-replay-lab/" + page + "#" + active;
        for (const link of get("switcher").children) {
            const id = link.hash.slice(1);
            if (!Object.hasOwn(lessons, id)) continue;
            get("fields-" + id).hidden = id !== active;
            if (id === active) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        }
        get("tariffs").hidden = !Object.hasOwn(selected, active);
        if (Object.hasOwn(selected, active)) get("schedule").value = selected[active];
        render();
    }
    for (const row of book.rows) get("schedule").add(new Option(label(row), row.id));
    get("schedule").value = book.example;
    for (const unit of book.currencies) get("flow-currency").add(new Option(unit, unit));
    get("flow-currency").value = "EUR";
    for (const unit of ["EUR", "USD", "GBP", "CHF", "CAD"]) get("audit-currency").add(new Option(unit, unit));
    get("audit-currency").value = seriesUnit;
    fillCloses(book.audit);
    get("cut").value = "2";
    get("editor").addEventListener("input", event => {
        if (event.target.id !== "audit-currency") recovery.discard();
        if (event.target.id === "schedule") selected[active] = event.target.value;
        if (event.target.id === "audit-currency") {
            // The input event already carries the new currency. The previous
            // series stays in its original unit, even on repeated switches.
            if (!recovery.has("undo-unit")) recovery.offer("undo-unit", beforeReplacement("audit-currency"));
            fillCloses([["", ""], ["", ""], ["", ""], ["", ""]]);
            get("extra").value = "";
            get("cut").value = "";
        }
        render();
    });
    get("reset").addEventListener("click", () => {
        if (!recovery.has("undo-reset")) recovery.offer("undo-reset", beforeReplacement("reset"));
        if (Object.hasOwn(selected, active)) selected[active] = book.example;
        resetInputs();
    });
    get("add").addEventListener("click", () => {
        recovery.discard();
        addClose();
        cuts();
        render();
        get("closes").lastElementChild.children[1].focus();
    });
    get("remove").addEventListener("click", () => {
        const rows = get("closes");
        if (rows.children.length <= 1) return;
        const removed = rows.lastElementChild, split = value("cut");
        removed.remove();
        cuts();
        render();
        recovery.offer("undo-close", () => {
            rows.append(removed);
            cuts();
            get("cut").value = split;
            render();
            removed.children[1].focus();
        });
        if (get("remove").disabled) get("undo-close").focus();
    });
    get("save-page").hidden = location.protocol === "file:";
    get("offline-hint").hidden = !get("save-page").hidden;
    get("print-sheet").addEventListener("click", () => window.print());
    get("print-cent").addEventListener("click", () => window.print());
    get("print-rebound").addEventListener("click", () => {
        if (!get("rebound-exercise").hidden && !get("rebound-example").hidden) window.print();
    });
    // Keep the address tied to the exercise even when moving focus on mobile.
    function bindJump(control, destination) {
        get(control).addEventListener("click", event => {
            event.preventDefault();
            const name = window.location.hash.slice(1);
            const heading = name === "cent" ? "cent-title" : (name === "rebound" || name === "rebound-pair") ? "rebound-title" :
                name === "worksheet" ? "sheet-title" : "question";
            const target = get(destination === "question" ? heading : destination);
            target.focus({ preventScroll: true });
            target.scrollIntoView({ block: "start" });
        });
    }
    bindJump("skip-question", "question");
    bindJump("jump-answer", "answer");
    window.addEventListener("hashchange", navigate);
    navigate();
}());
