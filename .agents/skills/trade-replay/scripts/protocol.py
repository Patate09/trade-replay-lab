"""Local precommitment of an ORB diagnostic. No price file is opened by registration."""

from __future__ import annotations

import json
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from common import RELEASE, Problem, digest, fresh_folder, integer, iso, packed, strictly_json
from engine import parse_case
from validation import POLICY


def register_commands(sub):
    p = sub.add_parser("study-plan", help="Figer les paramètres et la période avant de lire les cours")
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True, help="Plan ORB local, sans niveaux manuels")
    for option in ("train-from", "train-through", "test-from", "test-through"):
        p.add_argument("--"+option, required=True, metavar="AAAA-MM-JJ")
    p.add_argument("--paths", type=int, default=1000)
    p.add_argument("--seed", type=int, default=19)
    p = sub.add_parser("study-run", help="Ouvrir une seule fois la période réservée d’un protocole figé")
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--id", required=True, help="Empreinte complète du protocole")
    p.add_argument("--bars", type=Path, required=True, help="CSV local de séances complètes")
    p.add_argument("--out", type=Path, required=True, help="Dossier privé neuf")
    p = sub.add_parser("study-demo", help="Exemple daté en mémoire, sans registre ni historique externe")
    p.add_argument("--out", type=Path)


def specification(raw, start, end, first, last, paths, seed, *, demo=False):
    p, symbol, _, _, levels = parse_case(raw)
    if levels is not None:
        raise Problem("Seule la règle d’ouverture peut être testée sur des dates réservées")
    if not iso(start) <= iso(end) < iso(first) <= iso(last):
        raise Problem("Fixer des dates de mise au point strictement antérieures aux dates réservées")
    when = None if demo else datetime.now(ZoneInfo(p.market.timezone)).isoformat(timespec="seconds")
    return dict(schema="trade-study-plan/1", version=RELEASE, paper_only=True, symbol=symbol,
                registered_at=when, train_from=start, train_through=end, test_from=first, test_through=last,
                paths=integer(paths, "paths", 100, 5000), seed=integer(seed, "seed", 0, 2**32-1),
                profile_input=raw, policy=dict(POLICY), demo=demo)


@contextmanager
def registry(folder, create=False):
    import sqlite3
    from journal import location

    path = location(folder).with_name("studies.sqlite3")
    if path.is_symlink() or (not create and not path.is_file()):
        raise Problem("Registre d’études absent ou chemin non pris en charge")
    if create:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with closing(sqlite3.connect(path.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                                     uri=True, isolation_level=None, timeout=10)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE")
            if create and not db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone():
                db.execute("CREATE TABLE plans(id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
                db.execute("CREATE TABLE opened(id TEXT PRIMARY KEY, through TEXT NOT NULL)")
                for table in ("plans", "opened"):
                    for op in ("UPDATE", "DELETE"):
                        db.execute(f"""CREATE TRIGGER lock_{table}_{op} BEFORE {op} ON {table} BEGIN
                                      SELECT RAISE(ABORT, 'protocole immuable'); END""")
            expected = {f"lock_{t}_{op}" for t in ("plans", "opened") for op in ("UPDATE", "DELETE")}
            if {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='trigger'")} != expected:
                raise Problem("Registre altéré ou incompatible")
            latest = ""
            for key, through, raw in db.execute(
                    "SELECT opened.id, through, payload FROM opened LEFT JOIN plans USING(id) ORDER BY opened.rowid"):
                plan = json.loads(raw) if raw else {}
                if (digest(plan) != key or plan.get("test_through") != through
                        or plan.get("test_from", "") <= latest):
                    raise Problem("Historique des périodes incohérent")
                latest = through
            yield db, latest
            db.commit()
    except (sqlite3.Error, json.JSONDecodeError) as err:
        raise Problem("Registre d’études occupé, incompatible ou endommagé") from err


def require_fresh(plan, latest):
    if plan["test_from"] <= latest:
        raise Problem("Période déjà examinée. Choisir une période postérieure ou relire le rapport existant.")


def register(a):
    plan = specification(strictly_json(a.plan), a.train_from, a.train_through, a.test_from, a.test_through,
                         a.paths, a.seed)
    key = digest(plan)
    with registry(a.registry, create=True) as (db, latest):
        require_fresh(plan, latest)
        db.execute("INSERT OR IGNORE INTO plans VALUES (?,?)", (key, packed(plan)))
    return {k: v for k, v in plan.items() if k != "profile_input"} | {"id": key, "opened": False}


def consume(a):
    from journal import identifier, location

    key = identifier(a.id)
    if not a.bars.is_file():
        raise Problem("CSV absent. Aucune séance ouverte.")
    location(a.out)
    with registry(a.registry) as (db, latest):
        result = db.execute("SELECT payload FROM plans WHERE id=?", (key,)).fetchone()
        if not result:
            raise Problem("Protocole absent du registre")
        plan = json.loads(result[0])
        if (digest(plan) != key or plan["version"] != RELEASE or plan["policy"] != POLICY
                or plan["schema"] != "trade-study-plan/1" or plan["demo"]):
            raise Problem("Protocole modifié ou version incompatible")
        require_fresh(plan, latest)
        zone = ZoneInfo(plan["profile_input"]["profile"]["market"]["timezone"])
        if plan["test_through"] >= datetime.now(zone).date().isoformat():
            raise Problem("Attendre la fin de la dernière journée réservée avant de la consulter")
        out = fresh_folder(a.out)
        # Commit before the first read of any reserved prices, including a failed or interrupted read.
        db.execute("INSERT INTO opened VALUES (?,?)", (key, plan["test_through"]))
    return plan, out
