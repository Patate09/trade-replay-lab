"""Standalone MIT teaching example. Read ONLY the eight fictional FICT fields from stdin."""
import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from html import escape

# This small adapter can live in another project. It needs no imports from the lab.
# Each value has already been rounded separately in the two published examples.
EXPECTED = {
    "gross_target": Decimal("8.863636"), "target_friction": Decimal("7.546967"),
    "target_net": Decimal("1.316670"), "break_even_limit": Decimal("103.16"),
    "stop_net": Decimal("-13.503238"), "gap_5_net": Decimal("-36.132538"),
    "risk_budget": Decimal("35"), "blocks": ["gap_budget", "stress_budget"],
}
LIMIT = 4096


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError
    return dict(pairs)


def reject(_):
    raise ValueError


def read_example(raw):
    """Check the exercise contract, never authenticate a sender or process an arbitrary case."""
    if len(raw) > LIMIT:
        raise ValueError
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject,
                     parse_float=Decimal, parse_int=Decimal)
    if not isinstance(row, dict) or row != EXPECTED:
        raise ValueError
    return row


def exercise(row, lang):
    fr = lang == "fr"

    def tr(en, french):
        return french if fr else en

    def num(value, places=2):
        text = f"{value:.{places}f}"
        return text.replace(".", ",") if fr else text

    gross, cost, net = (row[k] for k in ("gross_target", "target_friction", "target_net"))
    stop, gap = -row["stop_net"], -row["gap_5_net"]
    budget = row["risk_budget"]
    excess = gap - budget
    threshold = 100 * stop / (net + stop)
    interest = Decimal("465.180149") * Decimal("0.02") * 340 / 525600
    facts = tr("Fictional FICT · 3 March 2025 · 5 units at 101.50 USD · 1.10 USD per EUR",
               "Cas fictif FICT · 3 mars 2025 · 5 unités à 101,50 USD · 1,10 USD par EUR")
    title = tr("Why is a positive net gain still blocked?", "Pourquoi bloquer malgré une cible positive ?")
    figures = [
        (tr("Net at target", "Net à la cible"), "+" + num(net)),
        (tr("Net at stop", "Net au stop"), num(-stop)),
        (tr("Net after a 5% gap", "Net après un gap de 5 %"), num(-gap)),
    ]
    questions = [
        (tr("How do costs change the target gain?", "Comment les coûts réduisent-ils le gain à la cible ?"),
         tr("Gross = 5 × (103.45 − 101.50) / 1.10. Deduct commissions, FX, fictitious tax and slippage before rounding.",
            "Brut = 5 × (103,45 − 101,50) / 1,10. Retirer courtage, change, taxe fictive et glissement avant arrondi.")
         + f" {num(gross, 6)} − {num(cost, 6)} ≈ {num(net, 6)} EUR. "
         + tr("The net uses unrounded values. The first break-even limit price is ",
              "Le net utilise les valeurs avant arrondi. Le premier prix limite à l’équilibre est ")
         + num(row["break_even_limit"]) + " USD."),
        (tr("What if the stop is crossed?", "Que se passe-t-il si le prix franchit le stop ?"),
         tr("A fill at 100.20 × 0.95 = 95.19 USD adds ", "Une exécution à 100,20 × 0,95 = 95,19 USD ajoute ")
         + num(gap - stop) + tr(" EUR to the loss. Over budget by ", " EUR à la perte. Dépassement de ")
         + f"{num(gap)} − {num(budget)} = {num(excess)} EUR. "
         + tr("A larger loss is possible. The separate stress also breaches the budget.",
              "La perte peut être supérieure. Le scénario de stress dépasse aussi le budget.")),
        (tr("How often would the target have to be reached?", "Quelle fréquence de cibles pour atteindre l’équilibre ?"),
         tr("With only a target and a stop, ", "Avec la cible et le stop comme seules sorties, ")
         + f"{num(stop, 6)} / ({num(net, 6)} + {num(stop, 6)}) ≈ {num(threshold)} %. "
         + tr("This is a threshold. A gap or time exit changes it. It predicts no frequency.",
              "Ce seuil change en cas de gap ou de sortie à échéance. Il ne prédit aucune fréquence.")),
        (tr("What about the same capital over the same time?", "Et sur la même durée avec le même capital ?"),
         tr("The bundled profile assumes fictional savings at 2% a year, effective immediately, with no fees or tax. ",
            "Le profil fourni suppose une épargne fictive à 2 % par an, avec effet immédiat, sans frais ni impôts. ")
         + f"{num(Decimal('465.180149'), 6)} × {num(Decimal('0.02'))} × 340 / 525600 ≈ {num(interest, 8)} EUR. "
         + tr("Next-day accrual would give 0 EUR.", "Avec effet le lendemain, les intérêts seraient nuls.")),
    ]
    source = tr("Paper exercise only. Prices, FX, tax, capital and minutes come from the FICT example and its profile. "
                "Personal tax is excluded. No orders, advice or return forecast.",
                "Exercice sur papier uniquement. Les prix, le change, la taxe, le capital et la durée viennent de "
                "l’exemple FICT et de son profil. Fiscalité personnelle exclue. Aucun ordre, conseil ni prévision de rendement.")
    task = tr(f"The loss budget is {num(budget)} EUR. By how much does the gap exceed it?",
              f"Le budget de perte est de {num(budget)} EUR. De combien le gap le dépasse-t-il ?")
    return title, facts, figures, task, questions, source


def render(row, lang="en", html=False):
    if lang not in ("en", "fr") or row != EXPECTED:
        raise ValueError
    title, facts, figures, task, questions, source = exercise(row, lang)
    verdict = "BLOCK · " + " + ".join(row["blocks"])
    if not html:
        return "\n".join([verdict, title, facts, *(f"{label} = {amount} EUR" for label, amount in figures), task,
                          *(f"\n{i}. {q}\n{a}" for i, (q, a) in enumerate(questions, 1)), "\n" + source])
    values = "".join(f"<div><dt>{escape(label)}</dt><dd>{amount} EUR</dd></div>" for label, amount in figures)
    panels = "".join(f"<details><summary>{i:02} · {escape(q)}</summary><p>{escape(a)}</p></details>"
                     for i, (q, a) in enumerate(questions, 1))
    badge = "BLOCK · EXERCICE SUR PAPIER" if lang == "fr" else "BLOCK · PAPER EXERCISE"
    hint = "Ouvrir les questions pour voir les calculs." if lang == "fr" else "Open the questions to see the math."
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>FICT · {escape(title)}</title><style>{STYLE}</style></head>
<body><main><header>TRADE REPLAY LAB <span>{badge}</span></header>
<h1>{escape(title)}</h1><p>{escape(facts)}</p><dl>{values}</dl>
<p><strong>{escape(task)}</strong><br>{hint}</p>{panels}
<footer>{escape(source)}<br><code>{escape(verdict)}</code></footer></main></body></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f6f5ef;color:#142e36;font:1rem/1.5 system-ui,sans-serif}
main{max-width:54rem;margin:auto;padding:clamp(1rem,4vw,3rem)}
header{display:flex;flex-wrap:wrap;gap:.5rem;justify-content:space-between;font-size:.8rem;
font-weight:750;letter-spacing:.06em;border-bottom:2px solid;padding-bottom:1rem}
span,div:last-child dd{color:#982a12}h1{font:600 clamp(2rem,4vw,3.2rem)/1.1 Georgia,serif;margin:1.75rem 0 1rem}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(13rem,100%),1fr));gap:.6rem;margin:1.6rem 0}
div{background:white;border:1px solid #ccd6d2;padding:1rem;border-radius:.5rem}
div:last-child{background:#ffeadc;border-color:#e6ab8a}dd{font-size:1.55rem;font-weight:700;margin:.3rem 0 0}
dd,p{font-variant-numeric:tabular-nums}details,footer{border-top:1px solid #b5c5c6}
summary{cursor:pointer;padding:1rem 0;font-weight:650}summary:focus-visible{outline:3px solid #146156}
details p{margin:0 0 1.2rem;max-width:72ch}footer{padding-top:1rem;font-size:.86rem}
code{font-size:.82rem;overflow-wrap:anywhere}strong{font-weight:650}
@media print{body{background:white;font-size:10pt}main{padding:0}details{break-inside:avoid}
details::details-content{content-visibility:visible}details>p{display:block}summary{padding:.35rem 0}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lang", choices=("en", "fr"), default="en")
    parser.add_argument("--html", action="store_true", help="Print an offline worksheet as UTF-8 HTML")
    args = parser.parse_args()
    if sys.stdin.isatty():
        parser.exit(2, "Pipe the fictional example into this script. See docs/reuse.md.\n")
    try:
        row = read_example(sys.stdin.buffer.read(LIMIT + 1))
    except (ValueError, InvalidOperation, RecursionError):
        parser.exit(2, "FICT only. Use examples/costs.py or examples/costs.mjs.\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print(render(row, args.lang, args.html))


if __name__ == "__main__":
    main()
