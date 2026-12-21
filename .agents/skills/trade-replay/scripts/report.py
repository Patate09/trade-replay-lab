"""Static, offline and script-free research card."""

from __future__ import annotations

from html import escape as esc


def fmt(x, digits=2):
    if x is None:
        return "—"
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace("-", "−")


def signed(x):
    return ("+" if x > 0 else "") + fmt(x)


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
    for key, color in (("target", "#097357"), ("stop", "#ae3c2a"), ("entry", "#17375a")):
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
        f'<text x="{max(38, x(i))}" y="267" fill="#627078" text-anchor="middle">{esc(times[i])}</text>'
        for i in ticks
    )
    return (
        f'<svg class="chart" viewBox="0 0 720 284" role="img" aria-label="Clôtures connues et quantiles simulés">'
        f'<polygon fill="#c6dfef" points="{band}"/>'
        f'<path d="M {x(k)} 16 V 242" stroke="#718493" stroke-dasharray="3 4"/>'
        f'{labels}<polyline fill="none" points="{med}" stroke="#3977a1" stroke-width="3"/>'
        f'<polyline points="{line}" fill="none" stroke="#152f44" stroke-width="3"/>'
        f'<circle cx="{x(k)}" cy="{y(levels["entry"])}" r="5" fill="#102f43"/>{ticktext}</svg>'
    )


def html_report(doc, original=None):
    s, p, a, price = doc["sim"], doc["sizing"], doc["costs"], doc["levels"]
    h, full, data = doc["history"], doc["intact"], doc["data"]
    unit, quote = esc(a["base"]), esc(a["quote"])

    def money(x):
        return signed(x) + " " + unit

    def prop(n):
        return freq(n, s["n"])

    name = esc(doc["symbol"])
    title = {
        "BLOCK": "Écarter le scénario",
        "REVIEW": "Vérifications nécessaires",
        "PAPER": "Scénario fictif à examiner",
    }[doc["state"]]
    reason = esc(doc["messages"][0]) if doc["messages"] else "Essai sur papier seulement."
    levels = f"Entrée {fmt(price['entry'], 4)} · Objectif {fmt(price['target'], 4)} · Stop {fmt(price['stop'], 4)} {quote}"
    chips = "".join(
        '<div><span class="dot d'
        + str(i)
        + '"></span>'
        + text
        + "<b>"
        + prop(s["counts"][key])
        + "</b></div>"
        for i, (key, text) in enumerate(
            [("target", "Objectif d’abord"), ("stop", "Stop d’abord"), ("time", "Sortie à l’heure")]
        )
    )
    bar = "".join(
        f'<i class="d{i}" style="width:{100 * s["counts"][key] / s["n"]:.6f}%"></i>'
        for i, key in enumerate(("target", "stop", "time"))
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
            f"<p>La même règle a produit <b>{h['n']} entrées en {h['sessions']} séances</b>. "
            "Chaque essai commence à l’ouverture de la bougie suivante. "
            f"{h['positive_net']} essais sont positifs après frais. "
            f"Chaque jour a ses propres seuils.</p>"
        )
        if h["n"]:
            history += (
                f"<p>Résultat moyen historique de <b>{money(h['mean_net'])}</b> pour la quantité "
                "testée à chaque signal. Aucune capitalisation ni limite de trésorerie rétroactive.</p>"
            )
        if test["n"]:
            history += (
                f"<p>Sur {test['n']} essais chronologiques, le score de Brier atteint "
                f"{fmt(test['brier_predicted'], 4)} pour le modèle et {fmt(test['brier_baseline'], 4)} "
                "pour la fréquence historique lissée. La règle qui vérifie les frais atteint "
                f"{fmt(test['brier_cost_rule'], 4)}, les séances intactes {fmt(test['brier_intact'], 4)}. "
                "Plus ce score est bas, plus les prévisions se "
                "rapprochent des résultats. L’échantillon peut être insuffisant.</p>"
            )
    warnings = "".join("<li>" + esc(text) + "</li>" for text in doc["messages"][1:])
    if warnings:
        warnings = "<ul>" + warnings + "</ul>"
    info = ""
    for item in doc["evidence"]["items"][:5]:
        info += (
            f"<li>{esc(item['published'])} · {esc(item['title'])} <small>{esc(item['source'])}</small></li>"
        )
    if info:
        info = "<section><h2>Publications importées</h2><ul>" + info + "</ul></section>"
    fee = p["target_fees"]
    name = esc(a.get("tariff", "CUSTOM"))
    if a.get("brackets"):
        charges = f"Barème {name}, {len(a['brackets'])} tranches. Vérifier les changements de palier."
    else:
        sale = a.get("sell_bps")
        charges = f"Barème {name}. Courtage {fmt(a['commission_bps'] / 100, 4)} % à l’achat, {fmt((sale if sale is not None else a['commission_bps']) / 100, 4)} % à la vente, minimum {fmt(a['minimum_quote'])} {quote}."
        if a.get("per_share_quote"):
            charges += f" Par titre {fmt(a['per_share_quote'], 5)} {quote}."
        if a.get("maximum_quote") or a.get("maximum_bps"):
            charges += " Plafond de commission appliqué selon le barème."
    if a.get("fixed_quote"):
        charges += f" Forfait additionnel {fmt(a['fixed_quote'])} {quote}."
    if a.get("buy_levy_bps") or a.get("sell_levy_bps"):
        charges += f" Prélèvements additionnels achat {fmt(a.get('buy_levy_bps', 0) / 100, 4)} %, vente {fmt(a.get('sell_levy_bps', 0) / 100, 4)} %."
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>{name} · Trade Replay Lab</title><style>{STYLE}</style></head>
<body><main><header><span class="brand">◩ &nbsp; Trade Replay Lab</span><span>{"Données fictives" if doc["synthetic"] else "Rejeu historique"}</span></header>
<div class="hero"><div class="kicker">{esc(doc["date"])} &nbsp;·&nbsp; {doc["at"]} → {doc["until"]} &nbsp;·&nbsp; {esc(doc["timezone"])}</div>
<h1>{name} <span>× {p["quantity"]}</span></h1><p>{levels}</p>
<div class="decision"><b>{title}</b><span>{reason}.</span></div></div>
<section class="figures"><div><span>Gain brut à l’objectif</span><strong>{money(p["gross_target"])}</strong></div>
<div><span>Frais aller-retour</span><strong>{fmt(p["target_friction"])} {unit}</strong></div>
<div><span>Net à l’objectif</span><strong class="{"loss" if p["target_net"] <= 0 else "gain"}">{money(p["target_net"])}</strong></div></section>
<section><h2>Le prix qui couvre les coûts</h2><p>Il faut une vente limite à <b>{fmt(p["break_even_limit"], 4 if doc["model"]["tick"] < 0.01 else 2)} {quote}</b> pour revenir à l’équilibre, à change fixe. Au stop, le résultat estimé est de <b>{money(p["stop_net"])}</b>. Une exécution 5 % sous le stop le porterait à {money(p["gap_5_net"])}.</p>
<small>À l’objectif, en {unit} · Courtage {fmt(fee["commission"])} · Taxe {fmt(fee["tax"])} · Change {fmt(fee["fx"])} · Glissement {fmt(fee["slippage"])}</small></section>
<section><div class="eyebrow">{fmt(s["n"], 0)} trajectoires · {data["sessions"]} séances sources</div><h2>Quand la position se ferme</h2>
{chart(doc)}<small>La zone bleue couvre les quantiles 10 à 90 % du cours simulé, avant les sorties. La ligne bleue suit la médiane de 512 trajectoires illustratives.</small>
<div class="bar">{bar}</div><div class="key">{chips}</div>
<p><b>{prop(s["positive_gross"])}</b> des trajectoires finissent en gain brut. Il en reste <b>{prop(s["positive_net"])}</b> après coûts. Un objectif atteint peut malgré tout laisser une perte nette.</p>
<p>Moyenne simulée de <b>{money(s["mean_net"])}</b>. En gardant la suite de chaque séance historique intacte, elle est de <b>{money(full["mean_net"])}</b>.</p></section>
{reference}<section><h2>Contrôle sur le passé</h2>{history}{warnings}</section>{info}
<section class="fine"><h2>Hypothèses et limites</h2><p>Séances du {data["from"]} au {data["through"]}. {data["skipped"]} séance(s) écartée(s). Blocs de {doc["model"]["block"] * 5} minutes. Tirage reproductible n° {doc["model"]["seed"]}. L’entrée au dernier cours connu est théorique. Les écarts, interruptions et frais réels peuvent aggraver la perte.</p>
<p>1 {unit} = {fmt(a["per_base"], 4)} {quote}. {charges} Taxe {fmt(a["tax_bps"] / 100, 3)} %, change {fmt(a["fx_bps"] / 100, 3)} % et glissement {fmt(a["slippage_bps"] / 100, 3)} % par sens sauf glissement sur la vente à l’objectif. Hors fiscalité finale.</p>
<p>Exercice de simulation. Le résultat ne prédit pas un rendement futur. Aucun ordre transmis.</p><small>{esc(doc["version"])} · {doc["id"][:16]}</small></section>
</main></body></html>"""


STYLE = """
*{box-sizing:border-box}html{background:#e8eef0;color:#142d40;font:16px/1.53 -apple-system,"Segoe UI",Roboto,Arial,sans-serif;font-variant-numeric:tabular-nums}body{margin:0}
main{width:min(808px,100%);margin:28px auto;background:#fff;border-radius:20px;box-shadow:0 12px 50px #17375a10;overflow:hidden}
header,.hero{padding:24px 40px;color:#eff8ff;background:#0d2b40}header{display:flex;align-items:center;justify-content:space-between;font-size:13px;border-bottom:1px solid #ffffff25}
.brand{font-size:17px;font-weight:650;letter-spacing:-.03em}.hero{padding:32px 40px 30px}.hero p{color:#c7d7e3;font-size:15px;margin-top:3px}
h1,h2,p{margin:0}h1{font-size:56px;letter-spacing:-.055em;line-height:1.16;margin-top:10px}h1 span{font-size:28px;color:#a6c5d4}
.kicker,.eyebrow{font-size:13px;font-weight:600;letter-spacing:.015em;color:#9be2d7}.eyebrow{color:#087262;margin-bottom:6px}
.decision{margin-top:25px;border-left:3px solid #f7c573;padding-left:14px;display:grid;gap:3px}.decision b{color:#ffdc95;font-size:21px;letter-spacing:-.02em}
section{padding:29px 40px;border-bottom:1px solid #dfe7ea;break-inside:avoid}.figures,.key{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.figures{background:#f4f8fa}.figures div{display:grid;gap:5px;font-size:14px;color:#46616f}.figures strong{font-size:24px;color:#102f41;letter-spacing:-.03em}
.figures .loss{color:#a73527}.figures .gain{color:#006b5c}h2{font-size:23px;line-height:1.25;letter-spacing:-.025em}
p{margin-top:12px;color:#273e4f}small{display:block;color:#546a75;margin-top:12px;font-size:13px;overflow-wrap:anywhere}
.chart{display:block;width:100%;margin-top:8px;font-size:16px;font-weight:600}.bar{height:9px;display:flex;gap:2px;overflow:hidden;border-radius:8px;margin:26px 0 12px}
.key{font-size:13px;color:#476271}.key b{display:block;font-size:23px;letter-spacing:-.03em;color:#193448}.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.d0{background:#13816e}.d1{background:#cf5741}.d2{background:#7295b9}table{width:100%;border-collapse:collapse;font-size:14px;margin:13px 0}th,td{text-align:right;padding:10px 0;border-bottom:1px solid #e6ebef}th{font-size:13px;color:#4f6b77}th:first-child,td:first-child{text-align:left}
li{margin:4px 0}ul{padding-left:20px}.fine{background:#f7f9fa;font-size:14px}.fine h2{font-size:18px}
@media(max-width:600px){main{margin:0;border-radius:0}header,.hero,section{padding:21px 18px}.brand{font-size:15px}header,.key,.figures div{font-size:12px}.figures strong,.key b{font-size:17px}.figures div{grid-template-rows:1fr auto}.bar{margin-top:18px}
h1{font-size:42px}h2,.decision b{font-size:20px}p,.decision{font-size:15px}small{font-size:12px}th,td{font-size:12px;padding:8px 2px}.chart{font-size:18px}}
@media print{html{background:white;font-size:13px}main{margin:0;box-shadow:none;width:100%;border-radius:0}header,section,.hero{padding:13px 22px}.chart{max-height:226px}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""
