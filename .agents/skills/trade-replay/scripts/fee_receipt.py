"""Brief, bilingual receipt for a fictional cash position. No target, advice or upload."""

from decimal import Decimal


def digits(value, fr, precision=6):
    raw = format(abs(Decimal(str(value))), f".{precision}f").rstrip("0").rstrip(".")
    whole, _, tail = raw.partition(".")
    return whole + ("," if fr else ".") + tail.ljust(2, "0")


def money(value, fr):
    raw = digits(value, fr)
    return ("−" if value < 0 else "") + (raw + " €" if fr else "€" + raw)


def percent(result, fr):
    exact = Decimal(str(result["rise_eur"])) * 100 / Decimal(str(result["gross_entry"]))
    raw = digits(exact, fr, precision=4)
    rounded = Decimal(raw.replace(",", "."))
    return ("≈ " if rounded != exact else "") + "+" + raw + (" %" if fr else "%")


def recovery_label(row, fr):
    if row is None:
        return "aucun rattrapage dans la plage documentée" if fr else "no recovery within the documented range"
    return "Frais de nouveau couverts" if fr else "Costs covered again"


def step_notice(result, fr, *, short=False):
    """Keep notional-only positions and common per-share resale prices distinct."""
    def amount(row):
        level = row["unit_price"] if row["unit_price"] is not None else row["value"]
        return f"{money(level, fr)} → {money(row['net'], fr)} net"

    jump, recovery = result["later_loss"], result["recovery"]
    label = "Retour en perte au palier" if fr else "Loss returns at fee step"
    if short:
        label = "perte possible au palier" if fr else "possible loss at fee step"
    line = f"{label} {amount(jump)} · {recovery_label(recovery, fr)}"
    return line + ((" à " if fr else " at ") + amount(recovery) if recovery else "")


def verdict(result, fr):
    tariff = result["tariff"]
    unit = result["quantity"] is not None
    level = money(result["break_even_price"] if unit else result["break_even_value"], fr)
    up = money(result["rise_eur"], fr)
    flat, zero = money(result["unchanged_net"], fr), money(result["zero_value_net"], fr)
    observation = result.get("statement")
    scope = "Courtage seul" if fr else "Brokerage only"
    if observation:
        if result.get("synthetic"):
            prefix = "Relevé fictif" if fr else "Mock statement"
        else:
            prefix = "Relevé local" if fr else "Local statement"
        scope = prefix + " " + observation["date"] + (
            " + courtage seul à la revente" if fr else " + resale brokerage only")
    if fr:
        basis = "par action" if unit else "pour la ligne (théorique)"
        date = "effet " if tariff["effective_from"] else "édition "
        line = (f"{scope} · hausse minimale {percent(result, fr)} (+{up} au total) · seuil {level} {basis}"
                f" · à prix inchangé {flat} · à zéro sans revente {zero}")
    else:
        basis = "per share" if unit else "for the position (theoretical)"
        date = "effective " if tariff["effective_from"] else "edition "
        line = (f"{scope} · minimum rise {percent(result, fr)} (+{up} total) · threshold {level} {basis}"
                f" · unchanged price {flat} · zero value without resale {zero}")
    line += f" · {tariff['id']}, {date}{tariff['dated']}"
    if not tariff["effective_from"]:
        line += ", date d’effet exacte inconnue" if fr else ", exact start date unknown"
    if result["later_loss"]:
        line += " · " + step_notice(result, fr, short=True)
    if set(tariff["issues"]) & {"review_due", "review_missing", "retrospective", "expired"}:
        line += " · TARIF À REVÉRIFIER" if fr else " · RECHECK TARIFF"
    return line


def rule(fee, amount, fr):
    """Show the actual band used on each side, including a change at the threshold."""
    floor, rate = fee["minimum_quote"], fee["commission_bps"]
    prefix = ""
    if fee.get("brackets"):
        lower = 0
        for upper, floor, rate in fee["brackets"]:
            if amount <= upper:
                label = "montant" if fr else "amount"
                prefix = f"{money(lower, fr)} < {label} ≤ {money(upper, fr)} → "
                break
            lower = upper
    if not rate:
        return prefix + money(floor, fr)
    percentage = digits(Decimal(str(rate)) / 100, fr) + (" %" if fr else "%")
    return prefix + percentage + " × " + money(amount, fr) + ", min. " + money(floor, fr)


def working(r, fr):
    def eur(value):
        return money(value, fr)

    def words(french, english):
        return french if fr else english

    tariff, at = r["tariff"], r["at_break_even"]
    buy = eur(r["entry_commission"])
    gross = eur(r["gross_entry"])
    value = eur(at["value"])
    entry = (f"{r['quantity']} × {eur(r['unit_price'])} = {gross}" if r["quantity"] else
             gross + words(" hors frais, quantité inconnue", " before fees, quantity unknown"))
    unchanged_credit = r["unchanged_credit"]
    yield words("Hypothèse papier · un achat et une revente en ligne, compte et cours EUR, sans change.",
                "Paper scenario · one online purchase and one online resale, account and price EUR, no FX.")
    yield words("Titres", "Shares") + " · " + entry
    observation = r.get("statement")
    if observation:
        yield (words("Achat, ligne ", "Purchase, row ") + str(observation["line"]) + " · "
               + words("courtage ", "brokerage ") + buy + words(" + taxes ", " + taxes ")
               + eur(observation["taxes"]) + words(" + autres frais ", " + other fees ")
               + eur(observation["other_fees"]) + " = " + eur(observation["total_charges"]))
        yield words("Seuls les coûts d’achat saisis sont repris. Le tarif daté sert à la revente fictive.",
                    "Only recorded purchase costs are used at entry. Dated terms price the hypothetical resale.")
        if r.get("synthetic"):
            yield words("Le coût supplémentaire de 1 € est fictif. Il ne décrit aucun tarif.",
                        "The extra €1 is a fictional expense and does not describe any tariff.")
    charges = eur(observation["total_charges"]) if observation else buy
    yield words("Débit", "Debit") + f" · {gross} + {charges} = {eur(r['debit'])}"
    yield words("Prix inchangé", "Unchanged price") + (
        f" · {gross} − {eur(r['exit_commission_unchanged'])} = {eur(unchanged_credit)}"
        f" · {eur(unchanged_credit)} − {eur(r['debit'])} = {eur(r['unchanged_net'])} net")
    if r["quantity"]:
        yield words("Par action", "Per share") + (
            f" · {eur(r['unit_price'])} + {eur(r['rise_per_share'])} = {eur(r['break_even_price'])}")
    if not observation:
        yield words("Commission à l’achat", "Entry commission") + " · " + rule(tariff["fee"], r["gross_entry"], fr)
    yield words("Commission au seuil", "Commission at threshold") + " · " + rule(tariff["fee"], at["value"], fr)
    yield words("Hausse brute", "Gross rise") + (
        f" · {value} − {gross} = {eur(r['rise_eur'])} · {eur(r['rise_eur'])} / {gross} × 100 → {percent(r, fr)}")
    yield words("Pas supposé de 0,01 € · brut − coûts des deux sens = net",
                "Assumed €0.01 step · gross − round-trip costs = net")
    for title, row in ((words("Pas précédent", "Prior step"), r["previous_tick"]),
                       (words("Premier prix sans perte", "First non-losing price"), at),
                       (words("Palier à perte", "Later loss"), r["later_loss"]),
                       (recovery_label(r["recovery"], fr), r["recovery"])):
        if row:
            level = row["unit_price"] if row["unit_price"] is not None else row["value"]
            yield f"{title} · {eur(level)} → {eur(row['gross'])} − {eur(row['costs'])} = {eur(row['net'])}"
    yield words("À zéro, aucune récupération ni revente. Ces pertes ne sont pas un plafond.",
                "At zero, no recovery or resale. These losses are not a cap.")
    if observation:
        yield words("Revente hors taxes et autres frais. Fiscalité personnelle inconnue. Aucun taux déduit de l’achat.",
                    "Resale excludes taxes and other charges. Personal taxation unknown. No rates inferred.")
    else:
        yield words("Hors taxes, fiscalité personnelle, écart de prix, glissement, arrondis du courtier et autres frais.",
                    "Excludes tax, personal taxation, spread, slippage, broker rounding and other charges.")
    yield f"{tariff['provider']} · {tariff['market']} · {tariff['tier']} · {tariff['edition']} · {tariff['url']}"
    yield (words("Consulté le ", "Consulted ") + tariff["consulted_on"]
           + words(" · calcul au ", " · calculation as of ") + tariff["as_of"]
           + words(" · révision prévue le ", " · review due ") + tariff["review_due"])
    if not tariff["effective_until"]:
        yield words("Fin de validité inconnue. Vérifier le tarif applicable. Aucun conseil financier.",
                    "End date unknown. Check applicable terms. No financial advice.")


def answer(result, lang, *, details=False):
    if result["state"] != "ESTIMATE":
        return result["message"]
    fr = lang == "fr"
    line = verdict(result, fr)
    return "\n".join([line, *working(result, fr)]) if details else line
