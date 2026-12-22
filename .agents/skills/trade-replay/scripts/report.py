"""Static, offline and script-free research card."""

from __future__ import annotations

from decimal import Decimal
from html import escape as esc


SCENARIOS = {"target": "Cible limite", "stop": "Stop", "gap": "Gap de 5 %", "time": "Échéance au palier"}


def fmt(x, digits=2):
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace("-", "−")


def signed(x):
    if 0 < abs(x) < 1e-8:
        return "entre 0 et +0,01" if x > 0 else "entre −0,01 et 0"
    return ("+" if x > 0 else "") + fmt(x, 8 if 0 < abs(x) < .01 else 2)


def subcent(value):
    return signed(value).lstrip("+") if value is not None and 0 < value < .01 else fmt(value)


def quote_price(value):
    if value is None:
        return "—"
    return fmt(value) if round(value, 2) == round(value, 10) else fmt(value, 10).rstrip("0").rstrip(",")


def source_label(value):
    """Keep the original source code available alongside its human-readable label."""
    if value == "SYNTHETIC":
        return '<data value="SYNTHETIC">hypothèse fictive</data>'
    return esc(str(value)) if value else "source manquante"


def scenario_lines(costs, levels, quantity, plan):
    """Use the declared conversion for all fills. A different rate can govern the budget."""
    from reconcile import line

    prices = {"target": levels["target"], "stop": levels["stop"], "gap": levels["stop"] * .95}
    if plan["guard_exit"] == "time":
        prices["time"] = plan["guard_price"]
    return {key: line(costs, levels["entry"], value, quantity, key) for key, value in prices.items()}


def rounding_notice(lines, base):
    """Explain a visible discrepancy without using rounded amounts to reprice an exit."""
    affected = []
    for key, row in lines.items():
        values = (row["gross"], row["cost"], row["net"])
        # Small nonzero amounts have extra digits, or an interval, in this table.
        if any(0 < abs(x) < .01 for x in values):
            continue
        gross, cost, net = (Decimal(f"{x:.2f}") for x in values)
        if gross - cost != net:
            shown = fmt(gross - cost)
            affected.append(f"{SCENARIOS[key]} · {fmt(gross)} − {fmt(cost)} = {shown} {base} avec les "
                            f"colonnes arrondies. Le net arrondi en dernier est de {fmt(net)} {base}.")
    if not affected:
        return ""
    return '<small class="rounding"><b>Écart d’arrondi.</b> ' + " ".join(affected) + "</small>"


def budget_notice(lines, plan, quote, base):
    """Distinguish a continuous fill from the actual price and FX pair used for the loss budget."""
    gap, tick = plan["gap_5_price"], plan["gap_5_tick_price"]
    declared, retained = lines["gap"]["exit_per_base"], plan["budget_exit_per_base"]
    at = plan["guard_price"]
    if gap == tick and at == gap and retained == declared:
        return ""
    facts = []
    if tick != gap:
        facts.append(f"Le gap de 5 % est théorique à {quote_price(gap)} {quote}.")
        fill = f"Au pas inférieur de {quote_price(tick)} {quote}" if tick else "Sans pas positif, sans vente ni récupération"
        facts.append(f"{fill}, le net serait de {signed(plan['gap_5_tick_net'])} {base}.")
    if declared != retained:
        facts.append(f"Le tableau suppose {quote_price(declared)} {quote} pour 1 {base} à la sortie.")
    if not at:
        where = "sans vente ni récupération"
    else:
        scenario = {"time": "à l’échéance", "stop": "au stop", "gap": "sous le stop"}[plan["guard_exit"]]
        where = f"{scenario} à {quote_price(at)} {quote}"
        if quote != base:
            where += f" au taux de {quote_price(retained)} {quote} pour 1 {base}"
    facts.append(f"Le budget retient une perte de {subcent(plan['guard_loss'])} {base} {where}.")
    return '<small class="rounding"><b>Calcul du budget.</b> ' + " ".join(facts) + "</small>"


def threshold_cell(key, plan, row):
    first = plan["break_even_limit" if key == "target" else "break_even_market"]
    if key == "time" and "break_even_after_time" in plan:
        later = plan["break_even_after_time"]
        next_price = "aucun pas avant la cible" if later is None else quote_price(later)
        return f"<span>Premier {quote_price(first)}<br>Après palier · {next_price}</span>"
    if row["net"] < 0 and first is not None and row["price"] > first:
        return f"<span>Premier {quote_price(first)}<br>Frais non couverts ici</span>"
    return quote_price(first)


def scenario_table(lines, plan, costs):
    """Use the same labelled prices and monetary units in the pre-trade card and the replay."""
    quote, base = esc(costs["quote"]), esc(costs["base"])
    labels = (f"Sortie {quote}", f"Brut {base}", f"Coûts {base}", f"Net {base}", f"Point mort {quote}")
    head = "".join(f'<th scope="col">{label}</th>' for label in labels)

    rows = []
    for key, row in lines.items():
        be = threshold_cell(key, plan, row)
        style = "loss" if row["net"] < 0 else "gain" if row["net"] > 0 else ""
        net = f'<strong class="{style}">{signed(row["net"])}</strong>'
        amounts = (quote_price(row["price"]), signed(row["gross"]), subcent(row["cost"]), net, be)
        cells = "".join(f'<td data-label="{label}">{amount}</td>'
                        for label, amount in zip(labels, amounts, strict=True))
        rows.append(f'<tr><th scope="row">{SCENARIOS[key]}</th>{cells}</tr>')
    return f"""<div class="scroll"><table class="results">
<caption>Résultat après frais selon la sortie</caption>
<thead><tr><th scope="col">Scénario</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
{budget_notice(lines, plan, quote, base)}
{rounding_notice(lines, base)}"""


def recovery_notice(plan, quote):
    if "break_even_after_time" not in plan:
        return ""
    price = plan["break_even_after_time"]
    if price is None:
        return "Après ce palier, aucun pas avant la cible ne couvre les frais au change déclaré."
    value = fmt(price, 8).rstrip("0").rstrip(",")
    return f"Après ce palier, les frais sont de nouveau couverts à {value} {quote} au change déclaré."


def headline(state, plan, blocks, base, projection=None):
    """Keep the original veto visible even when the target is positive."""
    from engine import REASONS

    def amount(x):
        return signed(x).lstrip("+") + " " + base

    if plan.get("session", {}).get("reason"):
        detail = plan["session"]["notice"]
    elif "time_budget" in blocks:
        detail = "la perte à l’échéance dépasse le budget de " + amount(plan["guard_overshoot"])
    elif "daily_time_budget" in blocks:
        detail = "la perte à l’échéance dépasse le solde de la journée de " + amount(plan["daily_guard_overshoot"])
    elif "gap_budget" in blocks:
        detail = "le risque de gap dépasse le budget de " + amount(plan["gap_overshoot"])
    elif "daily_gap_budget" in blocks:
        detail = "le risque de gap dépasse le solde de la journée de " + amount(plan["daily_gap_overshoot"])
    elif projection and projection["cash_shortfall"]:
        detail = "il manque " + amount(projection["cash_shortfall"]) + " de liquidités communes"
    elif projection and projection["daily_overshoot"]:
        detail = "le risque cumulé dépasse le solde de " + amount(projection["daily_overshoot"])
    elif blocks:
        detail = REASONS[blocks[0]]
    elif state == "PAPER":
        detail = "étude sur papier uniquement, efficacité non établie. Confirmation explicite requise"
    else:
        detail = "vérification nécessaire avant toute décision papier"
    return state + " · " + detail


def readable_verdict(verdict):
    """Render the French status once, retaining the original code in the data."""
    code, sep, reason = verdict.partition(" · ")
    labels = {"BLOCK": "Simulation bloquée", "REVIEW": "À vérifier", "PAPER": "Sur papier uniquement"}
    return labels.get(code, code) + sep + reason


def freq(k, n):
    return fmt(k / n * 100, 1) + " %" if n else "—"


def chart(doc):
    curve, levels = doc["curve"], doc["levels"]
    past, bands, times = curve["closes"], curve["bands"], curve["clock"]
    k = len(past) - 1
    low = min(*past, levels["stop"], *(x[0] for x in bands))
    high = max(*past, levels["target"], *(x[2] for x in bands))
    diff = high - low

    def x(i):
        return 18 + i * 588 / (len(times) - 1)

    def y(p):
        return 226 - 190 * (p - low) / diff

    def pts(values):
        return " ".join(f"{x(i):.2f},{y(p):.2f}" for i, p in values)

    line = pts(enumerate(past))
    med = pts((i + k, b[1]) for i, b in enumerate(bands))
    band = pts(
        [(i + k, b[0]) for i, b in enumerate(bands)]
        + [(i + k, b[2]) for i, b in reversed(list(enumerate(bands)))]
    )
    labels = ""
    for key, color in (("target", "#10594b"), ("stop", "#8b381f"), ("entry", "#162f2b")):
        v = levels[key]
        yy = y(v)
        labels += (
            f'<line x1="{x(k)}" x2="607" y1="{yy}" y2="{yy}" stroke="{color}" stroke-width="1.5" '
            f'stroke-dasharray="6 5"/><text x="703" y="{yy + 6}" fill="{color}" text-anchor="end">'
            f"{fmt(v, 3 if doc['model']['tick'] < 0.01 else 2)}</text>"
        )
    ticks = [k] + [
        j for j in range(len(times)) if times[j].endswith(":00") and x(k) + 99 < x(j) < x(len(times) - 1) - 90
    ]
    ticks = [j for n, j in enumerate(ticks) if n == 0 or x(j) - x(ticks[n - 1]) > 75]
    if x(len(times) - 1) - x(k) > 85:
        ticks.append(len(times) - 1)
    ticktext = "".join(
        f'<text x="{max(38, x(i))}" y="267" fill="#435e57" text-anchor="middle">{esc(times[i])}</text>'
        for i in ticks
    )
    return (
        f'<svg class="chart" viewBox="0 0 720 284" role="img" aria-label="Clôtures connues et quantiles simulés">'
        f'<polygon fill="#d0e6df" points="{band}"/>'
        f'<path d="M {x(k)} 16 V 242" stroke="#435e57" stroke-dasharray="3 4"/>'
        f'{labels}<polyline fill="none" points="{med}" stroke="#10594b" stroke-width="3"/>'
        f'<polyline points="{line}" fill="none" stroke="#162f2b" stroke-width="3"/>'
        f'<circle cx="{x(k)}" cy="{y(levels["entry"])}" r="5" fill="#162f2b"/>{ticktext}</svg>'
    )


def risk_panel(plan, costs):
    unit = esc(costs["base"])
    passive = plan["passive"]

    def amount(x):
        return "hors barème" if x is None else signed(x) + " " + unit

    def threshold(rate, net):
        if rate is None:
            return "impossible" if net < 0 else "non interprétable"
        return fmt(rate * 100) + " %"

    sensitivity = f"Glissement d’entrée majoré de 0,25 point de pourcentage → {amount(plan['target_slip_stress_net'])}."
    if plan["target_fx_stress_net"] is not None:
        sensitivity += f" Taux de sortie majoré de 0,25 % → {amount(plan['target_fx_stress_net'])}."
        sensitivity += f" <b>Les deux ensemble → {amount(plan['target_combined_stress_net'])}.</b>"
    benchmark = passive["savings"]
    comparison = {
        "savings_future": "Taux futur écarté.",
        "savings_expired": "Taux expiré écarté.",
        "savings_currency": "Devise différente ou non attestée.",
    }.get(passive["unavailable"], "Source datée absente.") + " Taux indisponible pour cette séance."
    if benchmark:
        source = "hypothèse fictive" if benchmark["source"] == "SYNTHETIC" else esc(benchmark["source"])
        convention = (
            "Intérêts à partir du lendemain, aucun jour acquis."
            if benchmark["accrual"] == "next_day"
            else "Prorata théorique. Intérêts = débit non arrondi × (taux annuel ÷ 100) × minutes ÷ 525 600."
        )
        comparison = (
            f"Taux annuel brut de {fmt(benchmark['annual_pct'], 4)} % au {esc(benchmark['as_of'])} "
            f"({source}). {convention} Début de valeur {esc(benchmark['value_from'])}, "
            f"fin du placement {esc(benchmark['value_through'])}. "
            f"Intérêts bruts de {fmt(benchmark['interest'], 8)} {unit} pour {benchmark['accrual_minutes']} minutes."
        )
        if benchmark["net_interest"] is None:
            comparison += " Fiscalité, devise, frais ou validité non confirmés. Net indisponible."
        else:
            comparison += (
                f" Net = intérêts − taxe supposée de {fmt(benchmark['tax_pct'])} % des intérêts"
                f" − frais de {fmt(benchmark['fees_base'], 6)} {unit}, soit {fmt(benchmark['net_interest'], 8)} {unit}."
                f" Écart entre net à l’objectif et épargne nette {amount(benchmark['target_minus_net'])}."
            )
    budget = min(plan["risk_budget"], plan["daily_available"])

    def excess(value):
        if not value:
            return "aucun"
        currency = "€" if unit == "EUR" else unit
        return ("moins de 0,01" if value < .01 else fmt(value)) + " " + currency

    def price(value):
        return fmt(value, 10).rstrip("0").rstrip(",")

    names = {
        "base": "Référence", "entry_slip": "Entrée", "round_trip_slip": "Aller-retour",
        "fx": "Change", "entry_slip_fx": "Entrée et change",
        "round_trip_slip_fx": "Aller-retour et change",
    }
    exits = {"time": "à l’échéance", "stop": "au stop", "gap": "sous le stop"}
    scenarios = ""
    for key, row in [("base", plan), *plan["budget_stress"].items()]:
        scenarios += f"<tr><td>{names[key]}</td>"
        if not row["priced"]:
            scenarios += '<td colspan="4" class="loss">Hors barème, contrôle bloqué.</td></tr>'
            continue
        overruns = [
            f"{item} {excess(row[field])}" for item, field in (
                ("trésorerie", "cash_shortfall"), ("exposition", "exposure_overshoot"),
                ("stop par position", "stop_overshoot"), ("stop du jour", "daily_stop_overshoot"),
                ("perte par position", "guard_overshoot"), ("perte du jour", "daily_guard_overshoot"),
            ) if row[field]
        ]
        details = '<br>'.join(overruns) if overruns else "aucun"
        scenarios += (
            f"<td>{fmt(row['entry_cost'], 6)}<br>{fmt(row['cash_required'], 6)}<br>{amount(row['stop_net'])}</td>"
            f"<td>{amount(row['target_net'])}<br>{amount(row['gap_5_net'])}</td>"
            f"<td>{fmt(row['guard_loss'], 6)} {exits[row['guard_exit']]}"
            f"<br>à {price(row['guard_price'])} {esc(costs['quote'])}"
            f"<br>change {price(row['budget_exit_per_base'])}</td>"
            f"<td>{details}</td></tr>"
        )

    guard_price = fmt(plan["guard_price"], 8).rstrip("0").rstrip(",")
    tick_gap = plan["gap_5_tick_price"]
    tick_info = (
        f"Au pas de cotation inférieur ou égal ({fmt(tick_gap, 8).rstrip('0').rstrip(',')} "
        f"{esc(costs['quote'])}), le résultat est de {amount(plan['gap_5_tick_net'])}."
        if tick_gap else "Aucun pas positif inférieur. Hypothèse de récupération nulle."
    )
    rows = ""
    for label, key in (("Au stop", "stop_net"), ("1 % sous le stop", "gap_1_net"),
                       ("5 % sous le stop", "gap_5_net"), ("10 % sous le stop", "gap_10_net")):
        net = plan[key]
        style = ' class="loss"' if -net > budget else ""
        rows += f"<tr><td>{label}</td><td{style}>{amount(net)}</td></tr>"
    return f"""
<section><h2>Budget de perte</h2>
<p>Capital engagé avec frais <b>{fmt(plan["entry_cost"])} {unit}</b>. Budget par scénario
{fmt(plan["risk_budget"])} {unit}. Budget journalier encore disponible {fmt(plan["daily_available"])} {unit}.</p>
<table><thead><tr><th>Exécution supposée</th><th>Résultat net</th></tr></thead><tbody>{rows}</tbody></table>
<p>Prix continu à 5 % sous le stop, {price(plan['gap_5_price'])} {esc(costs['quote'])}.
{tick_info} La perte retenue pour le budget est de <b>{fmt(plan["guard_loss"], 6)} {unit}</b>
{exits[plan["guard_exit"]]} au prix de {guard_price} {esc(costs['quote'])}.
Dépassement par position <b>{excess(plan["guard_overshoot"])}</b>.
Dépassement pour la journée <b>{excess(plan["daily_guard_overshoot"])}</b>.
{esc(recovery_notice(plan, costs['quote']))}</p>
<small>Du gap de 5 % arrondi au pas inférieur jusqu’au dernier pas avant la cible, le contrôle
inclut les paliers de courtage et les sorties à échéance entre le stop et la cible,
sans compter sur un gain de change. Le budget retient le plus faible crédit net aux taux constant,
déclaré et, pour les chocs de change, majoré de 0,25 %. Taux retenu pour la perte de référence
{price(plan['budget_exit_per_base'])} {esc(costs['quote'])} pour 1 {unit}.
Trésorerie requise = débit d’entrée + éventuel débit de sortie. Les écarts de 1 % et 10 %
sont illustratifs. Une perte plus importante reste possible. L’exécution intégrale reste hypothétique.</small>
<h3>Résistance du budget</h3>
<p>Glissement supplémentaire de 0,25 point à l’entrée seule ou aussi à la sortie au marché.
Le choc de change multiplie le taux de sortie par 1,0025. Tout dépassement ou tarif inconnu
dans ces scénarios bloque le dossier. Les comparaisons précèdent les arrondis.</p>
<div class="scroll" role="region" aria-label="Résistance du budget" tabindex="0"><table><thead><tr><th>Choc</th><th>Entrée ({unit})<br>Trésorerie requise<br>Net au stop</th>
<th>Net à l’objectif<br>Net au gap continu</th>
<th>Perte retenue ({unit})<br>Prix</th><th>Dépassements</th></tr></thead>
<tbody>{scenarios}</tbody></table></div>
<h3>Seuil de réussite</h3>
<p>Si les seules sorties sont l’objectif et le stop, le seuil est <b>{threshold(plan["break_even_win_rate"], plan["stop_net"])}</b>.
Si chaque perte se fait 5 % sous le stop, le seuil est <b>{threshold(plan["gap_break_even_win_rate"], plan["gap_5_net"])}</b>.</p>
<small>Perte nette ÷ (gain net + perte nette). Une cible déficitaire et un stop déficitaire excluent
l’équilibre. Les sorties à l’heure ne sont pas incluses. Ce calcul ne prédit aucune fréquence.</small>
<h3>Sensibilité du net à l’objectif</h3><p>{sensitivity}</p></section>
<section><h2>Épargne sur la même durée</h2>
<p>{fmt(passive["capital"], 6)} {unit} pendant {passive["minutes"]} minutes,
de {esc(passive["from"])} à {esc(passive["through"])} en heure de marché.
Conserver des liquidités non rémunérées donne 0 {unit} de résultat. {comparison}</p></section>"""


DETAIL = {
    "SYNTHETIC": "hypothèse fictive", "IDENTITY": "même devise",
    "CASH_EQUITY": "actions au comptant", "TRANSACTION": "transaction",
    "regulatory": "frais réglementaires", "market_fees": "frais de marché",
    "custody": "garde", "rounding": "arrondis", "tax": "taxes", "fx": "change",
    "withholding": "retenues", "gains": "impôt sur les gains", "clearing": "compensation",
    "withdrawal": "retraits", "network": "réseau", "other": "autres",
    "unknown_effect": "début d’effet inconnu", "unknown_end": "fin d’effet non précisée",
    "expired": "période expirée", "future": "postérieur à la séance",
    "consultation_missing": "consultation non datée", "retrospective": "consulté après la date de référence",
    "review_missing": "revue non datée", "review_due": "revue échue",
    "reference_incomplete": "référence incomplète", "synthetic": "fictif",
    "incomplete_coverage": "périmètre partiel", "jurisdiction_unknown": "juridiction non confirmée",
    "missing": "date absente", "stale": "date antérieure", "source_missing": "source absente",
    "constant_assumed": "change constant supposé", "unknown": "inconnu", "partial": "période incomplète",
    "documented": "documenté", "split_adjusted": "divisions de titres prises en compte",
    "raw": "cours bruts", "total_return": "rendement total", "incomplete": "séance incomplète",
    "short_day": "séance raccourcie", "duplicate": "doublon", "invalid_ohlc": "prix invalides",
    "off_grid": "hors grille horaire",
}


def describe(value):
    return esc(DETAIL.get(value, value)) if value is not None else "inconnu"


def basis_panel(plan):
    basis = plan["basis"]
    title = ("Hypothèses à vérifier pour cette séance" if basis["status"] == "conditional"
             else "Hypothèses déclarées pour cette séance")
    fees, tax = basis["fees"], basis["tax"]

    show = describe

    def labels(values):
        if values is None:
            return "non précisées"
        return ", ".join(show(x) for x in values) or "aucune déclarée"

    def details(item):
        from basis import review_reason
        review = (f"Première revue le {show(item['due'])} ({esc(review_reason(item))}). "
                  f"Cadence de {show(str(item['cadence_days']))} jours, échéance interne {show(item['policy_due'])}, "
                  f"catalogue {show(item['next_review'])}. Ces rappels ne valident pas le tarif. "
                  if item.get("due") else f"Revue prévue {show(item['next_review'])}. ")
        return (
            f"{show(item['source'])} · version {show(item['version'])} · périmètre {show(item['scope'])}. "
            f"Début d’effet {show(item['effective_from'])}, fin {show(item['effective_until'])}. "
            f"Consultation {show(item['consulted_on'])}. {review}"
            f"Exclusions de la source · {labels(item['excluded'])}. "
            f"Réserves · {labels(item['issues'])}."
        )

    def fx(direction):
        item = basis[direction]
        return (f"{fmt(item['per_base'], 9).rstrip('0').rstrip(',')} "
                f"({show(item.get('as_of'))} · {show(item.get('source'))}"
                + (" · " + labels(item["issues"]) if item["issues"] else "") + ")")

    return f"""<section class="fine"><h2>{title}</h2>
<p>Compte {show(basis['base'])}, cotation {show(basis['quote'])}, unité {show(basis['price_unit'])}.
Pour 1 {show(basis['base'])}, change à l’entrée {fx('fx_entry')} et à la sortie {fx('fx_exit')}
en {show(basis['quote'])}. Budgets datés du {show(basis['limits'].get('as_of'))},
exécution du {show(basis['execution'].get('as_of'))}.</p>
<p>Juridiction supposée · {show(tax['jurisdiction'])}. Taxe par sens {fmt(tax['per_leg_bps']/100, 4)} %,
plafond {fmt(tax['cap_per_leg_base']) + ' ' + show(basis['base']) if tax['cap_per_leg_base'] else 'non appliqué'}.
Prélèvements additionnels à l’achat {fmt(tax['buy_levy_bps']/100, 4)} %, à la vente {fmt(tax['sell_levy_bps']/100, 4)} %.
Fiscalité personnelle hors calcul. Aucune vérification en ligne.</p>
<small>Frais · {details(fees)}</small><small>Taxe · {details(tax)}</small></section>"""


def dated_checks(view, labels):
    """Keep provenance of optional local profiles separate from the current cost scenario."""
    from engine import REASONS

    rows = [r for r in view["cases"] if "known_at" in r]
    if not rows:
        return ""
    unit, quote = esc(view["base"]), esc(view["quote"])
    origin = ("Profils de financement fictifs présents" if any(r["synthetic"] for r in rows)
              else "Profils de financement déclarés")
    items = []
    for r in rows:
        where = f"{esc(r['date'])} à {esc(r['at'])} · profil connu à {esc(r['known_at'][11:])}"
        reasons = [esc(labels.get(k, REASONS.get(k, k))) for k in r["reasons"]]
        status = "Exclu · " + " · ".join(reasons) if reasons else "Finançable"
        lines = []
        if "costs" in r:
            c, caps, cal = r["costs"], r["limits"], r["calendar"]
            stamp = cal["as_of"] if cal else "non attesté"
            fee_day = r["fees_checked_for"] or "date inconnue"
            sale = fmt(c["exit_per_base"], 6) if c["exit_per_base"] is not None else "inconnu"
            rates = (f"{fmt(c['per_base'], 6)} / {sale} "
                     f"{quote} par {unit}" if unit != quote else "devise identique")
            lines.append(f"Calendrier du {esc(stamp)} · frais du {esc(fee_day)} · change entrée / sortie {rates}.")
            lines.append(f"Disponible {fmt(max(0, caps['cash']-caps['reserve']))} {unit} · "
                         f"plafond de perte {fmt(caps['risk'])} {unit} · "
                         f"reste du jour {fmt(max(0, caps['daily_remaining']-caps['committed_risk']))} {unit}.")
        for key, name in (("signal_check", "Clôture"), ("open_check", "Ouverture")):
            x = r.get(key)
            if x and x.get("held_cash") is not None:
                lines.append(f"{name} à {fmt(x['price'], 6)} {quote} · Débit maximal à financer, "
                             f"sortie comprise {fmt(x['held_cash'], 6)} "
                             f"{unit} · perte sous choc {fmt(x['held_loss'], 6)} {unit}.")
        if r["included"]:
            lines.append("Sortie non chiffrable." if r["net"] is None else
                         f"Brut {signed(r['gross'])} − coûts {fmt(r['cost'], 6)} = net {signed(r['net'])} {unit} "
                         "avant arrondi.")
        tag = "fictif" if r["synthetic"] else "déclaré"
        items.append(f"<li><b>{where} ({tag})</b><br>{status}<small>{' '.join(lines)}</small></li>")
    title = "Détail du profil daté" if len(rows) == 1 else f"Détail des {len(rows)} profils datés"
    return (f"<small>{origin}. Les volumes ultérieurs ne servent pas à sélectionner ces cas.</small>"
            f"<details><summary>{title}</summary><ul>{''.join(items)}</ul></details>")


def history_execution(x, unit):
    if not x["considered"]:
        return "<p>Aucun plan finançable pour étudier les volumes après le signal.</p>"

    def states(name):
        counts = x[name]
        return "".join(f"<td>{counts[k]}</td>" for k in ("missing", "zero", "insufficient", "sufficient"))

    result = ("Moyenne et fréquence positive indisponibles." if not x["assumed"] else
              f"{x['positive_net']} nets positifs, {x['negative_net']} négatifs et {x['zero_net']} nuls. "
              f"Net moyen conditionnel {signed(x['mean_net'])} {unit}.")
    other = x["unsupported_price_results"]
    warning = (f"<p>Sur les {other['priced']} cas chiffrés sans volume suffisant établi, le modèle de prix "
               f"compte {other['negative_net']} pertes, {other['positive_net']} gains et "
               f"{other['zero_net']} résultats nuls. Somme théorique des nets "
               f"{signed(other['total_net'])} {unit}, incluse dans le bilan initial.</p>"
               if other["priced"] else "")
    targets = (f"Cibles touchées sans volume suffisant établi pour l’aller-retour · "
               f"{x['missed_target']} sur {x['target_touches']} cibles."
               if x["target_touches"] else "Aucune cible touchée.")
    return f"""<h4>Volumes après le signal</h4>
<p><b>{x['assumed']} sorties chiffrées compatibles sur {x['considered']} plans finançables.</b>
{x['unconfirmed']} incertaines, dont {x['without_liquidity']} sans volume suffisant établi
et {x['unpriced']} avec volumes compatibles mais tarif inconnu. {result}</p>{warning}
<table><thead><tr><th>Bougie</th><th>Volume absent</th><th>Nul</th><th>Insuffisant</th>
<th>Suffisant pour un sens</th></tr></thead><tbody>
<tr><th>Entrée suivante</th>{states('entry_volume')}</tr>
<tr><th>Première sortie théorique</th>{states('exit_volume')}</tr></tbody></table>
<p>{targets}
Volume partagé insuffisant dans {x['shared_volume_shortfall']} cas.</p>
<small>Au moins la quantité à chaque sens, ou deux fois la quantité sur une bougie commune.
Aucun report vers une bougie plus favorable. Un volume agrégé ne prouve aucune exécution.
Cette sélection après coup ne remplace ni les pertes ni la moyenne du groupe initial.</small>"""


def history_funding(history, unit):
    from engine import REASONS

    f = history["fundable"]
    reasons = {
        "no_snapshot": "profil daté absent", "future_snapshot": "profil connu après le signal",
        "calendar": "séance non couverte", "price_basis": "unité ou ajustement inconnu",
        "capacity_unknown": "capacité inconnue", "fees_date": "barème non justifié à la date",
        "tax_date": "taxes non justifiées à la date", "limits_date": "budget non daté pour la séance",
        "execution_date": "exécution non datée", "signal_price": "seuils invalides à la coupe",
        "signal_volume_missing": "volume manquant", "signal_volume_zero": "volume nul",
        "signal_volume_insufficient": "volume insuffisant",
        "fx_entry_date": "change d’entrée non justifié", "fx_exit_date": "change de sortie non justifié",
    }
    counts = " · ".join(f"{n} × {esc(reasons.get(k, REASONS.get(k, k)))}" for k, n in f["primary"].items())
    zero = (" La trésorerie disponible du scénario de référence est nulle."
            if history["assumptions"]["scenario_zero_cash"] else "")
    result = ("Aucun taux de réussite ni net moyen calculable." if not f["priced"] else
              f"{f['positive_net']} nets positifs sur {f['priced']} chiffrés "
              f"({fmt(100*f['win_rate'])} %), {f['negative_net']} négatifs et {f['zero_net']} nuls. "
              f"Moyenne {signed(f['mean_net'])} {unit}.")
    return f"""<h3>Historique finançable au signal et à l’ouverture suivante</h3>
<p><b>{f['n']} sur {f['considered']} signaux examinés avec les profils datés</b> · {f['excluded']} exclus ·
{f['unpriced']} signaux retenus sans prix de sortie exploitable. {result}{zero}</p>
<p>Motif principal par exclusion · {counts or 'aucun'}.</p>
<small>Quantité fixe. Frais, change, calendrier et enveloppe déclarés avant chaque signal.
Risque en gap et chocs contrôlés à la coupe puis à l’ouverture. Aucun report du budget courant sur le passé.
Le volume de la bougie du signal ne prouve aucune exécution. Le détail daté figure dans le JSON privé.</small>
{history_execution(history["fundable_execution"], unit)}
{dated_checks(f, reasons)}"""


def html_report(doc, original=None):
    from economics import Costs

    s, p, a, price = doc["sim"], doc["sizing"], doc["costs"], doc["levels"]
    h, full, data = doc["history"], doc["intact"], doc["data"]
    unit, quote = esc(a["base"]), esc(a["quote"])

    def money(x):
        return signed(x) + " " + unit

    def prop(n):
        return freq(n, s["n"])

    execution = doc["execution"]
    volume_only = execution["volume_only"]
    volume_mean = money(volume_only["mean_net"]) if volume_only["mean_net"] is not None else "inconnue"
    entry_volume = {"missing": "absent", "zero": "nul", "insufficient": "insuffisant",
                    "sufficient": "compatible avec la quantité"}[execution["entry_volume_state"]]
    capacity = {"unknown": "inconnue", "insufficient": "insuffisante",
                "sufficient": "déclarée suffisante"}[execution["capacity"]]
    conditional = ("Aucune moyenne disponible." if execution["mean_net"] is None else
                   f"Moyenne conditionnelle de {money(execution['mean_net'])} sur les seules sorties chiffrées.")
    no_fill = doc["intact_no_fill"]
    missed = "Montant hors barème." if no_fill is None else (
        f"Moyenne nette de {money(no_fill['mean_net'])} si aucune vente à l’objectif n’aboutit "
        "sur ces mêmes séances. Seuls le stop et la sortie à l’heure restent actifs."
    )
    name = esc(doc["symbol"])
    origins = doc["provenance"]
    labels = {"synthetic": "fictifs", "unknown": "origine à vérifier",
              "historical": "historiques déclarés", "declared": "déclarés"}
    kind = ("Données fictives" if doc["synthetic"] else
            "Origine à vérifier" if "unknown" in origins.values() else "Rejeu historique")
    timing = {"stale": "Signal périmé, rejeu historique seulement",
              "at_cut": "Signal à la dernière clôture observée",
              "historical": "Rejeu daté, sans suivi en direct"}[data["timing"]]
    title = {
        "BLOCK": "Écarter le scénario",
        "REVIEW": "Vérifications nécessaires",
        "PAPER": "Scénario fictif à examiner",
    }[doc["state"]]
    reason = esc(doc["messages"][0]) if doc["messages"] else "Essai sur papier seulement."
    tick_digits = max(2, len(f"{doc['model']['tick']:.8f}".rstrip("0").split(".")[-1]))
    levels = (
        f"Entrée {fmt(price['entry'], tick_digits)} · Objectif {fmt(price['target'], tick_digits)} · "
        f"Stop {fmt(price['stop'], tick_digits)} {quote}"
    )
    # Use the fees frozen in the report. Do not fetch a newer schedule or modify the report.
    scenarios = scenario_lines(Costs(**a), price, p["quantity"], p)
    verdict = esc(readable_verdict(headline(doc["state"], p, doc["blocks"], a["base"])))
    basis = "Hypothèses à vérifier" if p["basis"]["status"] != "documented" else "Hypothèses déclarées"
    contacts = "".join(
        f'<tr><th scope="row">{label}</th><td>{fmt(s["counts"][key], 0)}</td><td>{prop(s["counts"][key])}</td></tr>'
        for key, label in (("target", "Objectif d’abord"), ("stop", "Stop d’abord"), ("time", "Sortie à l’heure"))
    )
    reference = ""
    if original:
        ref, cut = [original[t] for t in ("16:00", "15:55")]
        lines = ""
        for label, obs in (
            ("Méthode d’origine à 16 h", ref["counts"]),
            ("Même méthode à 15 h 55", cut["counts"]),
            ("Par blocs à 15 h 55", list(s["counts"].values())),
        ):
            lines += (
                "<tr><td>"
                + label
                + "</td>"
                + "".join("<td>" + freq(v, sum(obs)) + "</td>" for v in obs)
                + "</tr>"
            )
        reference = f"""<section><h2>Pourquoi le résultat change</h2>
        <table><thead><tr><th>Calcul</th><th>Objectif</th><th>Stop</th><th>Temps</th></tr></thead>{lines}</table>
        <p>Le Reel utilise les bougies de Tesla du 19 octobre 2026 à 10 h 15 et des tirages sur les 59 séances antérieures. Le programme d’origine va jusqu’à 16 h par défaut. La deuxième ligne respecte l’heure de sortie annoncée. La troisième garde les mouvements successifs par blocs et traite les écarts d’ouverture.</p>
        <p>Sur les 33 signaux passés du calcul initial, 13 ont atteint l’objectif, 15 le stop et 5 aucun des deux. Il s’agit d’observations historiques distinctes des tirages.</p>
        <small>Source publique · github.com/Jakeschincariol/day-trader-skill · 3d0f4ef. Change constant du 16 octobre 2026, BCE.</small></section>"""
    history = "<p>Aucune règle historique équivalente n’est déclarée pour ce plan manuel.</p>"
    if h is not None:
        test = h["validation"]
        history = (
            f"<h3>Historique théorique à quantité fixe</h3><p>La même règle a produit "
            f"<b>{len(h['signals'])} signaux en {h['sessions']} séances</b>. "
            f"Avec le barème du scénario, {h['n']} entrées sont chiffrées et "
            f"{h['omitted'].get('unpriced', 0)} sont hors barème. "
            "Chaque essai commence à l’ouverture de la bougie suivante. "
            f"Après frais, {h['positive_net']} résultats positifs, {h['negative_net']} négatifs "
            f"et {h['zero_net']} nuls. Les signes sont comptés avant arrondi, avec une tolérance "
            f"de 10⁻¹⁰ {unit} plus une marge numérique de 8 × 2⁻⁵² × le débit d’entrée. "
            "Chaque jour a ses propres seuils.</p>"
        )
        if h["n"]:
            history += (
                f"<p>Résultat moyen de la règle rejouée de <b>{money(h['mean_net'])}</b> pour la quantité "
                "testée sur les seules entrées chiffrées. Frais et change du scénario maintenus constants sur les séances "
                "complètes. Aucune capitalisation ni limite de trésorerie rétroactive.</p>"
            )
        history += history_funding(h, unit)
        from study_html import assessment_text
        history += assessment_text(test["assessment"])
        if test["n"]:
            history += (
                f"<p>Sur {test['n']} essais chronologiques exploratoires, le score de Brier atteint "
                f"{fmt(test['brier_predicted'], 4)} pour le modèle et {fmt(test['brier_baseline'], 4)} "
                "pour la fréquence historique lissée. La règle qui vérifie les frais atteint "
                f"{fmt(test['brier_cost_rule'], 4)}, les séances intactes {fmt(test['brier_intact'], 4)}. "
                "Plus ce score est bas, plus les fréquences estimées se "
                f"rapprochent des résultats. Moyenne nette sur ces seuls essais {money(test['mean_net'])}. "
                "L’échantillon peut être insuffisant.</p>"
            )
    warnings = "".join("<li>" + esc(text) + "</li>" for text in doc["messages"][1:])
    if warnings:
        warnings = "<ul>" + warnings + "</ul>"
    info = ""
    evidence = doc["evidence"]
    publications = evidence["items"][:5]
    if evidence["halt_on_date"]:
        halt = evidence["halt_proof"] or next(x for x in evidence["items"]
                                             if x["kind"] == "halt" and x["published"][:10] == doc["date"])
        if halt not in publications:
            publications.append(halt)
    for item in publications:
        label = "Suspension · " if item.get("kind") == "halt" else ""
        info += (
            f"<li>{label}{esc(item['published'])} · {esc(item['title'])} <small>{esc(item['source'])} · "
            f"collecte {esc(item.get('collected_at') or 'inconnue')}</small></li>"
        )
    if info:
        info = "<section><h2>Publications importées</h2><ul>" + info + "</ul></section>"
    state = {
        "not_provided": "Aucun flux fourni", "no_matching": "Aucune publication confirmée à la coupe",
        "collection_unknown": "Heure de collecte inconnue",
        "stale": "Dernière publication antérieure à la séance",
        "available": "Publications présentes à la date de la séance",
    }[doc["evidence"]["status"]]
    coverage = data["coverage"]
    exclusions = ", ".join(f"{n} × {describe(k)}" for k, n in coverage["exclusions"].items())
    info = f"""<section><h2>Couverture des données</h2>
    <p>Du {esc(coverage['from'])} au {esc(coverage['through'])}, séance en cours incluse,
    {coverage['sessions_used']} dates utilisées pour {coverage['expected_sessions']} attendues.
    Nombre de séances manquantes · {coverage['missing_sessions']}.
    Premières dates concernées · {esc(', '.join(coverage['missing_dates']) or 'aucune')}.
    Hors calendrier · {coverage['unexpected_sessions']}. Fermetures documentées · {coverage['documented_closures']}.</p>
    <p>Calendrier · {describe(coverage['calendar_status'])} ({esc(coverage['calendar_as_of'] or 'date inconnue')}).
    Ajustements · {describe(coverage['adjustment'])}. Exclusions · {exclusions or 'aucune'}.</p>
    <small>Sans calendrier couvrant la période, le décompte suppose des séances du lundi au vendredi.
    {state}. {'Heure de collecte inconnue pour certaines publications écartées.' if doc['evidence']['collection_unknown'] else ''}
    Publication en heure du marché ({esc(doc['timezone'])}). Collecte avec décalage UTC de la source.
    Un flux incomplet ne permet pas de conclure à l’absence d’événement.</small></section>""" + info
    from agenda import summary
    info += summary(doc["evidence"]["calendar"])
    fee = p["target_fees"]
    tariff = esc(a.get("tariff", "CUSTOM"))
    sale_rate = a.get("exit_per_base") or a["per_base"]
    if a.get("brackets"):
        charges = f"Barème {tariff}, {len(a['brackets'])} tranches. Vérifier les changements de palier."
    else:
        sale = a.get("sell_bps")
        charges = f"Barème {tariff}. Courtage {fmt(a['commission_bps'] / 100, 4)} % à l’achat, {fmt((sale if sale is not None else a['commission_bps']) / 100, 4)} % à la vente, minimum {fmt(a['minimum_quote'])} {quote}."
        if a.get("per_share_quote"):
            charges += f" Par titre {fmt(a['per_share_quote'], 5)} {quote}."
        if a.get("maximum_quote") or a.get("maximum_bps"):
            charges += " Plafond de commission appliqué selon le barème."
    if a.get("fixed_quote"):
        charges += f" Forfait additionnel {fmt(a['fixed_quote'])} {quote}."
    if a.get("buy_levy_bps") or a.get("sell_levy_bps"):
        charges += f" Prélèvements additionnels achat {fmt(a.get('buy_levy_bps', 0) / 100, 4)} %, vente {fmt(a.get('sell_levy_bps', 0) / 100, 4)} %."
    if p["schedule"]:
        charges += f" Date de consultation du catalogue {esc(p['schedule']['checked'])}. Source {esc(p['schedule']['source'])}."
    if p["fees_checked_for"]:
        charges += f" Frais déclarés vérifiés pour le {esc(p['fees_checked_for'])}."
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>{name} · Trade Replay Lab</title><style>{STYLE}</style></head>
<body><main><header>
<h1>{name} <span>× {p["quantity"]} · {kind}</span><strong class="verdict {esc(doc['state'])}">{verdict}</strong></h1>
<p>Perte retenue <b>{subcent(p["guard_loss"])} {unit}</b> pour un budget de {subcent(p["risk_budget"])} {unit}.
{title}. {reason.rstrip('.')}.</p>
<p>{levels} · {esc(doc["date"])} · {esc(doc["at"])} → {esc(doc["until"])} · {esc(doc["timezone"])}</p>
<small><b>{basis}.</b> Compte {unit}, cotation {quote}. Cours {labels[origins['prices']]}.
Paramètres {labels[origins['assumptions']]}. {timing}. Dernière clôture considérée à {esc(data["last_closed"])}.</small>
</header>
{scenario_table(scenarios, p, a)}
<small>Frais aller-retour dans la devise du compte. Net = brut − coûts des deux sens, avant arrondi d’affichage.</small>
<details><summary>Sources, change et hypothèses fiscales</summary>{basis_panel(p)}</details>
<section><h2>Premier prix couvrant les coûts</h2><p>Vente limite exécutée à
<b>{fmt(p["break_even_limit"], tick_digits)} {quote}</b> ou sortie au marché à
<b>{fmt(p["break_even_market"], tick_digits)} {quote}</b> avant dégradation du prix.
Un changement de palier peut faire repasser le net sous zéro.</p>
<small>Brut = quantité × (sortie ÷ change de sortie − entrée ÷ change d’entrée).</small>
<small>À l’objectif, en {unit} · Courtage {fmt(fee["commission"])} · Taxe {fmt(fee["tax"])} · Change {fmt(fee["fx"])} · Glissement {fmt(fee["slippage"])} · Écart achat-vente {fmt(fee["spread"])}</small></section>
{risk_panel(p, a)}
<section><h2>Exécution hypothétique sur papier · séances entières</h2>
<p>Volume d’entrée {entry_volume}. Capacité de remplissage {capacity}.
Sur {execution['sessions']} séances, <b>{execution['assumed']} sorties papier étayées</b>,
dont {execution['positive_net']} positives après frais. {execution['unconfirmed']} sorties restent incertaines,
dont {execution['unpriced']} hors barème. {conditional}</p>
<p>Hypothèse distincte de volume seul · {volume_only['assumed']} sorties simulées,
moyenne nette {volume_mean}. Elle suppose la capacité suffisante et poursuit
les {execution['missed_target']} contacts sans volume à l’objectif jusqu’au stop ou à l’échéance.</p>
<small>Ces variantes restent hors solde. Un contact de prix ou un volume agrégé ne garantit aucune exécution.</small></section>
<section><h2>Rejeu des prix sous hypothèse de remplissage</h2>
<p>{fmt(s["n"], 0)} trajectoires sur {data["sessions"]} séances sources.</p>
<small>Les trajectoires, séances entières et tests de la règle ci-dessous chiffrent des contacts de prix.
Les résultats conditionnels supposent des exécutions intégrales, même en l’absence de volume.</small>
{chart(doc)}<small>La zone ombrée couvre les quantiles 10 à 90 % du cours simulé, avant les sorties.
La ligne verte suit la médiane de 512 trajectoires illustratives.</small>
<table><thead><tr><th scope="col">Première issue</th><th scope="col">Trajectoires</th>
<th scope="col">Fréquence simulée</th></tr></thead><tbody>{contacts}</tbody></table>
<p><b>{prop(s["positive_gross"])}</b> des trajectoires finissent en gain brut. Il en reste <b>{prop(s["positive_net"])}</b> après coûts. Un objectif atteint peut malgré tout laisser une perte nette.</p>
<p>Moyenne simulée de <b>{money(s["mean_net"])}</b>. En gardant la suite de chaque séance source intacte, elle est de <b>{money(full["mean_net"])}</b>. Moyenne des 5 % de trajectoires les plus défavorables <b>{money(s["worst_five_mean"])}</b>.</p></section>
{reference}<section><h2>Contrôle sur le passé</h2><p>{esc(doc["method_evidence"]["notice"])}</p>
<p>{missed}</p>{history}{warnings}</section>{info}
<section class="fine"><h2>Hypothèses et limites</h2><p>Séances du {data["from"]} au {data["through"]}. {data["skipped"]} séance(s) écartée(s). Blocs de {doc["model"]["block"] * 5} minutes. Tirage reproductible n° {doc["model"]["seed"]}. L’entrée au dernier cours connu est théorique. Les écarts, interruptions et frais réels peuvent aggraver la perte.</p>
<p>Pour 1 {unit}, {fmt(a["per_base"], 6)} {quote} à l’entrée et {fmt(sale_rate, 6)} {quote} à la sortie.
{charges} Taxe {fmt(a["tax_bps"] / 100, 3)} % ({'plafond de ' + fmt(a['tax_cap_base']) + ' ' + unit if a['tax_cap_base'] else 'sans plafond'}), change {fmt(a["fx_bps"] / 100, 3)} % par sens.
Glissement {fmt(a["slippage_bps"] / 100, 3)} % et demi-écart achat-vente {fmt(a["spread_bps"] / 200, 4)} %
par exécution hors vente limite à l’objectif. Hors fiscalité finale.</p>
<p>Exercice de simulation. Le résultat ne prédit pas un rendement futur. Aucun ordre transmis.</p>
<small>Trade Replay Lab · {esc(doc["version"])} · {esc(doc["id"][:16])}</small></section>
</main></body></html>"""


PAPER_STYLE = """
*{box-sizing:border-box}
:root{--ink:#162f2b;--paper:#faf9f5;--accent:#10594b;--alert:#8b381f;--muted:#435e57;--rule:#c9d2ca}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{max-width:62rem;margin:auto;padding:clamp(20px,4vw,48px) clamp(16px,4vw,42px);overflow-wrap:anywhere}
header{margin-bottom:20px}
h1,h2,h3,p{margin:0}
h1,.verdict,h2,caption{font-family:Georgia,serif;line-height:1.2}
h1,.verdict{font-size:clamp(26px,3.8vw,38px);font-weight:600}
.verdict{display:block;color:var(--ink);margin-top:7px}
.rounding{border-left:2px solid var(--rule);padding-left:12px;margin:12px 0}
h2,caption{font-size:clamp(20px,2.4vw,24px);font-weight:600;text-align:left;margin-bottom:10px}
h3{font-size:17px;margin:20px 0 6px}
p{margin-top:9px}small,.context,footer{font-size:14px;color:var(--muted)}
small{display:block;margin-top:8px}.context{margin:0 0 6px}
section,footer{margin-top:24px;padding-top:20px;border-top:1px solid var(--rule)}
.loss,.BLOCK,.REVIEW{color:var(--alert)}.gain,.PAPER{color:var(--accent)}
.loss,.gain{font-weight:650}
a,summary{color:var(--accent);font-weight:600;text-underline-offset:3px}
summary{cursor:pointer;padding:5px 0}
details{margin-top:12px}details section{margin-top:6px;padding-top:12px}
a:focus-visible,summary:focus-visible,.scroll:focus-visible{outline:2px solid currentColor;outline-offset:3px}
ul{padding-left:20px}li{margin:5px 0}
.scroll{overflow:auto;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:15px;margin-top:12px}
.scroll table{margin-top:0}
th,td{padding:9px 7px;text-align:right;border-bottom:1px solid var(--rule);vertical-align:baseline}
th{font-weight:600}
thead th{font-size:14px;color:var(--muted)}
th:first-child,td:first-child{text-align:left;padding-left:0}th:last-child,td:last-child{padding-right:0}
.results td{white-space:nowrap}
.results td:last-child{white-space:normal}
@media screen and (max-width:700px){
 .results,.results tbody,.results tr{display:block}
 .results caption{display:block}
 .results thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .results tbody th{display:block;color:var(--accent);border-top:1px solid var(--rule);border-bottom:none;padding:9px 0 3px}
 .results td{display:grid;grid-template-columns:45% minmax(0,1fr);gap:8px;padding:3px 0;white-space:normal;border:0}
 .results td::before{content:attr(data-label);color:var(--muted);text-align:left}
 .results tr{padding-bottom:8px}
}
@media print{
 body{background:white;color:black;font-size:10pt}main{max-width:none;padding:0}
 h1,.verdict{font-size:19pt}h2,caption{font-size:14pt}h3{font-size:11pt}
 small,.context,footer,table,thead th{font-size:9pt}th,td{padding:4px}
 section,footer{padding-top:10px;margin-top:12px}header{margin-bottom:12px}
 .scroll{overflow:visible}details::details-content{content-visibility:visible}
 header,article,tr,aside,.results{break-inside:avoid}h1,h2,h3,summary,caption{break-after:avoid}
}
"""


STYLE = PAPER_STYLE + """
h1{font:600 16px/1.45 system-ui,sans-serif;color:var(--muted)}
.chart{display:block;width:100%;margin-top:10px;font-size:16px;font-weight:600}
.fine{font-size:15px}.fine h2{font-size:20px}
.scroll table:not(.results){min-width:42rem;overflow-wrap:normal}
@media print{.chart{max-height:215px}.fine,h1{font-size:10pt}.scroll table:not(.results){min-width:0}}
"""
