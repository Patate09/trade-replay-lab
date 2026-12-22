"""One-page local decision aid. No simulation, request, order or journal write."""

from __future__ import annotations

from dataclasses import MISSING, asdict, fields
from html import escape as esc

from common import RELEASE, Problem, fresh_folder, save, strictly_json, write_file
from economics import Costs, Limits
from engine import Profile, REASONS, parse_case, verify_report
from history_check import method_evidence
from market import Market
from funding import envelope, funding
from reconcile import line
from report import basis_panel, fmt, headline, recovery_notice, signed

LEVELS = ("entry", "stop", "target")
OPTIONS = ("symbol", *LEVELS, "qty", "date", "at", "until")
NAMES = {"target": "Cible limite", "stop": "Stop", "gap": "Gap de 5 %", "time": "Échéance au palier"}
LABELS = {"commission": "Courtage", "tax": "Taxes", "fx": "Change",
          "spread": "Écart achat-vente", "slippage": "Glissement"}


class Missing(Problem):
    def __init__(self, names):
        self.names = list(names)
        super().__init__("Champs manquants · " + ", ".join(self.names))


def request(a):
    if not any((a.profile, a.plan, a.report)):
        raise Missing(["profile"])
    if not a.profile and any(getattr(a, k) is not None for k in OPTIONS):
        raise Problem("Ne pas modifier un plan ou un rapport. Utiliser --profile pour une autre hypothèse.")
    if a.report:
        doc = verify_report(strictly_json(a.report))
        from paper import freshness

        fields = ("symbol", "date", "at", "until", "timezone", "state", "levels", "costs", "sizing",
                  "funding", "id", "blocks", "cautions", "synthetic", "provenance", "method_evidence")
        data = {k: doc[k] for k in fields}
        if a.journal:
            from journal import opportunity_keys

            data["_opportunity"] = opportunity_keys(doc)
        if data["state"] == "PAPER":
            issue = freshness(doc)
            if issue:
                data.update(state="REVIEW", cautions=data["cautions"] + [issue])
        return data
    raw = strictly_json(a.profile or a.plan)
    if not isinstance(raw, dict):
        raise Problem("Profil ou plan JSON attendu")
    if a.profile:
        if "profile" not in raw:
            raw = {"profile": raw}
        missing = [k for k in OPTIONS[:5] if getattr(a, k) is None]
        if missing:
            raise Missing(missing)
        profile = raw["profile"]
        if not isinstance(profile, dict) or not isinstance(profile.get("limits"), dict):
            raise Missing(["profile.limits"])
        if a.symbol != raw.get("symbol") or a.qty != profile["limits"].get("quantity"):
            profile.get("basis", {}).pop("execution", None)
            profile["limits"].pop("max_fill_quantity", None)
        raw.update(symbol=a.symbol, levels={k: getattr(a, k) for k in LEVELS})
        for name in ("date", "at"):
            if getattr(a, name) is not None:
                raw[name] = getattr(a, name)
        if a.until is not None:
            profile["until"] = a.until
        profile["limits"]["quantity"] = a.qty
    return from_plan(raw)


def from_plan(raw):
    missing = [k for k in ("symbol", "date", "at", "profile") if not raw.get(k)]
    profile = raw.get("profile")
    if isinstance(profile, dict) and profile:
        for key, cls in (("", Profile), ("limits", Limits), ("market", Market), ("costs", Costs)):
            obj = profile.get(key) if key else profile
            if isinstance(obj, dict):
                prefix = "profile." + (key + "." if key else "")
                missing.extend(prefix + f.name for f in fields(cls)
                               if f.default is MISSING and f.default_factory is MISSING and obj.get(f.name) is None)
    if not isinstance(raw.get("levels", {}), dict):
        raise Problem("Trois niveaux de prix sont requis")
    missing.extend(k for k in LEVELS if raw.get("levels", {}).get(k) is None)
    if missing:
        raise Missing(missing)
    p, symbol, day, at, levels = parse_case(raw, arithmetic=True)
    plan = p.assess(levels, day, at)
    origin = p.origins(raw.get("synthetic"))
    synthetic = "synthetic" in origin.values()
    cautions = list(plan["cautions"])
    if synthetic:
        cautions.append("synthetic")
    if origin["prices"] == "unknown":
        cautions.append("origin_unknown")
    costs = asdict(p.costs)
    costs["brackets"] = [list(row) for row in p.costs.brackets]
    return {
        "symbol": symbol, "date": day, "at": at, "until": p.until, "timezone": p.market.timezone,
        "state": plan["state"], "blocks": plan["blocks"], "cautions": cautions,
        "synthetic": synthetic, "provenance": origin, "levels": dict(zip(LEVELS, levels)),
        "costs": costs, "sizing": plan, "funding": funding(p, levels, day),
        "method_evidence": method_evidence(None, origin, pretrade=True),
    }


def make_card(a):
    data = request(a)
    card = assemble(data, a.journal)
    if a.out:
        page = card_html(card)
        folder = fresh_folder(a.out)
        save(folder / "card.json", card)
        write_file(folder / "card.html", page)
    return card


def assemble(data, journal=None):
    caps, plan, levels = data["funding"], data["sizing"], data["levels"]
    costs = Costs.from_dict(data["costs"], data["costs"]["quote"])
    projection = envelope(caps, [caps])
    if journal:
        from journal import preview

        projection = preview(journal, data, data.pop("_opportunity", None))
        data["blocks"] = list(dict.fromkeys(data["blocks"] + projection["blocks"]))
        if data["blocks"]:
            data["state"] = "BLOCK"
    verdict = headline(data["state"], plan, data["blocks"], costs.base, projection if journal else None)
    lines = {k: line(costs, levels["entry"], x, caps["quantity"], k)
             for k, x in (("target", levels["target"]), ("stop", levels["stop"]), ("gap", levels["stop"] * .95))}
    if plan["guard_exit"] == "time":
        # Like the other rows this uses the declared conversion. The reserve
        # can use a different FX assumption and is explained separately.
        lines["time"] = line(costs, levels["entry"], plan["guard_price"], caps["quantity"], "time")
    card = {
        "verdict": verdict, "state": data["state"], "paper_only": True, "schema": "trade-card/1",
        "version": RELEASE, **data, "lines": lines, "projection": projection,
        "includes_journal": bool(journal), "messages": [REASONS[k] for k in data["blocks"] + data["cautions"]],
    }
    return card


def price(x):
    return fmt(x, 10).rstrip("0").rstrip(",") if x is not None else "indisponible"


def quote_price(x):
    if x is None:
        return "—"
    return fmt(x) if round(x, 2) == round(x, 10) else price(x)


def threshold(rate):
    return fmt(100 * rate) + " %" if rate is not None else "non défini"


def subcent(value):
    return signed(value).lstrip("+") if value is not None and 0 < value < .01 else fmt(value)


def precise(value):
    """Keep the sign of a subcent excess even below six decimal places."""
    if value is None:
        return "inconnu"
    return fmt(value, 6) if abs(value) >= 1e-6 else subcent(value)


def stress_excess(p):
    return max((x["guard_overshoot"] for x in p["budget_stress"].values() if x["priced"]), default=0)


def time_notice(card):
    """Show the binding close and conversion even if only a stress reaches the band."""
    p, c = card["sizing"], card["costs"]
    base, quote = c["base"], c["quote"]
    parts = []
    for label, rows in (("Référence", [p]), ("Sous chocs", p["budget_stress"].values())):
        worst = max((x for x in rows if x.get("guard_exit") == "time"),
                    key=lambda x: x["guard_loss"], default=None)
        if worst:
            parts.append(f"{label} à l’échéance · perte de {precise(worst['guard_loss'])} {base} "
                         f"à {price(worst['guard_price'])} {quote} "
                         f"au taux de {price(worst['budget_exit_per_base'])} {quote} par {base}.")
    if parts:
        parts.append("Un saut de courtage peut entraîner une perte au-dessus du premier point mort.")
    if notice := recovery_notice(p, quote):
        parts.append(notice)
    return " ".join(parts)


def refusal_notice(row):
    """Describe only the collective context frozen when the idea was declined."""
    context = row["decision_context"]
    if context["status"] == "standalone":
        return "Exercice individuel hors journal."
    if context["status"] != "known":
        return "Contexte collectif inconnu lors du refus."
    projection, base = context["projection"], row["base"]
    text = (f"Verdict individuel {context['individual_state']}, avec journal {context['state_with_journal']} "
            f"après {context['events']} événement(s).")
    if projection["blocks"]:
        text += (f" Manque de trésorerie {precise(projection['cash_shortfall'])} {base}."
                 f" Dépassement du budget de séance {precise(projection['daily_overshoot'])} {base}.")
    return text


def fill_notice(row):
    """Make unconfirmed paper fills visible without putting a hypothetical result in the net column."""
    state = row.get("fill_status")
    if state in (None, "pending", "paper_supported"):
        return ""
    if state.startswith("capacity_"):
        why = "Capacité inconnue" if state == "capacity_unknown" else "Capacité insuffisante"
    elif state.startswith("entry_volume_"):
        why = "Volume d’entrée absent ou insuffisant"
    else:
        why = "Volume de sortie absent ou insuffisant"
    value = (row.get("full_fill") or {}).get("net")
    if value is None:
        return why + ". Aucun net établi."
    sign = "+" if value > 0 else ""
    return (f"{why}. Hypothèse de remplissage intégral au change du plan uniquement, "
            f"{sign}{precise(value)} {row['base']} hors solde.")


def cash_notice(card):
    p, base = card["sizing"], card["costs"]["base"]
    rows = (p, *p["budget_stress"].values())
    worst = max((x for x in rows if x["priced"]), key=lambda x: x["exit_debit"])
    debit = worst["exit_debit"]
    held = card["funding"]["held_cash"]
    short = card["projection"]["cash_shortfall"]
    if held is None:
        return "Trésorerie requise inconnue. Au moins un choc est hors barème."
    text = f"Trésorerie requise sous chocs · {fmt(held, 6)} {base}."
    if debit:
        text += (f" Débit possible à la vente jusqu’à {precise(debit)} {base} dans ces scénarios."
                 " Réserve par scénario = débit d’entrée + éventuel débit de sortie.")
        quote = card["costs"]["quote"]
        text += f" Sortie testée à {price(worst['guard_price'])} {quote}."
        if quote != base:
            text += (f" Taux retenu pour ce débit · {price(worst['budget_exit_per_base'])} {quote} par {base}."
                     " Le plus faible crédit net détermine le risque.")
    if short:
        text += f" Manque de liquidités · {precise(short)} {base}."
    if card["includes_journal"]:
        day = card["projection"]
        if day.get("required_replacement"):
            text += f" Refus initial à identifier pour une révision avant toute observation · {day['required_replacement']}."
        if day.get("realized_cash_shortfall"):
            text += (f" Manque de trésorerie déjà réalisé · {precise(day['realized_cash_shortfall'])} {base} "
                     "avant réservations.")
        if day.get("locked_count"):
            text += (f" Issues indéterminées · {day['locked_count']}. Déjà retenus dans le calcul, "
                     f"{precise(day['locked_cash'])} {base} de liquidités et {precise(day['locked_loss'])} {base} de risque.")
        if day.get("prior_loss"):
            text += f" Perte antérieure rapprochée ce jour, {precise(day['prior_loss'])} {base} déjà déduits."
        if day["realized_overshoot"]:
            text += (f" Budget de séance déjà dépassé de {precise(day['realized_overshoot'])} {base} "
                     f"sur les pertes réalisées.")
        if day["daily_overshoot"]:
            text += (f" Risque réservé avec ce projet · {precise(day['held_loss'])} {base}."
                     f" Dépassement total projeté · {precise(day['daily_overshoot'])} {base}.")
    return text


def reference(plan):
    ref = plan["passive"]
    rate = ref["savings"]
    unit = ref["currency"]
    start = (f"Mêmes {fmt(ref['capital'])} {unit} sur {ref['minutes']} minutes. "
             f"Liquidités sans rémunération · {fmt(ref['cash_net'])} {unit}. ")
    if not rate:
        return start + REASONS[ref["unavailable"]]
    result = ("net indéterminé" if rate["net_interest"] is None
              else "net " + fmt(rate["net_interest"], 8) + " " + unit)
    accrual = ("débit × taux annuel × minutes ÷ 525 600" if rate["accrual"] == "linear_minutes"
               else "valeur le lendemain, aucun intérêt intrajournalier")
    return (start + f"Épargne à {price(rate['annual_pct'])} % par an, {rate['source']} du {rate['as_of']}. "
            f"Brut {fmt(rate['interest'], 8)} {unit}, {result} ({accrual}, puis taxes et frais).")


def detail_rows(lines):
    headings = [("nominal", "Nominal"), *LABELS.items(), ("total", "Débit ou crédit")]
    head = "".join(f"<th>{label}</th>" for _, label in headings)
    parts = []
    for key, leg in (("target", "entry"), *((k, "exit") for k in lines)):
        title = "Entrée" if leg == "entry" else NAMES[key]
        cells = "".join(f'<td data-label="{label}">{fmt(lines[key][leg][k], 6)}</td>' for k, label in headings)
        parts.append(f"<tr><th>{title}</th>{cells}</tr>")
    return f'<div class="scroll"><table class="legs"><tr><th>Sens</th>{head}</tr>{"".join(parts)}</table></div>'


def card_html(card):
    p, lines, c, f = card["sizing"], card["lines"], card["costs"], card["funding"]
    currency, quote = esc(c["base"]), esc(c["quote"])
    projected = card["projection"]
    rows = []
    for name, row in lines.items():
        limit = name == "target"
        be = p["break_even_limit" if limit else "break_even_market"]
        rows.append(f"""<tr><th>{NAMES[name]}</th><td>{quote_price(row["price"])}</td>
<td>{signed(row["gross"])}</td><td>{fmt(row["cost"])}</td><td><b>{signed(row["net"])}</b></td>
<td>{quote_price(be)}</td></tr>""")
    caveats = "".join(f"<li>{esc(m)}</li>" for m in card["messages"])
    mode = "FICTIF" if card["synthetic"] else "HYPOTHÈSES LOCALES"
    label = "Journal inclus" if card["includes_journal"] else "Hors journal"
    stress = p["target_combined_stress_net"] if c["quote"] != c["base"] else p["target_slip_stress_net"]
    fx = " et change de sortie × 1,0025" if c["quote"] != c["base"] else ""
    tax = p["basis"]["tax"]
    ratio = (f"{fmt(f['risk_pct'])} % du capital fictif" if f['risk_pct'] is not None
             else "part du capital inconnue")
    overshoot = stress_excess(p)
    warning = f" dont {subcent(overshoot)} au-delà du budget" if overshoot and f["held_loss"] is not None else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>Fiche papier · {esc(card['symbol'])}</title><style>{STYLE}</style></head>
<body><main><header>TRADE REPLAY LAB &nbsp; / &nbsp; {mode} &nbsp; / &nbsp; PAPIER</header>
<h1 class="{card['state']}">{esc(card["verdict"])}</h1>
<p><b>{esc(card['symbol'])} × {f["quantity"]} à {quote_price(card["levels"]["entry"])} {quote}</b>
· {esc(card['date'])} · {esc(card["at"])} → {esc(card["until"])} · {esc(card["timezone"])}.
Entrée supposée à la clôture de coupe. Exécution intégrale hypothétique.</p>
<small>Frais et taxes {esc(p["basis"]["date"])} · {esc(p["basis"]["fees"]["source"] or "source manquante")}
· {esc(tax["jurisdiction"] or "pays inconnu")} · Fiscalité personnelle exclue.
{('Hypothèses à vérifier.' if p['basis']['status'] != 'documented' else 'Sources déclarées.')}
Change entrée / sortie · {price(c['per_base'])} / {price(c['exit_per_base'] or c['per_base'])} {quote} pour 1 {currency}.</small>
<div class="scroll"><table class="results"><thead><tr><th>Scénario</th><th>Sortie {quote}</th><th>Brut {currency}</th>
<th>Coûts {currency}</th><th>Net {currency}</th><th>Point mort {quote}</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<small>Net = brut − coûts avant arrondi. Le point mort dépend du type de sortie.</small>
<p>Seuil binaire cible / stop <b>{threshold(p['break_even_win_rate'])}</b> · cible / gap
<b>{threshold(p['gap_break_even_win_rate'])}</b>. Perte ÷ (gain + perte), sans probabilité prédite.
Le stop peut être franchi de plus de 5 %.</p>
<div class="pair"><section><h2>Budget de perte</h2>
<p>Risque de référence <b>{fmt(p['guard_loss'])}</b> pour {fmt(f['risk_budget'])} {currency} autorisés.
Avec chocs <b>{fmt(f['held_loss'])} {currency}</b>{warning} · {ratio}. {esc(time_notice(card))}</p>
<p>Glissement d’entrée +25 pb{fx} · net cible <b>{signed(stress) if stress is not None else 'inconnu'} {currency}</b>.</p></section>
<section><h2>{label} · projection seule</h2><p>{esc(cash_notice(card))}
Après réserve initiale {fmt(f['cash_after_reserve'])}. Plafond du jour {fmt(f["daily_remaining"])}, déjà imputé hors journal {fmt(f["committed_risk"])}.</p>
<p>Resteraient <b>{fmt(projected['available_cash'])} {currency}</b> de liquidités et <b>{fmt(projected['available_loss'])} {currency}</b> de risque.</p></section></div>
<h2>Comparaison passive</h2><p>{esc(reference(p))}</p>
<h2>Portée du test</h2><p>{esc(card["method_evidence"]["notice"])}</p>
<details><summary>Débit, crédits et calculs en {currency}</summary>{detail_rows(lines)}
<p>Brut = quantité × (sortie ÷ change de sortie − entrée ÷ change d’entrée).
Net = crédit − débit = brut − coûts des deux sens. Aucun glissement sur la cible limite.
Premier pas couvrant les frais, avant changement éventuel de palier. Arrondi à l’affichage.</p></details>
<details><summary>Profil, sources et réserves ({len(card['messages'])})</summary>
{basis_panel(p)}<ul>{caveats}</ul></details>
<footer>Aucune inscription par cette fiche · {esc(card.get("id","calcul de coûts seul"))}</footer></main></body></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f6;color:#152f3b;font:15px/1.36 system-ui,sans-serif}
main{max-width:980px;margin:12px auto;background:#fff;padding:20px 30px;border-top:4px solid #264a59}
header,footer{letter-spacing:.08em;font-size:12px;color:#425b67;font-weight:650}
h1{font-size:clamp(20px,3vw,26px);margin:10px 0;background:#fff6d8;color:#6b4904;padding:9px 14px}
h1.BLOCK{color:#8f2a1c;background:#feece5;border-left:5px solid #ba492a}h1.PAPER{color:#17394a;background:#edf4f7}
h2{font-size:16px;margin:10px 0 0;color:#215660}p{margin:5px 0}
small,footer{display:block;color:#465c63;overflow-wrap:anywhere}footer{margin-top:14px;letter-spacing:0}
.scroll{overflow:auto;margin:10px 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:6px;border-bottom:1px solid #d5e0e5;white-space:nowrap}th:first-child{text-align:left}
thead{background:#1e4453;color:white}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:10px 0}
section{padding:0 12px 6px;background:#edf5f5}details{margin-top:9px}summary{cursor:pointer;color:#185560;font-weight:600}
@media(max-width:680px){
main{margin:0;padding:12px}body{font-size:14px}.pair{grid-template-columns:1fr;gap:6px}
header{font-size:11px;letter-spacing:.04em}
.results{font-size:clamp(11px,3.35vw,14px);table-layout:fixed}
.results th,.results td{white-space:normal;overflow-wrap:anywhere;padding:6px 2px}
.results th:first-child{width:19%}.results th:last-child{width:18%}
}
@media(max-width:860px){
.legs,.legs tbody,.legs th{display:block}.legs tr{display:grid;grid-template-columns:1fr 1fr}
.legs tr:first-child{display:none}.legs th{grid-column:1/-1;background:#edf5f5}
.legs td{text-align:left}.legs td:before{display:block;content:attr(data-label);font-size:12px;color:#425b67}
}
@media print{body{background:white}main{margin:0;padding:0}.scroll{overflow:visible}table{font-size:10px}section{break-inside:avoid}}
"""
