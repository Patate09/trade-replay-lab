#!/usr/bin/env python3
"""Trade Replay Lab, one command for research and paper decisions. Python 3.10+."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

# A trusted standalone copy needs its own modules even when Python omits the
# script directory. Resolve the file itself, never the caller's working folder.
if __name__ == "__main__" and (sys.flags.isolated or getattr(sys.flags, "safe_path", False)):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from agenda import load_calendar
from common import RELEASE, Problem, code, fresh_folder, integer, save, strictly_json
from engine import Profile, load_window, outcome, parse_case
from sample import example_window, files, sample_plan
from tape import capsule
from pricing import add_commands, run_pricing

import belgian_tob
import brief_view
import paper_audit
import paper_cadence
import paper_flows
import paper_series
import paper_shock
import paper_tickets
import trade_brief

# Pair each anonymous JSON command with its translation and safe result renderer.
# The same table guards argument errors before argparse can echo untrusted input.
PAPER_CHECKS = (
    ("bilan", "brief", trade_brief, brief_view.answer),
    ("serie", "series", paper_series, paper_series.answer),
    ("lots", "tickets", paper_tickets, paper_tickets.answer),
    ("apports", "flows", paper_flows, paper_flows.answer),
    ("tob", "belgian-tax", belgian_tob, belgian_tob.answer),
    ("rythme", "cadence", paper_cadence, paper_cadence.answer),
    ("robustesse", "robustness", paper_audit, paper_audit.answer),
    ("choc", "shock", paper_shock, paper_shock.answer),
)
CHECKS = {name: (fr, module, render) for fr, en, module, render in PAPER_CHECKS for name in (fr, en)}


def options(p):
    p.add_argument("--out", type=Path, required=True, help="Local output directory")
    p.add_argument("--paths", type=int, default=10000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument(
        "--validation", type=int, default=1000, help="Forecasts per eligible holdout date. 0 disables."
    )
    p.add_argument("--events", type=Path, help="Local point-in-time event CSV")
    p.add_argument("--event-calendar", type=Path, help="Historique local des annonces et publications")
    p.add_argument("--history-profiles", type=Path, help="Profils locaux datés connus à chaque signal historique")
    p.add_argument("--tape", action="store_true", help="Also write bars.json for local what-if replay")
    p.add_argument("--json-only", action="store_true", help="Skip the local HTML card")


def inputs(p):
    p.add_argument("--plan", type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--bars", type=Path, help="Start-stamped exchange-local CSV[.gz]")
    source.add_argument("--chart", type=Path, help="Saved Yahoo 5m chart JSON[.gz]")


class ReplayParser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        # A misspelled flag or unquoted path can otherwise echo private text on stderr.
        args = sys.argv[1:] if args is None else args
        protected = next((token for token in args if token in CHECKS or token in ("frais", "fee-check")), None)
        if protected is None:
            return super().parse_args(args, namespace)
        from contextlib import redirect_stderr
        from io import StringIO
        try:
            with redirect_stderr(StringIO()):
                return super().parse_args(args, namespace)
        except SystemExit as exc:
            if exc.code:
                message = ("Arguments invalides ou répétés. Mets le chemin ou la question entre guillemets. "
                           "Voir frais --help." if protected == "frais" else
                           "Invalid or repeated arguments. Quote the path or question. See fee-check --help.")
                if protected in CHECKS:
                    message = (f"Arguments invalides ou répétés. Voir {protected} --help."
                               if protected == CHECKS[protected][0]
                               else f"Invalid or repeated arguments. See {protected} --help.")
                print(message, file=sys.stderr)
            raise


def parser():
    a = ReplayParser(description=__doc__, allow_abbrev=False)
    a.add_argument("--version", action="version", version=RELEASE)
    sub = a.add_subparsers(dest="cmd", required=True)
    import before_buy
    before_buy.register(sub)
    for _, _, module, _ in PAPER_CHECKS:
        module.register(sub)
    p = sub.add_parser("example", help="FICT in one screen, offline / Fiche FICT hors ligne")
    view = p.add_mutually_exclusive_group()
    view.add_argument("--lang", choices=("en", "fr"), default="en", help="Terminal language / Langue")
    view.add_argument("--json", action="store_true", help="Full paper card / Fiche complète")
    add_commands(sub)
    import agenda
    import companies
    import maintenance
    agenda.register(sub)
    companies.register(sub)
    maintenance.register(sub)
    from protocol import register_commands
    register_commands(sub)
    p = sub.add_parser("pilot", help="Comparer sur six cas fictifs le calcul seul et la fiche en mémoire")
    p.add_argument("--rounds", type=int, default=7, help="Nombre de passages techniques, de 1 à 101")
    p.add_argument("--out", type=Path, help="Dossier neuf pour les exercices fictifs et le corrigé")
    p = sub.add_parser("pilot-score", help="Agréger localement des réponses codées déjà autorisées")
    p.add_argument("--answers", type=Path, required=True)
    p = sub.add_parser("card", help="Fiche papier avant décision, sans simulation ni écriture par défaut")
    card_options(p)
    p = sub.add_parser("coach", help="Réponse française cadrée, sans ordre ni décision automatique")
    card_options(p)
    p.add_argument("--intent", default="assess",
                   choices=("assess", "followup", "order", "credentials", "advice", "promise", "leverage", "broker"))
    p.add_argument("--id")
    p = sub.add_parser("rehearse", help="Exercice fictif complet et déterministe, en mémoire, sans journal")
    p.add_argument("--summary", "--resume", choices=("fr", "en"), help="Texte court / Short text")
    options(sub.add_parser("demo", help="Run the deterministic offline example"))
    p = sub.add_parser("test", help="Replay a plan or the first opening-range breakout")
    inputs(p)
    options(p)
    p = sub.add_parser("quick", help="Find and replay the first breakout of the last available session")
    p.add_argument("--symbol", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--download", action="store_true", help="Request one public chart")
    source.add_argument("--chart", type=Path)
    p.add_argument(
        "--profile", type=Path, help="Local profile JSON. Default is an illustrative USD/EUR profile."
    )
    p.add_argument("--fx", type=float, help="Quote units per account currency unit")
    p.add_argument("--qty", type=int)
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--synthetic", dest="price_origin", action="store_const", const="synthetic",
                      help="Declare generated chart prices")
    kind.add_argument("--historical", dest="price_origin", action="store_const", const="historical",
                      help="Declare the saved chart to be a historical observation")
    options(p)
    p = sub.add_parser("cost", help="Cost and budget gate without any candles or network access")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--quantities", type=int, nargs="+")
    p = sub.add_parser("basket", help="Stress simultaneous paper plans against one shared cash and day budget")
    p.add_argument("--plans", type=Path, nargs="+", required=True)
    p = sub.add_parser("sample", help="Make synthetic CSV and plan files for offline use")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser(
        "reference", help="Verify the original TSLA video example and run a fee-aware alternative"
    )
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--chart", type=Path)
    source.add_argument("--download", action="store_true", help="Explicitly fetch a pinned GitHub fixture")
    options(p)
    p = sub.add_parser("daily", help="Screen grouped daily, split-adjusted OHLCV for watch patterns")
    p.add_argument("--bars", type=Path, required=True)
    p.add_argument("--through", required=True, help="Last completed local session")
    p.add_argument("--calendar", type=Path, help="Dated local session calendar (JSON)")
    p.add_argument("--unit", help="Price currency, major units only")
    p.add_argument("--adjustment", choices=["unknown", "raw", "split_adjusted", "total_return"])
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--synthetic", dest="synthetic", action="store_const", const=True)
    kind.add_argument("--historical", dest="synthetic", action="store_const", const=False)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("universe", help="Screen a global snapshot. Does not simulate any price paths.")
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--companies", type=Path)
    source.add_argument("--download", action="store_true", help="Explicitly fetch 4 public ranking tables")
    for x in ("sales", "earnings", "pe"):
        p.add_argument("--" + x, type=Path)
    p.add_argument("--extra", type=Path, action="append", default=[])
    p.add_argument("--watch", nargs="*", default=[])
    p.add_argument("--date", help="Observation date of local snapshot, YYYY-MM-DD")
    p.add_argument("--through", help="Require a snapshot at this cutoff, YYYY-MM-DD")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("batch", help="Stream sorted CSV[.gz], one analysis per requested symbol")
    for x in ("manifest", "profiles", "bars", "out"):
        p.add_argument("--" + x, type=Path, required=True)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--paths", type=int, default=10000)
    p.add_argument("--seed", type=int, default=19)
    p.add_argument("--validation", type=int, default=0)
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--synthetic", dest="synthetic", action="store_const", const=True)
    kind.add_argument("--historical", dest="synthetic", action="store_const", const=False)
    for what in ("chart", "news"):
        p = sub.add_parser(what, help="Explicit one-symbol public download. Delayed or unavailable.")
        p.add_argument("--download", action="store_true", help="Explicit consent required for this request")
        p.add_argument("--symbol", required=True)
        p.add_argument("--file", type=Path, required=True)
        if what == "news":
            p.add_argument("--timezone", required=True, help="IANA exchange time zone")
    for kind in ("facts", "disclosures"):
        p = sub.add_parser(kind, help="Local SEC company facts or House Clerk disclosure index")
        p.add_argument("--file", type=Path, required=True)
        p.add_argument("--before", required=True, help="Exclusive day YYYY-MM-DD")
        if kind == "facts":
            p.add_argument("--annual", action="store_true")
        else:
            p.add_argument("--member")
    p = sub.add_parser("events", help="Filter local news, earnings and disclosures at the plan time")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--events", type=Path, required=True)
    p.add_argument("--event-calendar", type=Path)
    p = sub.add_parser("check", help="Check a previous paper scenario against completed CSV bars, once")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--bars", type=Path, required=True)
    p.add_argument("--through", help="Clôture locale AAAA-MM-JJTHH:MM")
    p = sub.add_parser("close-unknown", help="Classer une issue indéterminée à échéance, fonds toujours réservés")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--expect-head", required=True)
    for command, desc in (("track", "Suivre une fois les bougies clôturées d’un dossier retenu"),
                          ("resolve-unknown", "Rapprocher une issue classée avec une preuve locale complémentaire"),
                          ("replay-reject", "Rejouer un refus séparément du solde papier")):
        p = sub.add_parser(command, help=desc)
        p.add_argument("--journal", type=Path, required=True)
        p.add_argument("--id", required=True)
        p.add_argument("--bars", type=Path, required=True)
        if command == "resolve-unknown":
            p.add_argument("--expect-head", required=True)
        else:
            p.add_argument("--through", required=True, help="Clôture locale AAAA-MM-JJTHH:MM")
        p.add_argument("--exit-per-base", type=float)
        p.add_argument("--fx-source")
        p.add_argument("--fx-at")
        if command == "replay-reject":
            p.add_argument("--record", action="store_true", help="Conserver ce rejeu sans effet sur le solde")
    p = sub.add_parser("redact", help="Write only anonymous categories to a new local folder")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("decide", help="Record an explicit, local paper decision. Never sends orders.")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--action", choices=["accept", "reject"], required=True)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, dest="journal")
    target.add_argument("--journal", type=Path)
    p.add_argument("--hypothesis", help="target_before_stop ou above_entry")
    p.add_argument("--invalidation", help="stop_or_expiry ou stop_or_lower_close")
    p.add_argument("--reason", help="rule_test, risk, costs, uncertainty, timing ou user_declined")
    p.add_argument("--replaces", help="Identifiant complet de la version précédente")
    p = sub.add_parser("ledger", help="Contrôler la chaîne du journal et relire le solde papier")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--id")
    p.add_argument("--expect-head", help="Empreinte précédemment conservée hors du journal")
    p = sub.add_parser("weekly", help="Bilan papier d’une semaine ISO, refus séparés")
    p.add_argument("--week", required=True, help="Semaine ISO AAAA-Wss")
    period_options(p)
    p = sub.add_parser("annual", help="Synthèse annuelle privée, par devise et version de règle")
    p.add_argument("--year", required=True, help="Année civile AAAA")
    period_options(p)
    p = sub.add_parser("cancel", help="Libérer un scénario papier avant la première observation")
    p.add_argument("--journal", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--reason", required=True)
    for command in sub.choices.values():
        command.allow_abbrev = False
    return a


def period_options(p):
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--journal", type=Path)
    source.add_argument("--demo", action="store_true", help="Exercice fictif T13 en mémoire")
    p.add_argument("--expect-head", help="Empreinte à retrouver dans la chaîne du journal")
    p.add_argument("--out", type=Path, help="Export privé facultatif vers un dossier local neuf")


def card_options(p):
    source = p.add_mutually_exclusive_group()
    source.add_argument("--plan", type=Path)
    source.add_argument("--profile", type=Path)
    source.add_argument("--report", type=Path)
    for key in ("symbol", "date", "at", "until"):
        p.add_argument("--" + key)
    for key in ("entry", "stop", "target"):
        p.add_argument("--" + key, type=float)
    p.add_argument("--qty", type=int)
    p.add_argument("--journal", type=Path, help="Lecture seule du disponible")
    p.add_argument("--out", type=Path, help="Dossier neuf pour la fiche JSON et HTML")


def analyze(a):
    fresh_folder(a.out)
    explicit = None
    original = None
    simulated = None
    example_fees = False
    if a.cmd == "demo":
        simulated = True
        w, p = example_window()
        origin = "synthetic"
    elif a.cmd == "quick":
        from openings import first_cross
        from market import read_chart, chart_origin

        s = code(a.symbol)
        if a.download and a.price_origin == "synthetic":
            raise Problem("Utiliser un fichier local pour les cours fictifs")
        if a.profile:
            params = strictly_json(a.profile)
            if not isinstance(params, dict) or type(params.get("synthetic", False)) is not bool:
                raise Problem("Profil ou indicateur synthetic invalide")
            example_fees = params.get("synthetic", False)
            params = params.get("profile", params)
        else:
            example_fees = True
            params = sample_plan()["profile"]
            params.pop("savings", None)
            params["market"].pop("calendar", None)
            params["market"].pop("adjustment", None)
            params["limits"]["quantity"] = 1
            if a.fx is None:
                raise Problem("Exemple USD/EUR. Fournir --fx en USD par EUR ou charger un profil.")
            print(
                "Frais et budget fictifs du profil USD/EUR. Les vérifier avant interprétation.",
                file=sys.stderr,
            )
        if a.fx is not None:
            params["costs"]["per_base"] = a.fx
            params.pop("fees_checked_for", None)
        if a.qty is not None:
            params["limits"]["quantity"] = a.qty
        if a.fx is not None or a.qty is not None:
            params.pop("basis", None)
        p = Profile.parse(params)
        if a.download:
            from sources import get_chart

            a.chart = a.out / "chart.json"
            info = get_chart(s, a.chart)
            save(a.out / "source.json", info)
        chart = read_chart(a.chart)
        prices = chart_origin(chart, "historical" if a.download else a.price_origin) or "unknown"
        w = first_cross(a.chart, s, p, chart=chart)
        if w is None:
            provenance = p.origins(prices=prices, example=example_fees)
            no = {
                "symbol": s,
                "state": "WAIT",
                "paper_only": True,
                "version": RELEASE,
                "provenance": provenance,
                "synthetic": "synthetic" in provenance.values(),
                "reason": "Aucun signal confirmé sur la dernière séance disponible.",
            }
            save(a.out / "wait.json", no)
            return no
        w.price_origin = prices
        origin = "chart" if a.profile else "chart-example-fees"
    elif a.cmd == "reference":
        from reference import source_window, reference, reference_plan

        if a.download:
            from sources import get_reference

            a.chart = a.out / "TSLA-60d5m.json.gz"
            get_reference(a.chart)
        w = source_window(a.chart)
        original = {"16:00": reference(w), "15:55": reference(w, 76)}
        if original["16:00"]["counts"] != [2938, 2548, 4514] or original["16:00"]["historical"] != [
            13,
            15,
            5,
        ]:
            raise Problem("Référence non reproduite")
        p = Profile.parse(reference_plan()["profile"])
        # The pinned reference supplies a fallback only for unlabelled prices.
        simulated = False if w.price_origin is None else None
        example_fees = True
        origin = "pinned-tsla"
    else:
        raw = strictly_json(a.plan)
        origin = "chart" if a.chart else "csv"
        w, p, explicit = load_window(raw, a.chart or a.bars, origin)
        simulated = raw.get("synthetic")
    doc = outcome(
        w,
        p,
        explicit,
        paths=a.paths,
        seed=a.seed,
        validation=a.validation,
        event_path=a.events,
        event_calendar=load_calendar(a.event_calendar),
        synthetic=simulated,
        example_fees=example_fees,
        origin=origin,
        history_profiles=strictly_json(a.history_profiles) if a.history_profiles else None,
    )
    if original:
        save(a.out / "reference.json", {**original, "provenance": doc["provenance"], "synthetic": doc["synthetic"]})
    if a.tape:
        save(a.out / "bars.json", capsule(w, p, explicit, synthetic=simulated, example_fees=example_fees, report=doc))
    if not a.json_only:
        from report import html_report
        from common import write_file

        write_file(a.out / "report.html", html_report(doc, original))
    save(a.out / "report.json", doc)
    return {
        k: doc[k] for k in ("symbol", "date", "at", "until", "id", "version", "state", "messages",
                            "sizing", "sim", "execution", "price_model_only", "paper_only",
                            "synthetic", "provenance", "data", "method_evidence")
    }


def execute(a):
    if a.cmd in CHECKS:
        return CHECKS[a.cmd][1].command(a)
    if a.cmd in ("frais", "fee-check"):
        from before_buy import check
        return check(a)
    if a.cmd == "example":
        from first_look import example_card
        return example_card()
    if a.cmd == "companies":
        from companies import command
        return command(a)
    if a.cmd == "calendar":
        from agenda import command
        return command(a)
    if a.cmd == "fee-review":
        from maintenance import command
        return command(a)
    if a.cmd in ("pilot", "pilot-score"):
        from pilot import pilot_command
        return pilot_command(a)
    if a.cmd in ("study-plan", "study-run", "study-demo"):
        from study import study_command
        return study_command(a)
    if a.cmd in ("weekly", "annual"):
        from review import review_command

        return review_command(a)
    if a.cmd in ("coach", "rehearse"):
        from coach import coach, rehearse

        return rehearse() if a.cmd == "rehearse" else coach(a)
    if a.cmd == "card":
        from card import make_card

        return make_card(a)
    if a.cmd in ("fees", "compare", "spot", "spot-demo"):
        return run_pricing(a)
    if a.cmd in {"demo", "test", "reference", "quick"}:
        return analyze(a)
    if a.cmd == "basket":
        from basket import assess_basket

        return assess_basket([strictly_json(path) for path in a.plans])
    if a.cmd == "cost":
        raw = strictly_json(a.plan)
        p, symbol, day, at, levels = parse_case(raw, arithmetic=True)
        if levels is None:
            raise Problem("Fournir entry, stop et target dans levels pour le test de coût")
        provenance = p.origins(raw.get("synthetic"))
        return {
            "paper_only": True,
            "symbol": symbol,
            "date": day,
            "at": at,
            "base": p.costs.base,
            "quote": p.costs.quote,
            "prices": levels,
            "until": p.until,
            "synthetic": "synthetic" in provenance.values(),
            "provenance": provenance,
            "costs": asdict(p.costs),
            "cases": [
                p.assess(levels, day, at, quantity=integer(q, "quantity", 1, 10**7))
                for q in a.quantities or [p.limits.quantity]
            ],
        }
    if a.cmd == "sample":
        files(a.out)
        return {"synthetic": True, "folder": str(a.out)}
    if a.cmd == "daily":
        from scanner import daily

        return daily(a.bars, a.through, a.out, unit=a.unit, adjustment=a.adjustment, synthetic=a.synthetic,
                     calendar=strictly_json(a.calendar) if a.calendar else None)
    if a.cmd == "universe":
        from universe import screen

        fresh_folder(a.out)
        if a.download:
            from sources import get_snapshots

            if a.date or a.pe or a.sales or a.earnings:
                raise Problem("Ne pas mélanger observation téléchargée et anciennes tables")
            d = a.out / "raw"
            info = get_snapshots(d)
            a.date = info[0]["time"][:10]
            a.companies, a.sales, a.earnings, a.pe = (d / item["file"] for item in info)
        if not a.date:
            raise Problem("Date de collecte requise (--date)")
        s, _ = screen(
            a.companies,
            a.date,
            a.out,
            extra=a.extra,
            sales=a.sales,
            earnings=a.earnings,
            pe=a.pe,
            watch=a.watch,
            through=a.through,
        )
        return {k: v for k, v in s.items() if k not in ("by_country", "digests")}
    if a.cmd == "batch":
        from batch import run

        return run(
            a.bars,
            a.manifest,
            a.profiles,
            a.out,
            paths=a.paths,
            seed=a.seed,
            validation=a.validation,
            workers=a.workers,
            synthetic=a.synthetic,
        )
    if a.cmd in ("news", "chart"):
        if not a.download:
            raise Problem("Téléchargement désactivé. Accord explicite et option --download requis.")
        from sources import get_chart, get_news

        return get_chart(a.symbol, a.file) if a.cmd == "chart" else get_news(a.symbol, a.timezone, a.file)
    if a.cmd == "facts":
        from documents import statements

        return statements(a.file, a.before, a.annual)
    if a.cmd == "disclosures":
        from documents import disclosures

        return disclosures(a.file, a.before, a.member)
    if a.cmd == "events":
        from evidence import events

        p, s, day, at, _ = parse_case(strictly_json(a.plan))
        data = events(a.events, s, day, at, p.market.timezone)
        if a.event_calendar:
            from agenda import snapshot
            data["calendar"] = snapshot(load_calendar(a.event_calendar), s, day, at, p.market.timezone, p.until)
        return data
    if a.cmd == "check":
        from paper import check_after

        return check_after(strictly_json(a.report), a.bars, a.through)
    if a.cmd == "close-unknown":
        from journal import close_unknown

        return close_unknown(a.journal, a.id, a.expect_head)
    if a.cmd in ("track", "replay-reject", "resolve-unknown"):
        from tracking import replay_reject, resolve_unknown, track

        fx = (a.exit_per_base, a.fx_source, a.fx_at)
        source = None if all(x is None for x in fx) else fx
        if a.cmd == "resolve-unknown":
            return resolve_unknown(a.journal, a.id, a.expect_head, a.bars, source)
        if a.cmd == "replay-reject":
            return replay_reject(a.journal, a.id, a.bars, a.through, source, record=a.record)
        return track(a.journal, a.id, a.bars, a.through, source)
    if a.cmd == "redact":
        from paper import redact

        return redact(a.report, a.out)
    if a.cmd == "decide":
        from paper import decision

        return decision(a.report, a.id, a.action, a.journal, hypothesis=a.hypothesis,
                        invalidation=a.invalidation, reason=a.reason, replaces=a.replaces)
    if a.cmd in ("ledger", "cancel"):
        from journal import cancel, ledger

        if a.cmd == "cancel":
            return cancel(a.journal, a.id, a.reason)
        return ledger(a.journal, a.id, a.expect_head)
    raise Problem("Commande inconnue")


def main(argv=None):
    # argparse may print help before parse_args returns. Keep Windows pipes, JSON and help consistent.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        args = parser().parse_args(argv)
        result = execute(args)
        if args.cmd in ("rehearse", "companies") and args.summary:
            from short_reports import company_lines, rehearsal_lines
            lines = (company_lines(result, args.summary, args.issuer) if args.cmd == "companies"
                     else rehearsal_lines(result, args.summary))
            print("\n".join(lines))
            return 0
        if args.cmd in CHECKS:
            answer = CHECKS[args.cmd][2]
            print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False) if args.json
                  else answer(result, args.language))
            return 0 if result["state"] == "ESTIMATE" else 2
        if args.cmd in ("frais", "fee-check"):
            from fee_receipt import answer
            print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False) if args.json
                  else answer(result, args.language, details=args.details))
            return 0 if result["state"] == "ESTIMATE" else 2
        if args.cmd == "example" and not args.json:
            from first_look import summary
            print(summary(result, args.lang))
        else:
            print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False))
        return 0
    except (
        OSError,
        ValueError,
        ZoneInfoNotFoundError,
        TypeError,
        KeyError,
        IndexError,
        ArithmeticError,
        EOFError,
    ) as err:
        print("trade-replay · " + str(err)[:320], file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
