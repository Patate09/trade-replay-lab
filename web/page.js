/* This file is embedded at build time. User edits stay in this document. */
(function () {
    "use strict";
    const book = /*DATA*/null;
    const get = id => document.getElementById(id);
    const put = (id, value) => { get(id).textContent = value; };
    const number = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 6 });
    const display = value => (value < 0 ? "−" : "") + number.format(Math.abs(value)) + " €";
    const change = value => (value > 0 ? "+" : "") + display(value);
    function percentage(value) {
        const rounded = Number(value.toFixed(4));
        return (rounded === value ? "" : "≈ ") + "+" + number.format(rounded) + " %";
    }
    const here = {
        Brussels: "Bruxelles", Lisbon: "Lisbonne", Germany: "Allemagne", Spain: "Espagne",
        Frankfurt: "Francfort", Finland: "Finlande", Austria: "Autriche", Vienna: "Vienne",
        Athens: "Athènes", "BME Spain": "Espagne (BME)"
    };
    const plans = { "SAXO-BE": "Saxo Belgique", BOLERO: "Bolero Belgique" };
    const planCode = row => row.source + "/" + row.tier;
    const rate = get("plan"), venue = get("market");
    const example = book.rows.find(row => row.id === book.example);
    const samples = [...document.querySelectorAll("[data-count]")];
    const moves = [...document.querySelectorAll("[data-move]")];
    const exitField = get("scenario-price");
    const recovery = paperRecovery(get, ["undo-reset"]);
    window.addEventListener("hashchange", recovery.discard);
    let purchase = null, move = -5;
    let byUnits = true;

    function markets(preferred) {
        const candidates = book.rows.filter(row => planCode(row) === rate.value);
        const prompt = new Option("Choisir la place…", "");
        venue.replaceChildren(prompt, ...candidates.map(row => new Option(here[row.market] || row.market, row.id)));
        // A change of plan does not authorize assuming another venue.
        const match = candidates.find(row => row.market === preferred);
        venue.value = match ? match.id : "";
    }

    function showSource(row) {
        const source = row && book.sources[row.source];
        get("source").hidden = !source;
        get("warning").hidden = true;
        put("terms", "");
        put("charge", "");
        if (!source) return;
        put("charge", row.fee.brackets ? "Courtage par tranches, recalculé à la revente."
            : number.format(row.fee.commission_bps / 100) + " % du montant, minimum "
            + display(row.fee.minimum_quote) + " par opération.");
        const date = source.effective_from
            ? "Effet au " + source.effective_from.split("-").reverse().join("/")
            : "Édition " + source.dated.split("-").reverse().join("/") + ", jour d’effet inconnu";
        const consultation = source.consulted_on.split("-").reverse().join("/");
        put("terms", date + " · consulté le " + consultation + ". Tarif à vérifier.");
        get("source").href = source.url;
        const today = new Date().toISOString().slice(0, 10);
        if (source.effective_until && today > source.effective_until) throw new Error("expired");
        if (today >= source.review_due || today < source.consulted_on) {
            get("warning").hidden = false;
            put("warning", "Validité à revérifier. Le calcul utilise uniquement le catalogue daté.");
        }
    }

    function feeRule(fee, amount) {
        let minimum = fee.minimum_quote, bps = fee.commission_bps, band = "";
        if (fee.brackets) {
            let lower = 0;
            for (const [upper, floor, rate] of fee.brackets) {
                if (amount <= upper) {
                    band = "plus de " + display(lower) + " et jusqu’à " + display(upper) + " → ";
                    minimum = floor;
                    bps = rate;
                    break;
                }
                lower = upper;
            }
        }
        if (!bps) return band + display(minimum);
        return band + number.format(bps / 100) + " % × " + display(amount)
             + (minimum ? ", minimum " + display(minimum) : "");
    }

    function table(r, row) {
        const at = r.at_break_even;
        const same = {unit_price: r.unit_price, value: r.gross_entry, gross: 0,
            costs: -r.unchanged_net, net: r.unchanged_net};
        const rows = [same, r.previous_tick, at, r.later_loss, r.recovery].filter((item, index) =>
            item && (index !== 1 || item.value !== same.value));
        put("formula", "Hausse sur le montant avant frais : " + display(r.rise_eur) + " ÷ "
            + display(r.gross_entry) + " × 100 → " + percentage(r.rise_pct)
            + ". Au seuil, la revente vaut " + display(at.value) + " avant frais.");
        put("fee-rule", "Courtage à l’achat : " + feeRule(row.fee, r.gross_entry)
            + ". Au seuil : " + feeRule(row.fee, at.value) + ". Chaque vente est recalculée.");
        put("step", "Le pas supposé est de 0,01 € " + (byUnits ? "par action" : "sur le total théorique")
            + ". À chaque prix, on retire le courtage des deux opérations à la variation brute totale.");
        put("price-label", byUnits ? "Prix unitaire" : "Valeur totale");
        const lines = rows.map(item => {
            const tr = document.createElement("tr");
            const fields = [display(item.unit_price ?? item.value), change(item.gross), display(item.costs), change(item.net)];
            for (const label of fields) {
                const cell = document.createElement("td");
                cell.textContent = label;
                tr.append(cell);
            }
            return tr;
        });
        get("lines").replaceChildren(...lines);
        put("calc-note", "Premier prix sans perte après courtage seul. Le net peut dépasser zéro à cause du pas "
            + "de prix. Les montants ne sont pas arrondis par le courtier dans ce calcul. Référence " + row.id + ".");
    }

    function quiz(r) {
        // Use the live, fictional example. No answer or attempt survives a reset.
        put("feedback", "");
        put("quiz-text", "Si je revends au prix d’achat, quel est le solde de la seule revente, commission déduite ?");
        const values = [r.gross_entry, r.unchanged_credit, r.debit];
        const choices = values.map(value => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = display(value);
            button.setAttribute("aria-pressed", "false");
            button.addEventListener("click", () => {
                for (const other of choices) other.setAttribute("aria-pressed", String(other === button));
                const hint = value === r.unchanged_credit ? "Exact. "
                    : value === r.debit ? "C’est le montant payé à l’achat. " : "C’est le montant avant les frais. ";
                put("feedback", hint + "À la revente, " + display(r.gross_entry) + " − "
                    + display(r.exit_commission_unchanged) + " = " + display(r.unchanged_credit)
                    + (r.unchanged_credit < 0 ? ". La revente coûte plus que la valeur des titres" : "")
                    + ". Le résultat des deux opérations est " + display(r.unchanged_net) + ".");
            });
            return button;
        });
        get("choices").replaceChildren(...choices);
    }

    function showRebound(result, entry, sale) {
        const quantity = entry.quantity;
        const unit = quantity === null ? " au total (théorique)" : " par action";
        if (result.state === "zero") {
            put("scenario-rebound", "À partir de zéro, aucune hausse en pourcentage ne peut être calculée.");
        } else if (result.state === "unavailable") {
            put("scenario-rebound", "Aucun seuil sans perte dans les limites du barème et du calcul (un milliard d’euros au total).");
        } else if (result.state === "covered") {
            put("scenario-rebound", "La mise est déjà couverte après courtage à " + display(result.from_price) + unit + ".");
        } else {
            const rate = result.rise_pct < 0.0001 ? "Moins de 0,0001 %" : percentage(result.rise_pct);
            const prior = (Math.round(result.to_price * 100) - 1) / 100;
            put("scenario-rebound", rate + " de hausse brute pour retrouver la mise.");
            const line = quantity > 1 ? " pour " + quantity.toLocaleString("fr-FR") + " actions" : "";
            put("scenario-rise", "De " + display(result.from_price) + " à " + display(result.to_price) + unit +
                ", soit " + change(result.rise_eur) + line + ".");
            let back = "";
            if (sale.gross < 0) {
                const percent = -Math.round(sale.gross * 100) * 100 / Math.round(sale.value * 100);
                const gain = percent < 0.0001 ? "Moins de 0,0001 %" : percentage(percent);
                back = gain + " ramène à la valeur d’achat, soit " + change(entry.unchanged_net) + " net. ";
            }
            put("scenario-check", back + "À " + display(prior) + ", le net est de " + change(result.prior_net) +
                ". Au seuil, il est de " + change(result.at_price) + ". Une seule revente, sans rachat." +
                " Courtage recalculé à chaque prix.");
            get("scenario-rise").hidden = get("scenario-check").hidden = false;
        }
    }

    function scenarioLinks() {
        const panel = get("scenario");
        const visible = !panel.hidden && panel.open && location.hash !== "#defi";
        get("replay-scenario").hidden = !visible;
        // Switching language opens a public exercise. Only fixed routes can leave the page.
        const english = get("language");
        english.setAttribute("href", visible ? "./lab-en.html#rebound" : "./lab-en.html#trade");
        english.setAttribute("title", visible ? "English · original 20% drop example" : "English · fees and risk");
        const warning = get("warning");
        const terms = get("terms").textContent + (!warning.hidden && warning.textContent ? " " + warning.textContent : "");
        put("scenario-terms", visible ? terms : "");
    }

    function explore() {
        const panel = get("scenario");
        panel.hidden = !purchase;
        scenarioLinks();
        get("scenario-result").hidden = get("scenario-error").hidden = true;
        get("scenario-rise").hidden = get("scenario-check").hidden = true;
        for (const id of ["base", "execution", "gross", "buy", "sell", "net", "rounding", "error", "rebound", "rise", "check"]) {
            put("scenario-" + id, "");
        }
        exitField.removeAttribute("aria-invalid");
        exitField.setAttribute("aria-describedby", "scenario-help");
        if (move !== null) exitField.value = "";
        if (!purchase || !panel.open) return;

        const {row, entry} = purchase;
        const units = entry.quantity !== null;
        const price = entry.unit_price ?? entry.gross_entry;
        const basis = units ? entry.quantity.toLocaleString("fr-FR") + " × " + display(price)
            : display(price) + " avant frais";
        put("scenario-base", basis + " · " + plans[row.source] + " " + row.tier + " · " + (here[row.market] || row.market));
        put("scenario-label", units ? "Prix de revente fictif par action" : "Valeur totale de revente fictive");
        for (const button of moves) button.setAttribute("aria-pressed", String(Number(button.dataset.move) === move));
        const request = move === null ? {exit: exitField.value} : {move_pct: move};
        let sale, rebound;
        try {
            const quantity = units ? String(entry.quantity) : null;
            sale = checkFees(row, quantity, price.toFixed(2), request);
            rebound = checkRebound(row, quantity, price.toFixed(2), request);
        } catch (error) {
            const messages = {
                exit: "Saisissez un montant en euros, positif ou nul, avec deux décimales au maximum.",
                below_tick: "Le prix obtenu est inférieur à 0,01 €. Aucun prix de revente possible à ce pas.",
                range: "Cette revente dépasse les limites du calcul ou du barème. Essayez un autre montant."
            };
            if (move === null) {
                exitField.setAttribute("aria-invalid", "true");
                exitField.setAttribute("aria-describedby", "scenario-help scenario-error");
            }
            put("scenario-error", messages[error.message] || "Courtage de sortie indisponible pour ce scénario.");
            get("scenario-error").hidden = false;
            return;
        }

        const execution = sale.unit_price ?? sale.value;
        if (move !== null) exitField.value = execution.toFixed(2).replace(".", ",");
        const total = units ? entry.quantity.toLocaleString("fr-FR") + " × " + display(execution)
            + " = " + display(sale.value) : display(sale.value) + " au total (théorique)";
        put("scenario-execution", sale.value ? "Revente de " + total : "Valeur nulle, sans revente ni récupération.");
        put("scenario-gross", change(sale.gross));
        put("scenario-buy", display(-entry.entry_commission));
        put("scenario-sell", sale.value ? display(-sale.exit_commission) : "Aucune revente");
        put("scenario-net", change(sale.net));
        get("scenario-net").dataset.loss = String(sale.net < 0);
        get("scenario-debit").hidden = sale.exit_commission <= sale.value;
        get("scenario-rounding").hidden = !sale.rounded_down;
        if (sale.rounded_down) {
            const cents = Math.round(entry.gross_entry * 100);
            const actual = (Math.round(sale.value * 100) - cents) * 100 / cents;
            const effective = actual < 0 ? percentage(-actual).replace("+", "−")
                : actual > 0 ? percentage(actual) : "0 %";
            put("scenario-rounding", "La variation donne " + display(sale.before_tick)
                + (units ? " par action" : " au total") + ". Montant ramené au centime inférieur, soit "
                + display(execution) + ". Variation effective " + effective + ".");
        }
        showRebound(rebound, entry, sale);
        get("scenario-result").hidden = false;
    }

    function challenge() {
        // Separate exercise. Neither edits to the calculator nor a retry change the other example.
        const row = book.rows.find(item => item.id === "SAXO-BE-BRU-BRONZE");
        const source = row && book.sources[row.source];
        if (source?.effective_from !== "2025-10-01" || row.market !== "Brussels" || row.tier !== "Bronze") return;
        const buy = checkFees(row, "2", "50");
        // The engine recalculates the sale commission at the higher price.
        const sale = checkFees(row, String(buy.quantity), (buy.unit_price * 1.01).toFixed(2));
        const gross = sale.gross_entry - buy.gross_entry;
        const net = sale.unchanged_credit - buy.debit;
        const answer = net < 0 ? "loss" : net > 0 ? "gain" : "even";
        const choices = get("defi-choices"), result = get("defi-result");
        const buttons = choices.querySelectorAll("button");
        const date = value => value.split("-").reverse().join("/");
        put("defi-case", "J’achète " + buy.quantity + " actions à " + display(buy.unit_price)
            + " chacune. Je les revends à " + display(sale.unit_price) + " chacune.");
        put("defi-entry", buy.quantity + " × " + display(buy.unit_price));
        put("defi-sale", sale.quantity + " × " + display(sale.unit_price));
        get("defi-source").href = source.url;
        put("defi-rate", plans[row.source] + " " + row.tier + " à " + here[row.market]
            + ". Tarif en ligne du " + date(source.effective_from) + ", consulté le " + date(source.consulted_on)
            + ". Chaque opération coûte " + number.format(row.fee.commission_bps / 100)
            + " %, avec un minimum de " + display(row.fee.minimum_quote) + ". Tarif à vérifier.");

        for (const button of buttons) {
            button.addEventListener("click", () => {
                const verdict = net < 0 ? "Je perds " + display(-net) : net > 0
                    ? "Je gagne " + display(net) : "Je suis à l’équilibre";
                put("defi-feedback", (button.dataset.answer === answer ? "Exact. " : "") + verdict + " après courtage.");
                put("defi-flow", "Les deux actions passent de " + display(buy.gross_entry)
                    + " à " + display(sale.gross_entry) + ", soit " + change(gross) + " brut.");
                put("defi-net", "Je paie " + display(buy.entry_commission) + " de courtage à l’achat et "
                    + display(sale.exit_commission_unchanged) + " à la revente. Je débourse "
                    + display(buy.debit) + " et je récupère " + display(sale.unchanged_credit) + ".");
                put("defi-threshold", "Au pas de 0,01 €, le premier prix sans perte est de "
                    + display(buy.break_even_price) + " par action, soit " + percentage(buy.rise_pct)
                    + " (" + change(buy.rise_eur) + " au total).");
                choices.hidden = true;
                result.hidden = false;
                get("defi-feedback").focus();
            });
        }
        get("defi-again").addEventListener("click", () => {
            result.hidden = true;
            choices.hidden = false;
            buttons[0].focus();
        });
        get("defi").hidden = false;
        // Only constant fragments select a view. Never pass amounts through a URL.
        function switchView() {
            const solo = location.hash === "#defi";
            scenarioLinks();
            get("main").classList.toggle("challenge-view", solo);
            get("defi-link").href = solo ? "#main" : "#defi";
            put("defi-link", solo ? "Ouvrir le calculateur" : "Ouvrir le défi seul");
            get("defi-title").setAttribute("aria-level", solo ? "1" : "2");
            get("defi-feedback").setAttribute("aria-level", solo ? "2" : "3");
            if (solo) {
                result.hidden = true;
                choices.hidden = false;
                // Browsers may restore a previous scroll offset when reloading the same fragment.
                requestAnimationFrame(() => { if (location.hash === "#defi") window.scrollTo(0, 0); });
            }
        }
        switchView();
        window.addEventListener("hashchange", switchView);
    }

    function render(r, row) {
        const loss = display(r.unchanged_net);
        const level = display(r.break_even_price ?? r.break_even_value);
        const increase = percentage(r.rise_pct) + " (" + change(r.rise_eur) + " au total)";
        put("out-title", r.unchanged_net < 0 ? "Perte à prix inchangé" : "Net à prix inchangé");
        put("flat", loss);
        get("flat").classList.toggle("long", loss.length > 11);
        put("context", (byUnits ? r.quantity.toLocaleString("fr-FR") + " × " + display(r.unit_price)
            : display(r.gross_entry) + " hors frais") + " · " + plans[row.source] + " " + row.tier + " · " + (here[row.market] || row.market));
        const strong = document.createElement("strong");
        strong.textContent = increase;
        get("verdict").replaceChildren(
            (byUnits ? "Le courtage est couvert à " + level + " par action" : "Le premier seuil théorique est de " + level + " au total"),
            ", soit ", strong, ".");
        put("debit", display(r.debit));
        put("debit-note", display(r.gross_entry) + " + " + display(r.entry_commission));
        put("credit-label", r.unchanged_credit < 0 ? "Solde de la revente" : "Je récupère à la revente");
        put("credit", display(r.unchanged_credit));
        put("credit-note", display(r.gross_entry) + " − " + display(r.exit_commission_unchanged));
        put("level-label", byUnits ? "Seuil par action" : "Seuil total théorique");
        put("level", level);
        put("move", byUnits ? display(r.unit_price) + " + " + display(r.rise_per_share)
            + " par action. Résultat au seuil : " + change(r.at_break_even.net) + "."
            : "Sans quantité ni prix unitaire, le seuil est calculé sur l’ensemble de la position.");
        get("later").hidden = !r.later_loss;
        put("later", "");
        if (r.later_loss) {
            const jump = r.later_loss;
            const recoveryPrice = r.recovery?.unit_price ?? r.recovery?.value;
            const followup = recoveryPrice === undefined
                ? " Aucun nouveau seuil trouvé dans le barème."
                : " Frais à nouveau couverts à " + display(recoveryPrice) + (byUnits ? " par action." : " au total.");
            put("later", "Attention au palier. À " + display(jump.unit_price ?? jump.value)
                + (byUnits ? " par action" : " au total") + ", la commission change et le net retombe à "
                + display(jump.net) + "." + followup);
        }
        put("zero", "Si la valeur tombe à zéro sans revente ni récupération, la perte serait de "
            + display(-r.zero_value_net) + ". Les frais exclus pourraient s’y ajouter.");
        table(r, row);
        quiz(r);
        for (const button of samples) {
            const active = byUnits ? r.quantity === Number(button.dataset.count) && r.unit_price === 50
                : r.gross_entry === Number(button.dataset.count) * 50;
            button.setAttribute("aria-pressed", String(active));
        }
    }

    function update() {
        recovery.discard();
        purchase = null;
        const row = book.rows.find(item => item.id === venue.value && planCode(item) === rate.value);
        const input = byUnits ? "price" : "amount";
        for (const id of ["quantity", "price", "amount", "market"]) {
            get(id).removeAttribute("aria-invalid");
            if (id === "market") get(id).setAttribute("aria-describedby", "terms");
            else get(id).removeAttribute("aria-describedby");
        }
        put("error", "");
        try {
            showSource(row);
            if (!row) throw new Error("venue");
            const result = checkFees(row, byUnits ? get("quantity").value : null, get(input).value);
            render(result, row);
            get("error").hidden = true;
            get("breakdown").hidden = get("math").hidden = get("quiz").hidden = false;
            get("no-result").hidden = true;
            purchase = {row, entry: result};
        } catch (error) {
            const messages = {
                venue: "Choisissez une place compatible avec cette formule.",
                quantity: "Indiquez un nombre entier positif d’actions.",
                price: "Indiquez un montant positif en euros avec deux décimales au maximum.",
                range: "Montant ou seuil hors des limites documentées. Aucun tarif extrapolé.",
                expired: "La période du barème est terminée. Vérifiez le nouveau tarif."
            };
            const id = { quantity: "quantity", price: input, venue: "market" }[error.message];
            if (id) {
                get(id).setAttribute("aria-invalid", "true");
                get(id).setAttribute("aria-describedby", id === "market" ? "terms error" : "error");
            }
            put("error", messages[error.message] || "Calcul indisponible. Vérifiez le barème et les montants.");
            get("error").hidden = false;
            get("no-result").hidden = false;
            get("breakdown").hidden = get("math").hidden = get("quiz").hidden = true;
            for (const button of samples) button.setAttribute("aria-pressed", "false");
            put("out-title", "Calcul suspendu");
            put("context", "");
            put("flat", "—");
            put("verdict", get("error").textContent);
            get("later").hidden = true;
            put("later", "");
            put("feedback", "");
        }
        explore();
    }

    function mode(units) {
        // A custom unit price must never become a total, or vice versa.
        if (units !== byUnits && move === null) move = -5;
        byUnits = units;
        get("units").hidden = !units;
        get("amount-label").hidden = units;
        get("units-mode").setAttribute("aria-pressed", String(units));
        get("total-mode").setAttribute("aria-pressed", String(!units));
        update();
    }

    function preset(count) {
        get("quantity").value = String(count);
        get("price").value = "50,00";
        get("amount").value = String(count * 50) + ",00";
        update();
    }

    function reset() {
        rate.value = planCode(example);
        markets(example.market);
        move = -5;
        get("scenario").open = get("math").open = get("quiz").open = get("replay-prompt").open = false;
        preset(10);
        mode(true);
    }

    for (const [code, label] of new Map(book.rows.map(row => [planCode(row), plans[row.source] + " · " + row.tier]))) {
        rate.add(new Option(label, code));
    }
    rate.addEventListener("change", () => {
        const last = book.rows.find(row => row.id === venue.value);
        markets(last?.market);
        update();
    });
    venue.addEventListener("change", update);
    for (const id of ["quantity", "price", "amount"]) get(id).addEventListener("input", update);
    for (const button of samples) button.addEventListener("click", () => preset(Number(button.dataset.count)));
    get("scenario").addEventListener("toggle", explore);
    for (const button of moves) button.addEventListener("click", () => {
        recovery.discard();
        move = Number(button.dataset.move);
        explore();
    });
    exitField.addEventListener("input", () => {
        recovery.discard();
        move = null;
        explore();
    });
    get("reset").addEventListener("click", () => {
        if (recovery.has("undo-reset")) return;
        const plan = rate.value, market = book.rows.find(row => row.id === venue.value)?.market;
        const modeWasUnits = byUnits, variation = move;
        const fields = ["quantity", "price", "amount", "scenario-price"].map(id => [id, get(id).value]);
        const panels = ["math", "scenario", "quiz", "replay-prompt"].map(id => [id, get(id).open]);
        reset();
        recovery.offer("undo-reset", () => {
            rate.value = plan;
            markets(market);
            for (const [id, raw] of fields) get(id).value = raw;
            for (const [id, open] of panels) get(id).open = open;
            byUnits = modeWasUnits;
            move = variation;
            mode(modeWasUnits);
            get("reset").focus();
        });
    });
    get("units-mode").addEventListener("click", () => {
        if (!byUnits) {
            let same = false;
            const item = book.rows.find(row => row.id === venue.value);
            try {
                const entered = checkFees(item, null, get("amount").value);
                const old = checkFees(item, get("quantity").value, get("price").value);
                same = entered.gross_entry === old.gross_entry;
            } catch {
                // Incomplete data never supplies a replacement purchase.
            }
            if (!same) {
                get("quantity").value = "";
                get("price").value = "";
            }
        }
        mode(true);
    });
    get("total-mode").addEventListener("click", () => {
        if (byUnits) {
            const q = get("quantity").value, p = get("price").value;
            try {
                const item = book.rows.find(row => row.id === venue.value);
                get("amount").value = checkFees(item, q, p).gross_entry.toFixed(2).replace(".", ",");
            } catch {
                get("amount").value = "";
            }
        }
        mode(false);
    });
    get("jump-answer").addEventListener("click", event => {
        event.preventDefault();
        get("answer").focus({ preventScroll: true });
        get("answer").scrollIntoView({ block: "start" });
    });
    get("download").hidden = location.protocol === "file:";
    get("offline-hint").hidden = !get("download").hidden;
    reset();
    get("app").hidden = false;
    challenge();

    function openScenario(fresh) {
        if (location.hash !== "#scenario") return;
        // A direct link starts a fictional exercise. In-page navigation
        // must never replace a typed price or any purchase settings.
        if (fresh) move = -20;
        const panel = get("scenario");
        panel.open = true;
        explore();
        requestAnimationFrame(() => {
            if (location.hash === "#scenario") (panel.hidden ? get("answer") : panel).scrollIntoView({block: "start"});
        });
    }
    openScenario(true);
    window.addEventListener("hashchange", () => openScenario(false));
})();
