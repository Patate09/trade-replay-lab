"""Write only local paper decisions. No transport layer, tokens or implied execution."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from common import RELEASE, Problem, fresh_folder, save, strictly_json
from engine import verify_report



def redact(source, out):
    """Construct a closed summary. No verbatim strings from input, dates, amounts, IDs or hashes."""
    doc = verify_report(strictly_json(source))
    plan = doc["sizing"]
    target = plan["target_net"]
    breached = {"cash", "exposure", "stop_budget", "daily_budget", "gap_budget",
                "daily_gap_budget", "time_budget", "daily_time_budget", "stress_budget", "liquidity"}.intersection(plan["blocks"])
    result = {
        "schema": "trade-summary/1", "version": RELEASE, "paper_only": True,
        "synthetic": doc["synthetic"], "state": doc["state"],
        "basis_status": "documented" if plan["basis"]["status"] == "documented" else "conditional",
        "target_sign": "positive" if target > 0 else "negative" if target < 0 else "zero_at_precision",
        "budget_status": ("exceeded" if breached else "unknown" if "stress_unpriced" in plan["blocks"]
                          else "within_model"),
    }
    save(fresh_folder(out) / "summary.json", result)
    return result


def freshness(report, now=None):
    now = now or datetime.now(timezone.utc)
    local = ZoneInfo(report["timezone"])
    cut = datetime.fromisoformat(report["date"] + "T" + report["at"]).replace(tzinfo=local)
    delay = (now - cut).total_seconds()
    if delay < 0 or (report["data"]["timing"] == "at_cut" and delay >= 300):
        return "approval_expired"
    basis = report["sizing"]["basis"]
    if any(not item.get("next_review") or item["next_review"] <= now.date().isoformat()
           for item in (basis["fees"], basis["tax"])):
        return "approval_undated"
    return None


def decision(source, expected_id, action, out, *, hypothesis=None, invalidation=None, reason=None, replaces=None):
    from engine import REASONS
    from journal import record

    report = strictly_json(source)
    if not isinstance(report, dict) or report.get("id") != expected_id:
        raise Problem("Cette décision concerne un autre rapport")
    if action not in {"accept", "reject"}:
        raise Problem("Décision de simulation invalide")
    if action == "accept":
        issue = freshness(report)
        if issue:
            raise Problem(REASONS[issue])
    verify_report(report)
    if action == "accept" and (
        report["state"] != "PAPER" or report["version"] != RELEASE
        or report["synthetic"] or report["blocks"] or report["cautions"]
        or report["provenance"] != {"prices": "historical", "assumptions": "declared"}
        or report["data"]["timing"] == "stale" or report["data"]["last_closed"] > report["at"]
        or report["execution"]["capacity"] != "sufficient" or report["execution"]["unconfirmed"]
        or report["execution"]["missed_target"]
    ):
        raise Problem("Le scénario est bloqué ou demande une vérification")
    if action == "accept":
        plan = report["sizing"]
        quality = report["data"]["coverage"]
        basis = plan["basis"]
        if (basis["status"] != "documented" or plan["blocks"] or plan["cautions"]
                or quality["calendar_status"] != "documented" or quality["missing_sessions"]
                or quality["unexpected_sessions"] or quality["adjustment"] != "split_adjusted"
                or report["evidence"]["status"] != "available"):
            raise Problem("Hypothèses à revoir avant toute acceptation sur papier")
        if (report["method"] != "orb" or report["execution"]["entry_volume_state"] != "sufficient"
                or report["evidence"].get("halt_on_date") or report["data"]["source"] == "synthetic"
                or report["funding"]["max_fill_quantity"] is None
                or report["sizing"]["fees_checked_for"] != report["date"]
                or any(basis[x].get("issues") for x in ("fees", "tax", "fx_entry", "fx_exit", "limits", "execution"))):
            raise Problem("Plan non admissible pour une décision papier")
    return record(out, report, action, hypothesis, invalidation, reason, replaces)


def check_after(doc, path, through=None):
    """Observe a price touch and a separate no-limit exit. Neither is proof of execution."""
    from journal import freeze
    from tracking import unjournaled

    return unjournaled(freeze(verify_report(doc)), path, through)
