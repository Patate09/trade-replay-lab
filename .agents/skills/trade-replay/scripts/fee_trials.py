"""Shadow calculations against isolated candidate rows. Never install a tariff or update the cache."""

from decimal import Decimal as D, localcontext

from basis import terms
from common import Problem, integer, iso, number, verify_keys
from economics import Costs, nearest
from pricing import spot
from reconcile import line

SPOT_OPTIONS = ("base_asset", "buy_fee_asset", "sell_fee_asset", "quantity_step", "min_quantity", "min_notional")


FIXED_TERMS = ("base", "per_base", "tax_bps", "tax_cap_base", "slippage_bps")
OPTIONAL_TERMS = ("exit_per_base", "spread_bps", "buy_levy_bps", "sell_levy_bps", "as_of")


def require_equity_precision(values):
    """A proposal for the floating-point equity engine must not change in decoding."""
    for x in values:
        if isinstance(x, D):
            raise Problem("Nombre de précision non prise en charge pour les actions")
        if isinstance(x, (list, tuple)):
            require_equity_precision(x)


def equity_costs(row, profile=None, fx_bps=0):
    quote = row["quote"]
    fee = row["fee"]
    verify_keys(fee, ("commission_bps", "minimum_quote", "maximum_quote", "maximum_bps", "fixed_quote",
                      "per_share_quote", "sell_bps", "brackets"), ("commission_bps", "minimum_quote"))
    # The default isolates brokerage. A supplied profile fixes account-side assumptions for both runs.
    require_equity_precision(fee.values())
    if profile is None:
        params = dict(base=quote, per_base=1, tax_bps=0, tax_cap_base=0, slippage_bps=0)
    else:
        verify_keys(profile, (*FIXED_TERMS, *OPTIONAL_TERMS), FIXED_TERMS)
        params = {k: v for k, v in profile.items() if k != "as_of"}
        require_equity_precision(params.values())
    return Costs.from_dict(dict(quote=quote, fx_bps=fx_bps, **params, **fee), quote)


def text(value):
    if value is None:
        return None
    d = D(str(value))
    amount = format(d, "f")
    return "0" if d == 0 else amount.rstrip("0").rstrip(".") if "." in amount else amount


def scenario(item, previous, proposed, day):
    lane, row = previous or proposed
    quote = row["quote"] if lane == "equity" else (row["quotes"] or ["USD"])[0]
    generated = item is None
    if generated:
        item = {"quantity": 1, "entry": 100, "exit": 110, "tick": ".01", "tariff": row["id"]}
    fields = ("tariff", "quantity", "entry", "exit", "tick")
    optional = ("quote", "buy", "sell", *SPOT_OPTIONS) if lane == "spot" else ("quote", "profile")
    verify_keys(item, (*fields, *optional), fields)
    if lane == "spot":
        quote = item.get("quote", quote)
        roles = (item.get("buy", "maker"), item.get("sell", "taker"))
        # Check supplied terms even if both schedules exclude the quote.
        terms = {k: item[k] for k in SPOT_OPTIONS if k in item}
        trial = spot("CUSTOM", quote, item["quantity"], item["entry"], item["exit"], item["tick"],
                     *roles, maker=0, taker=0, **terms)
        exact = {k: text(v) if isinstance(v, D) else v for k, v in item.items()}
        return {**exact, "quote": trial["quote"], "buy": roles[0], "sell": roles[1]}, generated
    require_equity_precision(item.values())
    q = integer(item["quantity"], "quantity", 1, 10**7)
    tick = number(item["tick"], "tick", minimum=1e-8, maximum=1e6)
    if item.get("quote", quote) != quote or round(tick, 8) != tick:
        raise Problem("Devise ou pas incompatible avec le cas de contrôle")
    prices = {}
    for key in ("quantity", "tick", "entry", "exit"):
        raw = item[key]
        if isinstance(raw, str) and (len(raw) > 44 or D(str(number(raw))) != D(raw)):
            raise Problem("Valeur de précision non prise en charge pour une action")
    for key in ("entry", "exit"):
        x = number(item[key], key, minimum=1e-8, maximum=1e10)
        if abs(x - nearest(x, tick)) > tick*1e-6:
            raise Problem("Prix de contrôle hors pas de cotation")
        prices[key] = x
    spec = dict(tariff=row["id"], quantity=q, tick=tick, quote=quote, **prices)
    if "profile" in item:
        profile = item["profile"]
        equity_costs(row, profile)
        if not profile or "as_of" in profile and iso(profile["as_of"]) > day:
            raise Problem("Profil absent ou hypothèses postérieures à la revue")
        spec["profile"] = dict(profile)
    return spec, generated


def calculate(record, case, fx_bps):
    if not record:
        return None
    lane, row = record
    q, e, t, tick = (case[k] for k in ("quantity", "entry", "exit", "tick"))
    if lane == "spot":
        if row["quotes"] and case["quote"] not in row["quotes"]:
            return None
        try:
            raw = spot("CUSTOM", case["quote"], q, e, t, tick, case["buy"], case["sell"],
                       maker=row["maker"], taker=row["taker"],
                       **{k: case[k] for k in SPOT_OPTIONS if k in case})
        except Problem:
            # A change in the fee can leave less than a single step or the sale minimum.
            return None
        return {k: text(raw[k]) for k in ("gross", "friction", "net", "break_even", "sell_quantity",
                                         "remaining_quantity", "remaining_value", "costs_excluding_residual",
                                         "net_with_marked_residual", "entry_cost", "exit_credit",
                                         "buy_bps", "sell_bps", "buy_fee", "sell_fee")}
    if case["quote"] != row["quote"]:
        return None
    if fx_bps is None:
        return None
    costs = equity_costs(row, case.get("profile"), fx_bps)
    try:
        flows = line(costs, e, t, q, "target")
        charges = {k: text(v) for k, v in flows["charges"].items()}
    except Problem:
        return None
    try:
        even = costs.break_even(e, q, tick)
        previous = round(even - tick, 8)
        previous_net = line(costs, e, previous, q, "target")["net"] if previous > 0 else None
        even_net = line(costs, e, even, q, "target")["net"]
        if even_net < 0 or previous_net is not None and previous_net >= 0:
            even = previous_net = even_net = None
    except Problem:
        even = previous_net = even_net = None
    return {"gross": text(flows["gross"]), "friction": text(flows["cost"]),
            "net": text(flows["net"]), "break_even": text(even), "charges": charges,
            "break_even_net": text(even_net), "previous_tick_net": text(previous_net),
            "entry_charges": {k: text(flows["entry"][k]) for k in charges},
            "exit_charges": {k: text(flows["exit"][k]) for k in charges},
            "entry_cost": text(flows["entry"]["total"]), "exit_credit": text(flows["exit"]["total"]),
            "fx_bps": costs.fx_bps, "per_base": costs.per_base, "exit_per_base": costs.sale_rate}


def difference(first, last):
    with localcontext() as ctx:
        ctx.prec = 180
        return text(D(last) - D(first))


def comparison(old, new, sources, spec, day):
    """Report which components the trial measured, including on an unpriceable leg."""
    lane = (old or new)[0]
    profile = spec.get("profile")
    base = profile["base"] if profile else spec["quote"]
    scope = "account" if profile else "spot_cash" if lane == "spot" else "commission_only"
    refs = [book[record[1]["source"]] if record else None for book, record in zip(sources, (old, new))]
    published = [ref.get("fx_bps") if ref else None for ref in refs]
    cross = base != spec["quote"]
    rates = published if cross else [0, 0]
    left, right = (calculate(record, spec, rate) for record, rate in zip((old, new), rates))
    untested = ["personal_tax", "other_costs"]
    if scope == "commission_only":
        status = "not_evaluated"
        notice = "Courtage seul. Change non évalué. Taxes, écart et glissement exclus."
        untested.extend(["fx", "transaction_tax", "levies", "spread", "slippage"])
    elif scope == "spot_cash":
        status = "not_evaluated"
        notice = "Comptant en devise de cotation. Change non évalué. Résidu séparé des liquidités."
        untested.extend(["fx", "transaction_tax", "spread", "slippage"])
    elif not cross:
        status = "not_applicable"
        notice = "Même devise. Aucun frais de change applicable à cette hypothèse."
    elif None in published or left is None or right is None:
        status = "unavailable"
        notice = "Change non évalué. Marge de change ou flux comparable indisponible."
        untested.append("fx")
    else:
        status = "evaluated"
        notice = "Hypothèse de conversion sur les deux sens. Cours, taxes et exécution constants."
    effect = None
    if status in ("evaluated", "not_applicable") and left and right:
        effect = difference(left["charges"]["fx"], right["charges"]["fx"])
    defaults = [name for name in ("spread_bps", "buy_levy_bps", "sell_levy_bps")
                if profile and name not in profile]
    coverage = dict(scope=scope, net_currency=base, untested=untested, assumed_zero=defaults, notice=notice,
                    fx=dict(status=status, source_bps_before=published[0], source_bps_after=published[1],
                            delta_cost=effect))
    as_of = profile.get("as_of") if profile else None
    issues = set()
    for key, record, ref in zip(("source_before", "source_after"), (old, new), refs):
        coverage[key] = None
        if ref:
            details = terms(ref, as_of, today=day, deadlines=ref.get("deadlines"))
            coverage[key] = dict(family=record[1]["source"], **details)
            issues.update(details["issues"])
    if as_of and issues.intersection({"future", "expired"}):
        coverage["notice"] += " Au moins un barème est hors période à la date du cas. Essai fictif uniquement."
    elif as_of and issues.intersection({"unknown_effect", "unknown_end", "retrospective", "review_due"}):
        coverage["notice"] += " Applicabilité des barèmes à la date du cas non établie."
    return left, right, coverage


def replays(before, after, affected, cases, *, sources, day):
    if not isinstance(cases, list) or len(cases) > 1000:
        raise Problem("Liste locale de 1 000 cas de contrôle au maximum attendue")
    supplied = {}
    skipped = 0
    for item in cases:
        if not isinstance(item, dict) or not isinstance(item.get("tariff"), str):
            raise Problem("Barème du cas de contrôle manquant")
        k = item["tariff"]
        if k not in before and k not in after:
            raise Problem("Barème de contrôle absent des deux versions")
        case = scenario(item, before.get(k), after.get(k), day)
        if k in affected:
            supplied.setdefault(k, []).append(case)
        else:
            skipped += 1
    results = []
    for k in sorted(affected):
        old, new = before.get(k), after.get(k)
        for spec, generated in supplied.get(k) or [scenario(None, old, new, day)]:
            left, right, coverage = comparison(old, new, sources, spec, day)
            delta, changed = None, None
            if left and right:
                a, b = D(left["net"]), D(right["net"])
                delta = difference(a, b)
                changed = (a > 0) != (b > 0) or (a < 0) != (b < 0)
            status = ("removed" if not new else "added" if not old else "unpriced" if delta is None
                      else "compared")
            results.append(dict(tariff=k, quote=spec["quote"], case=spec, generated=generated, synthetic=True,
                                before=left, after=right, status=status, delta_net=delta, sign_changed=changed, **coverage))
    return results, skipped
