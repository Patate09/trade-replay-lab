"""Opt-in paper estimate for one eligible cash share on the Brussels secondary market."""
from __future__ import annotations

import sys
from dataclasses import replace
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from before_buy import TICK, commission
from brief_view import message, passive_lines
from common import RELEASE, Problem
from fee_question import QuestionError, resolve
from fee_receipt import money, percent, rule
from passive_days import compare as compare_days
from trade_brief import decimal, limits, parse_purchase, read_input, scenario_prices, two_outcomes


SCOPE = dict(resident="BE_private_individual", instrument="direct_ordinary_share",
             market="Brussels_secondary", intermediary="BE_professional",
             execution="online_cash_one_fill_per_side", tob="standard")
TARIFFS = ("SAXO-BE-BRU-BRONZE", "SAXO-BE-BRU-SILVER", "SAXO-BE-BRU-GOLD", "BOLERO-BRU")
DEMO = dict(scope=SCOPE.copy(), tariff=TARIFFS[0], account="EUR", quote="EUR",
            quantity=10, unit_price="50", target="51", stop="48", gap="45")
FIELDS = frozenset("quantity unit_price tariff account quote target stop gap exit move_pct "
                   "budget loss_limit start end savings".split())
RATE, CAP = Decimal("0.0035"), Decimal("1600")
CONSULTED = "2026-12-22"
LAW = "https://www.ejustice.just.fgov.be/eli/loi/1927/03/02/1927030201/justel"
ERRORS = {
    "tob_scope": ("Confirme le scénario fictif complet dans scope selon TOB.md, ou utilise tob --demo. "
                  "Aucune résidence ni éligibilité déduite.",
                  "Confirm the complete fictional scope defined in TOB.md or use belgian-tax --demo. "
                  "Residence and eligibility must be explicit."),
    "tob_input": ("Donne un seul objet JSON anonyme selon TOB.md. Exemple fictif avec tob --demo.",
                  "Provide one anonymous JSON object as in TOB.md. Fictional example with belgian-tax --demo."),
    "tob_tariff": ("Il faut un barème en ligne de Bruxelles couvert par TOB.md.",
                   "Specify a Brussels online schedule covered by TOB.md."),
    "range": ("Montant, sortie ou point mort hors du barème ou des limites du calcul.",
              "Entry, exit or break-even outside documented terms or calculation limits."),
}


def register(sub):
    for name, lang, label in (("tob", "fr", "Estimer le courtage et la TOB sur une action ordinaire à Bruxelles"),
                              ("belgian-tax", "en", "Estimate brokerage and Belgian TOB on a Brussels share")):
        p = sub.add_parser(name, allow_abbrev=False, help=label, description=label)
        p.set_defaults(language=lang)
        mode = p.add_mutually_exclusive_group(required=True)
        mode.add_argument("--demo", action="store_true", help="Exemple fictif / Fictional example")
        mode.add_argument("--stdin", action="store_true", help="Un objet JSON anonyme / One anonymous JSON object")
        p.add_argument("--json", action="store_true", help="Résultat JSON / JSON output")


def _tob(value):
    """CDTD arts. 122–124 and 204/2. One collection on the gross consideration per side."""
    return min(CAP, value * RATE).quantize(TICK, rounding=ROUND_HALF_UP)


def _threshold(entry, costs, debit, outcome):
    """Skip only impossible ticks. A rounded tax step can make net proceeds fall."""
    step = entry.quantity * TICK
    bounds = [decimal(row[0]) for row in costs.brackets] or [Decimal("Infinity")]
    lower = Decimal(0)
    for upper in bounds:
        ticks = max(lower // step + 1, (debit / step).to_integral_value(rounding=ROUND_CEILING))
        while ticks * step <= upper:
            value = ticks * step
            # Within this band both charges are nondecreasing. All higher ticks
            # below 'needed' would still lose even at the current charges.
            needed = debit + commission(costs, value, entry.quantity, False) + _tob(value)
            if value >= needed:
                break
            ticks = (needed / step).to_integral_value(rounding=ROUND_CEILING)
        else:
            lower = upper
            continue
        break
    else:
        raise QuestionError("range")

    price = ticks * TICK
    first, previous = outcome(price), outcome(price - TICK)
    if first["net"] < 0 or previous["net"] >= 0:
        raise QuestionError("range")

    # Brussels Saxo fees rise by at most 8 bp. Over >= €0.02 in proceeds
    # the 35 bp tax plus <= €0.01 rounding difference cannot wipe out that
    # increase. Check the very next tick, and each jump in Bolero's flat bands.
    checks = {ticks + 1, *(bound // step + 1 for bound in bounds[:-1])}
    later = None
    for index in sorted(checks):
        if ticks < index and index * step <= bounds[-1]:
            row = outcome(index * TICK)
            if row["net"] < 0:
                later = row
                break
    rise = entry.quantity * (price - entry.price)
    return dict(grid="per_share", tick=float(TICK), break_even_price=float(price),
                break_even_value=first["value"], rise_per_share=float(price - entry.price),
                rise_eur=float(rise), rise_pct=float(rise * 100 / entry.amount),
                at_break_even=first, previous_tick=previous, later_loss=later)


def _passive(data, debit, exits):
    if "end" not in data:
        return dict(capital=float(debit), currency="EUR", cash_net=0, savings=None, unavailable="missing_horizon")
    try:
        passive = compare_days(debit, data["start"], data["end"], data.get("savings"))
    except Problem:
        raise QuestionError("horizon") from None
    if passive["savings"] is not None:
        passive["provenance"] = "user_declared_not_live_verified"
        interest = decimal(passive["savings"]["net"])
        passive["exit_minus_savings"] = {key: float(decimal(x["net"]) - interest) for key, x in exits.items()}
    return passive


def calculate_tob(data):
    if not isinstance(data, dict) or data.keys() - FIELDS - {"scope"}:
        raise QuestionError("tob_input")
    if data.get("scope") != SCOPE:
        raise QuestionError("tob_scope")
    fields = {k: v for k, v in data.items() if k != "scope"}
    entry = parse_purchase(fields)
    if entry.tariff not in TARIFFS:
        raise QuestionError("tob_tariff")
    if entry.day and entry.day < CONSULTED:
        raise QuestionError("when")
    entry = replace(entry, day=entry.day or CONSULTED)
    prices, assumptions = scenario_prices(fields, entry)
    costs, source = resolve(entry)
    if "end" in data:
        _, end_source = resolve(replace(entry, day=data["end"]))
        source = {**source, "sale_as_of": data["end"],
                  "issues": sorted(set(source["issues"] + end_source["issues"]))}

    buy = commission(costs, entry.amount, entry.quantity, True)
    entry_tax = _tob(entry.amount)
    debit = entry.amount + buy + entry_tax

    def outcome(price):
        value = entry.quantity * price
        sell = commission(costs, value, entry.quantity, False) if price else Decimal(0)
        tax = _tob(value)
        gross = value - entry.amount
        charges = buy + sell + entry_tax + tax
        return dict(unit_price=float(price), value=float(value), gross=float(gross),
                    exit_commission=float(sell), exit_tob=float(tax), credit=float(value - sell - tax),
                    commissions=float(buy + sell), tob=float(entry_tax + tax), costs=float(charges),
                    net=float(gross - charges))

    flat = outcome(entry.price)
    exits = {"flat": flat, **{key: outcome(price) for key, price in prices.items()}}
    base = dict(tariff=source, quantity=entry.quantity, unit_price=float(entry.price),
                gross_entry=float(entry.amount), entry_commission=float(buy), entry_tob=float(entry_tax),
                debit=float(debit), unchanged_net=flat["net"], unchanged_credit=flat["credit"],
                zero_value_net=float(-debit), **_threshold(entry, costs, debit, outcome))
    # The brief's cash check uses value minus commission. Reserve sale TOB too.
    cash_rows = {k: dict(row, value=decimal(row["value"]) - decimal(row["exit_tob"])) for k, row in exits.items()}
    return dict(state="ESTIMATE", version=RELEASE, paper_only=True, synthetic=False, currency="EUR",
                account="EUR", quote="EUR", per_base=1, scope=SCOPE.copy(), base=base, assumptions=assumptions,
                tax=dict(rate_bps=int(RATE * 10000), cap_eur=float(CAP), rounding="half_up_cent_per_side",
                         rate_from="2018-01-08", cap_from="2017-01-01", consulted_on=CONSULTED,
                         source=LAW, articles="120–124, 126/1–2, 204/2", live_verified=False),
                excluded=["capital_gains_tax", "withholding", "other_taxes", "spread", "slippage",
                          "broker_rounding", "other_fees"],
                exits=exits, two_outcomes=two_outcomes(exits), limits=limits(fields, debit, cash_rows),
                passive=_passive(fields, debit, exits))


def command(args):
    try:
        data = DEMO if args.demo else read_input(sys.stdin)
        return {**calculate_tob(data), "synthetic": bool(args.demo)}
    except QuestionError as exc:
        reason = {"brief_input": "tob_input", "tariff": "tob_tariff"}.get(exc.reason, exc.reason)
    except Problem:
        reason = "range"
    except (OSError, ValueError, TypeError, RecursionError, ArithmeticError, AttributeError):
        reason = "tob_input"
    text = ERRORS[reason][args.language == "en"] if reason in ERRORS else message(reason, args.language)
    return dict(state="INCOMPLETE", version=RELEASE, paper_only=True, synthetic=bool(args.demo),
                reason=reason, message=text)


def answer(result, lang):
    if result["state"] != "ESTIMATE":
        return result["message"]
    fr = lang == "fr"

    def tr(french, english):
        return french if fr else english

    def eur(value):
        return money(value, fr)

    def pct(value):
        text = f"{value:.8f}".rstrip("0").rstrip(".")
        return text.replace(".", ",") + " %" if fr else text + "%"

    b, exits, model = result["base"], result["exits"], result["assumptions"]
    source, tax = b["tariff"], result["tax"]
    cash, risk = result["limits"].get("cash"), result["limits"].get("loss")
    labels = dict(flat=tr("Inchangé", "Flat"), target=tr("Objectif", "Target"), stop="Stop", gap="Gap",
                  exit=tr("Sortie", "Exit"), move=tr("Variation", "Move"))
    heading = [tr("Exemple fictif", "Fictional example") if result["synthetic"] else tr("Sur papier", "On paper")]
    if cash and cash["shortfall"]:
        heading.append(tr("Manque ", "Shortfall ") + eur(cash["shortfall"]))
    if risk and risk["exceeded_by"]:
        heading.append(tr("Limite de perte dépassée", "Loss limit exceeded"))
    heading += [tr("Point mort avec courtage et TOB ", "Break-even with brokerage and TOB ")
                + eur(b["break_even_price"]) + f" ({percent(b, fr)}, +{eur(b['rise_eur'])} "
                + tr("au total)", "total)"), labels["flat"] + " " + eur(b["unchanged_net"])]
    lines = [" · ".join(heading),
             tr("Débit", "Debit") + f" · {b['quantity']} × {eur(b['unit_price'])} + "
             + eur(b["entry_commission"]) + tr(" de courtage + ", " commission + ")
             + eur(b["entry_tob"]) + f" TOB = {eur(b['debit'])}",
             tr("Scénario · prix · brut · courtage total · TOB totale · coûts totaux · net",
                "Scenario · price · gross · total brokerage · total TOB · total costs · net")]
    rows = [(labels[k], row) for k, row in exits.items()]
    rows += [(tr("Pas précédent", "Prior tick"), b["previous_tick"]),
             (tr("Point mort", "Break-even"), b["at_break_even"])]
    if b["later_loss"]:
        rows.append((tr("Retour en perte", "Later loss"), b["later_loss"]))
    for label, row in rows:
        lines.append(label + " · " + " · ".join(eur(row[k]) for k in
                     ("unit_price", "gross", "commissions", "tob", "costs", "net")))
    lines.append(tr("À zéro sans revente ", "Zero value without resale ") + eur(b["zero_value_net"]))
    if "move" in model:
        move = model["move"]
        lines.append(tr("Variation demandée ", "Requested move ") + pct(move["requested_pct"])
                     + tr(" · après arrondi inférieur au centime ", " · after rounding price down to cents ")
                     + pct(move["effective_pct"]))
    if "gap" in model:
        if model["gap"]["assumed"]:
            lines.append(tr("Gap supposé 5 % sous le stop, arrondi au centime inférieur.",
                            "Assumed gap 5% below stop, rounded down to cents."))
        if model["gap"].get("unavailable"):
            lines.append(tr("Aucun prix positif sous le stop au centime.", "No positive cent tick below stop."))
        lines.append(tr("Les prix d’exécution sont supposés. Le gap ne borne pas la perte.",
                        "Assumed fills only. The gap does not bound the loss."))
    two = result["two_outcomes"]
    if two:
        if two["rate"] is not None:
            loss, gain = eur(two["loss"]), eur(two["gain"])
            lines.append(tr("Équilibre si seuls l’objectif et le stop existent, sans gap ni autre sortie",
                            "Break-even with only target and stop, no gap or other exit")
                         + f" · {loss} / ({gain} + {loss}) ≈ {pct(100 * two['rate'])}"
                         + tr(" · aucune prévision", " · no forecast"))
        elif two["status"] == "flat_target":
            lines.append(tr("Objectif à zéro net. Seules des sorties à l’objectif éviteraient la perte.",
                            "Target nets zero. Only target exits would avoid losses."))
        else:
            lines.append(tr("Objectif et stop en perte. Équilibre impossible avec ces deux sorties.",
                            "Target and stop both lose. Break-even is impossible with these two exits."))
    if cash:
        lines.append(tr("Budget ", "Budget ") + eur(cash["budget"]) + tr(" · manque à l’achat ", " · entry gap ")
                     + eur(cash["entry_shortfall"]) + tr(" · sorties comprises ", " · including exits ")
                     + eur(cash["shortfall"]))
    if risk:
        breaches = ", ".join(f"{labels[k]} +{eur(v)}" for k, v in risk["exceeded_by"].items())
        lines.append(tr("Limite de perte ", "Loss limit ") + eur(risk["limit"])
                     + tr(" · dépassements ", " · excesses ") + (breaches or tr("aucun", "none")))
    lines += [
        tr("Particulier résidant en Belgique par hypothèse, action ordinaire directe éligible, marché secondaire de Bruxelles.",
           "Hypothetical Belgian resident individual, eligible direct ordinary share, Brussels secondary market."),
        tr("Intermédiaire professionnel belge en ligne, au comptant, une exécution par sens. EUR/EUR à 1, pas 0,01 €.",
           "Belgian professional intermediary, online cash trade, one fill per side. EUR/EUR at 1, €0.01 tick."),
        tr("Net = brut − courtage − TOB des deux sens. Avant impôt et retenue sur les plus-values.",
           "Net = gross − brokerage − TOB on both legs. Before capital gains tax and withholding."),
        tr("Autres taxes, spread, glissement, arrondis du courtier et autres frais exclus.",
           "Other taxes, spread, slippage, broker rounding and other charges excluded."),
        tr("TOB par sens · 0,35 % du montant hors courtage depuis le ", "TOB per side · 0.35% before fees since ")
        + tax["rate_from"] + tr(" · plafond 1 600 € depuis le ", " · €1,600 cap since ") + tax["cap_from"]
        + tr(" · demi-centime vers le haut", " · half cents round up"),
        tr("Code belge consulté le ", "Belgian code consulted ") + tax["consulted_on"] + " · " + tax["source"],
        tr("Courtage à l’achat", "Entry brokerage") + " · " + rule(source["fee"], b["gross_entry"], fr),
        tr("Courtage au seuil", "Brokerage at break-even") + " · " + rule(source["fee"], b["break_even_value"], fr),
        source["id"] + (" · " + tr("effet ", "effective ") if source["effective_from"] else
                        " · " + tr("date d’effet inconnue, édition ", "unknown start date, edition "))
        + source["dated"] + tr(" · consultation ", " · consulted ") + source["consulted_on"]
        + tr(" · fin inconnue, tarif à vérifier · ", " · unknown end, recheck terms · ") + source["url"],
    ]
    if set(source["issues"]) & {"review_due", "review_missing", "retrospective", "expired"}:
        lines.append(tr("Révision du barème nécessaire.", "Schedule review required."))
    lines.extend(passive_lines(result["passive"], fr))
    return "\n".join(lines)
