"""Write only local paper decisions. No transport layer, tokens or implied execution."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from common import Problem, code, packed, strictly_json
from engine import verify_report
from market import bar, rows, BAR_COLS
from simulation import resolve, LABELS


def decision(source, expected_id, action, out):
    report = verify_report(strictly_json(source))
    if report["id"] != expected_id:
        raise Problem("Cette décision concerne un autre rapport")
    if action not in {"accept", "reject"}:
        raise Problem("Décision de simulation invalide")
    if action == "accept" and report["state"] != "PAPER":
        raise Problem("Le scénario est bloqué ou demande une vérification")
    record = {
        "schema": "trade-decision/1",
        "paper_only": True,
        "id": report["id"],
        "symbol": report["symbol"],
        "action": action,
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / (expected_id + ".json")
    try:
        with file.open("x", encoding="utf-8") as f:
            f.write(packed(record) + "\n")
    except FileExistsError as err:
        raise Problem("Décision déjà enregistrée") from err
    return record


def check_after(doc, path):
    """Check subsequent completed bars without skipping a missing five-minute interval."""
    from common import clock, minutes

    verify_report(doc)
    curve = doc["curve"]
    times = curve["clock"]
    start = len(curve["closes"])
    if times[start - 1] != doc["at"] or times[-1] != doc["until"]:
        raise Problem("Heures du rapport incohérentes")
    expected = [clock(minutes(t) - 5) for t in times[start:]]
    levels = doc["levels"]
    selected = {}
    for r in rows(path, BAR_COLS):
        if code(r["symbol"]) != doc["symbol"] or r["date"] != doc["date"] or r["time"] not in expected:
            continue
        if r["time"] in selected:
            raise Problem("Bougie dupliquée dans le suivi")
        selected[r["time"]] = bar(*(r[k] for k in BAR_COLS[3:]))
    for j, t in enumerate(expected):
        if t not in selected:
            if len(selected) > j:
                raise Problem("Suivi interrompu par une bougie absente")
            return {"status": "waiting", "next_bar": t, "paper_only": True}
        b = selected[t]
        hit = resolve(b.o, b.h, b.low, levels["stop"], levels["target"])
        if hit or j == len(expected) - 1:
            i, price = hit or (2, b.c)
            from economics import Costs

            c = Costs.from_dict(doc["costs"], doc["costs"]["quote"])
            net = c.profit(levels["entry"], price, doc["sizing"]["quantity"], LABELS[i])
            return {
                "status": LABELS[i],
                "bar_start": t,
                "price": price,
                "net": round(net, 6),
                "base": c.base,
                "paper_only": True,
            }
    raise Problem("Aucun créneau de suivi")
