"""Rehearse a local upgrade on generated cases only. Never accept a journal as input."""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import package


# The immutable test fixtures below come from locally archived lab builds.
# Never execute a different build based only on the checksum lying beside it.
LEGACY = {
    "0.4.0": "f505684bdc8d6aa06a25cefbf381ef60e9b46dc75f046296a30f060ae40f2641",
    "0.5.0": "e7f397a8cb7c55b9d709cb3747279b9981bcedfc5faf07cd1bf412eca7aa542f",
    "0.6.0": "473be1dc3ad1f5bb584e3835177056d3a83d1c9582e35fc0f8654d0756030841",
    "0.7.0": "1df4243e09befe9128ce77ff22b30c2d78a509baf105344b7e330938d2a00edf",
    "0.7.1": "7db0ceb62e8bb4dd9a34aa533c8e526f9ee7948027e23ffa68bedaf607c6b60b",
    "0.7.2": "3741da605d8b40ad9a42d2d4afde4c93dca81f3c2c60bd82661157514765a069",
    "0.7.3": "fa379895f8aa477b0b2f0753ad888d2b55bf03961a616844c76da313410bdc0c",
    "0.7.4": "864046df09a461509a41729d30c8b5e399cfbc1bcaf2f9ab3307a051bab26e2d",
    "0.7.5": "fda64266540ab9111333f0ef4363eda29ce1d2b0239f9c182f224e2709ece727",
    "0.7.6": "a67425e3646a35eb2ec868d6b66728014169fb7ed38b1859daa80969c2fb5773",
    "0.7.7": "905f0803335e36fc325305a443c210fd1a10671cde3ed312061492673ac6543d",
    "0.7.8": "3179b71229e2507c41b8af3b1f438e9dcf0076371158073aba26f99e57cbbd14",
    "0.7.9": "89fb2e400840464a7dda3011f8767106cd69bc807258fc683b2aae05604fc37a",
    "0.8.0": "b40a03c1ed13475fbceea9280a6d55ae0f5969eebb9e09564f67d55be50dd6b2",
    "0.9.0": "f988b33e1cbe79e24a1473379e622961892e120739fde5a7d2b7b3255d545f22",
    "0.10.0": "056f2199cdf2d44ffc96328d58e191047941aa14c529583cad38efe971efa193",
    "0.11.0": "8ca9ac2a72b0b522cb6c8bc2fa4e4db400985bdf09054cd14a370140eed7b9da",
    "0.11.1": "7987ec6bc1160420b48b6dd365db1e60b25d8b45505a9fedb73c2c21136b95ff",
    "0.11.2": "79d218ea08848c9c81b5c6091df4244663e5bc49548001ae80d64fbb6d4ec378",
    "0.11.3": "b6a5163d27002c1745ebfce3c485c07c861a35ce1ae9d57e1fbde39874ac3430",
}
GROUPS = ("closed", "open", "cancelled", "rejected", "revised")
LAB, SINGLE = "trade-replay-lab", "trade-replay"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_pair(folder, destination):
    """Check all bytes before extraction, including exact names and a second independent build."""
    files = package.contents()
    allowed = {LAB: files, SINGLE: {k: files[(package.SKILL/k).as_posix()] for k in package.FILES}}
    expected = {LAB+".zip", SINGLE+".zip", "SHA256SUMS.txt"}
    require({p.name for p in folder.iterdir()} == expected, "Fichier de distribution absent ou inattendu")
    with tempfile.TemporaryDirectory() as work:
        twin = Path(work)/"rebuild"
        with contextlib.redirect_stdout(io.StringIO()):
            package.build(twin)
        for name in sorted(expected):
            path = folder/name
            require(path.is_file() and path.resolve() == folder.resolve()/name
                    and path.read_bytes() == (twin/name).read_bytes(), "Reconstruction différente ou fichier lié")
        for stem, data in allowed.items():
            with ZipFile(twin/(stem+".zip")) as z:
                require(z.namelist() == [stem+"/"+k for k in sorted(data)] and z.testzip() is None,
                        "Liste de fichiers ou intégrité incorrecte")
                require(all(z.read(stem+"/"+k) == v for k, v in data.items()), "Sources différentes")
        destination.mkdir(exist_ok=False)
        for stem in allowed:
            with ZipFile(twin/(stem+".zip")) as z:
                z.extractall(destination)
    return {k: len(v) for k, v in allowed.items()}


def unpack_legacy(folder, version, destination):
    require(version in LEGACY, "Version historique sans référence")
    raw = (folder/(LAB+".zip")).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == LEGACY[version], "Archive historique non reconnue")
    with ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        require(z.testzip() is None and len(set(names)) == len(names)
                and all(n.startswith(LAB+"/") and "\\" not in n and ":" not in n
                        and not {"", ".", ".."}.intersection(n.split("/")) for n in names),
                "Contenu historique inattendu")
        destination.mkdir(exist_ok=False)
        z.extractall(destination)
    return destination/LAB


def compare_ledgers(before, after):
    for doc in (before, after):
        ids = [k for group in GROUPS for k in doc[group]]
        decisions = [e["id"] for e in doc["history"] if e["action"] in ("accept", "reject")]
        require(len(set(ids)) == len(ids) and sorted(ids) == sorted(decisions)
                and doc["events"] == len(doc["history"]), "Dossier manquant ou dupliqué")
    for key in before.keys() | after.keys():
        if key != "version":
            require(key in before and key in after and before[key] == after[key],
                    "Écart à la réouverture du journal, champ "+key)
    return len(ids)


def verify_batch(symbols, rows, summary, paths):
    n = len(symbols)
    require(n and len(set(symbols)) == n and sorted(symbols) == sorted(r["symbol"] for r in rows),
            "Lot incomplet ou instruments dupliqués")
    require(summary["simulated"] == n and summary["paths"] == n*paths and summary["states"] == {"BLOCK": n}
            and all(r["state"] == "BLOCK" and int(r["paths"]) == paths for r in rows),
            "Effectifs du lot incorrects")
    return n


def run(root, *args, failure=None):
    cmd = [sys.executable, "-B", "-s", "-E", "-X", "utf8", *map(str, args)]
    result = subprocess.run(cmd, cwd=root, capture_output=True, encoding="utf-8", timeout=180)
    if failure:
        require(result.returncode and failure in result.stderr, "Refus attendu absent ou incorrect")
    else:
        require(result.returncode == 0, "Exécution locale échouée\n"+result.stderr[-1100:])
    return result.stdout.strip()


def cli(root, *args):
    return json.loads(run(root, "replay.py", *args))


def batch(root, work):
    data = run(root, "tools/load_test.py", work, "--instruments", 25, "--days", 24, "--workers", 2)
    summary = json.loads(data.splitlines()[-1])
    with (work/"manifest.csv").open(encoding="utf-8-sig", newline="") as f:
        names = [r["symbol"] for r in csv.DictReader(f)]
    with (work/"output"/"results.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    require(summary["requested"] == len(names) == 25 and summary["unrequested_in_bars"] == 0,
            "Manifeste du lot incomplet")
    return dict(instruments=verify_batch(names, rows, summary, 10000), paths=summary["paths"], states=summary["states"],
                seconds=summary["seconds"], days=summary["days"])


# Run the corresponding archived test helper in a *separate* interpreter.
# All dates, sources, balances, decisions, symbols and outcomes here are test data.
CREATE_LEGACY = """
import json, sys
from pathlib import Path
sys.path.insert(0,"tests")
from test_p2 import eligible, invoke, write_json, NOTES, UP, DOWN, DAY, csv_file
book = Path("../original")
def add(symbol, action, seed=19, replaces=None):
    doc = eligible(symbol, seed=seed, quantity=2)
    path = write_json(Path("../"+symbol+".json"), doc)
    opts = NOTES if action == "accept" else ["--reason","user_declined"]
    rev = ["--replaces", replaces] if replaces else []
    invoke("decide", "--report", path, "--id", doc["id"], "--action", action,
           "--journal", book, *opts, *rev)
    return doc["id"]
void = add("VOID", "accept")
invoke("cancel", "--id", void, "--journal", book, "--reason", "user_declined")
prior = add("EDIT", "reject")
add("EDIT", "reject", 27, prior)
a = add("DONE", "accept")
add("HELD", "accept")
b = add("SKIP", "reject")
bars = csv_file(Path("../closed.csv"), [("10:15", UP)], "DONE")
invoke("track", "--id", a, "--journal", book, "--bars", bars, "--through", DAY+"T10:20")
if sys.argv[1] != "0.4.0":
    bars = csv_file(Path("../shadow.csv"), [("10:15", DOWN)], "SKIP")
    invoke("replay-reject", "--journal", book, "--id", b, "--bars", bars,
           "--through", DAY+"T10:20", "--record")
print(json.dumps(invoke("ledger", "--journal", book)))
"""


def snapshot(folder):
    return {f.name: f.read_bytes() for f in folder.iterdir()}


# Additional pre-fix cases produced by the pinned 0.7.5 test harness only.
CREATE_LIMIT_CASES = """
import json, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, "tests")
from test_p2 import eligible, invoke, write_json, NOTES, UP, DAY, csv_file
from engine import Profile

def record(folder, doc, action):
    path = write_json(Path("..") / (doc["id"] + ".json"), doc)
    opts = NOTES if action == "accept" else ()
    invoke("decide", "--report", path, "--id", doc["id"], "--action", action,
           "--journal", folder, *opts)

def follow(folder, doc, bar, mode="track"):
    bars = csv_file(Path("../prices.csv"), [("10:15", bar)], doc["symbol"])
    opts = ("--record",) if mode == "replay-reject" else ()
    invoke(mode, "--journal", folder, "--bars", bars, "--id", doc["id"], "--through", DAY+"T10:20", *opts)

# Adjust only the archived fixture's fictional inputs, keeping the old parser and journal writer.
parse = Profile.parse
def stepped(raw):
    raw["reward"] = 30
    raw["costs"].update(commission_bps=0, minimum_quote=0, brackets=[[105,0,0],[1000,25,0]])
    return parse(raw)

with patch.object(Profile, "parse", side_effect=stepped):
    doc = eligible(quantity=1, risk=10, daily_remaining=10, committed_risk=0)
record("../T1", doc, "accept")
limits = dict(quantity=1, reserve=0, committed_risk=0, daily_remaining=100, risk=100)
cash = eligible(cash=200, **limits)["funding"]["held_cash"]
doc = eligible(cash=cash, **limits)
record("../T2", doc, "accept")
follow("../T2", doc, (.01, .02, .01, .01, 50))
a, b = eligible(seed=19), eligible(seed=20)
record("../T3", a, "reject")
record("../T3", b, "accept")
follow("../T3", b, UP)
follow("../T3", a, UP, "replay-reject")
print(json.dumps({k: invoke("ledger", "--journal", Path("..") / k) for k in ("T1", "T2", "T3")}))
"""


def check_limit_cases(current, old, work):
    """Read three copies, verify the original history, and allow only the intended changes."""
    before = json.loads(run(old, "-c", CREATE_LIMIT_CASES))
    results = {}
    for case, earlier in before.items():
        original, copy = work/case, work/(case+"-copy")
        raw = snapshot(original)
        shutil.copytree(original, copy)
        args = ("--journal", copy, "--expect-head", earlier["head"])
        view = cli(current, "ledger", *args)
        require(view["history"] == earlier["history"] and view["head"] == earlier["head"]
                and view["events"] == earlier["events"], "Historique modifié pour "+case)
        start, balance = earlier["balance"], view["balance"]
        if case == "T1":
            require(view["open"] == earlier["open"] and start["held_loss"] < 10
                    and abs(balance["held_loss"]-20.102894524710962) < 1e-10
                    and balance["held_cash"] == start["held_cash"]
                    and balance["blocks"] == ["basket_daily_budget"], "Réserve à échéance incohérente")
            check = dict(old_loss=start["held_loss"], raised_loss=balance["held_loss"])
        elif case == "T2":
            require(view["closed"] == earlier["closed"] and start["cash_shortfall"] == 0
                    and start["realized_loss"] == balance["realized_loss"]
                    and balance["cash_shortfall"] == balance["realized_cash_shortfall"] == .214643
                    and balance["available_cash"] == balance["daily_overshoot"] == 0
                    and balance["blocks"] == ["basket_cash"], "Déficit masqué après relecture")
            check = dict(shortfall=balance["cash_shortfall"])
        else:
            require(case == "T3" and view["closed"] == earlier["closed"]
                    and view["variants"] == earlier["rejected"] and not view["rejected"]
                    and start["held_cash"] == balance["held_cash"] == 0, "Double décision non isolée")
            accepted = cli(old, "ledger", "--journal", original, "--id", earlier["closed"][0])
            net = accepted["entry"]["result"]["net"]
            for cmd, opt, value in (("weekly", "--week", "2025-W10"), ("annual", "--year", "2025")):
                review = cli(current, cmd, opt, value, *args)
                require(review["counts"]["total"] == review["counts"]["closed"] == 1
                        and review["variant_count"] == 1 and not review["variants"][0]["counted"]
                        and review["variants"][0]["classification"] == "favorable"
                        and review["rejection_counts"]["favorable"] == 0
                        and review["currencies"]["EUR"]["net"] == net, "Rejeu compté deux fois")
            check = dict(closed=1, variants=1, rejected=0, net_preserved=True)
        require(snapshot(original) == snapshot(copy) == raw, "Copie du journal modifiée pour "+case)
        results[case] = dict(events=view["events"], unchanged_files=True, **check)
    require(set(results) == {"T1", "T2", "T3"}, "Témoin manquant")
    return results


def upgrade(current, legacy_dir, version, work, new_report):
    old = unpack_legacy(legacy_dir/version, version, work)
    before = json.loads(run(old, "-c", CREATE_LEGACY, version))
    original, trial, restore = (work/k for k in ("original", "trial", "restored"))
    raw = snapshot(original)
    require(before["version"] == "trade-replay/"+version and all(before[k] for k in GROUPS),
            "Ancienne version ou dossiers témoins absents")
    shutil.copytree(original, trial)
    opts = ("--journal", trial, "--expect-head", before["head"])
    read = cli(current, "ledger", *opts)
    # This pinned fixture has one gain and an affordable open line. Derive only
    # the added fields, so any difference in a legacy value still fails the test.
    balance = before["balance"]
    require(balance["realized_loss"] == 0 and balance["daily_overshoot"] == 0
            and balance["committed_risk"] <= balance["daily_remaining"], "Témoin de séance modifié")
    expected = {**balance, "daily_limit": balance["daily_remaining"] - balance["committed_risk"],
                "committed_overshoot": 0, "realized_overshoot": 0, "reserved_overshoot": 0,
                "cash_limit": min(balance["cash_after_reserve"], balance["capital_ceiling"]),
                "locked_count": 0, "locked_loss": 0, "locked_cash": 0, "prior_loss": 0,
                "realized_cash_shortfall": 0}
    n = compare_ledgers({**before, "balance": expected, "variants": [], "unresolved": []}, read)
    require(n == 6, "Six dossiers témoins attendus")
    annual = cli(current, "annual", "--year", "2025", *opts)
    weekly = cli(current, "weekly", "--week", "2025-W10", *opts)
    settled = cli(old, "ledger", "--journal", original, "--id", before["closed"][0])["entry"]["result"]["net"]
    parts = tuple(map(int, version.split(".")))  # Only pinned LEGACY builds reach this point.
    unknown = 0 if parts >= (0, 7, 2) else len(read["rejected"])
    evidence = {}
    if parts >= (0, 7, 4):
        for group in GROUPS:
            for key in before[group]:
                plan = cli(old, "ledger", "--journal", original, "--id", key)["entry"]["plan"]
                evidence[key] = plan["method_evidence"]
                require(("fundable_assumed" in evidence[key]) == (parts >= (0, 7, 5)),
                        "Compteurs de volume inattendus dans la version de départ")
    for view in (annual, weekly):
        require(view["counts"]["total"] == n and all(view["counts"][k] == len(read[k]) for k in GROUPS)
                and view["currencies"]["EUR"]["net"] == settled
                and view["rejection_counts"]["unknown"] == (2 if version == "0.4.0" else 1),
                "Bilan et journal de départ différents")
        require(view["rejection_categories"].get("unknown", 0) == unknown
                and view["counts"]["unresolved"] == view["variant_count"] == 0,
                "Classement des anciens dossiers modifié")
        require(all(row.get("method_evidence") == evidence.get(row["id"]) for group in GROUPS for row in view[group]),
                "Effectifs historiques perdus ou inventés sur un ancien dossier")
        for row in view["rejected"]:
            context = row["decision_context"]
            if unknown:
                require(context["status"] == "legacy_unknown" and context["projection"] is None
                        and row["budget_breach"] is None and not row["booked"],
                        "Contexte d’un ancien refus reconstitué sans preuve")
            else:
                frozen = cli(old, "ledger", "--journal", original, "--id", row["id"])["entry"]["plan"]
                require(context == frozen["decision_context"] and context["status"] == "known"
                        and row["budget_breach"] is False and row["category"] == "voluntary" and not row["booked"],
                        "Contexte de refus figé perdu à la relecture")
    # These four failures must occur before any new event can enter the test ledger.
    stale = work/"DONE.json"
    old_id = before["closed"][0]
    run(current, "replay.py", "check", "--report", stale, "--bars", work/"closed.csv",
        "--through", "2025-03-03T10:20", failure="Version du rapport incompatible")
    args = ("--action", "reject", "--reason", "user_declined", "--journal", trial)
    run(current, "replay.py", "decide", "--report", stale, "--id", old_id, *args,
        failure="Version du rapport incompatible")
    report = json.loads(new_report.read_text(encoding="utf-8"))
    run(current, "replay.py", "decide", "--report", new_report, "--id", old_id, *args,
        failure="un autre rapport")
    changed = work/"modified.json"
    changed.write_text(json.dumps({**report, "symbol": "CHANGED"}), encoding="utf-8")
    run(current, "replay.py", "decide", "--report", changed, "--id", report["id"], *args,
        failure="invalide ou modifié")
    require(snapshot(trial) == raw, "Lecture ou refus ayant modifié la copie")
    command = ("decide", "--report", new_report, "--id", report["id"], *args)
    cli(current, *command)
    run(current, "replay.py", *command, failure="déjà enregistrée")
    after = cli(current, "ledger", *opts)
    require(after["history"][:-1] == before["history"] and after["events"] == before["events"]+1
            and after["balance"] == read["balance"]
            and all(after[k] == before[k]+([report["id"]] if k == "rejected" else []) for k in GROUPS),
            "Ajout non isolé ou doublon")
    # A rollback reopens a separate, unchanged backup. It never downgrades the written copy.
    shutil.copytree(original, restore)
    restored = cli(old, "ledger", "--journal", restore, "--expect-head", before["head"])
    require(compare_ledgers(before, restored) == n and snapshot(original) == snapshot(restore) == raw,
            "Sauvegarde ou retour arrière différent")
    return dict(cases=n, events=before["events"], counts={k: len(read[k]) for k in GROUPS},
                lost=0, duplicates=0, net_preserved=True, invalid_confirmations_blocked=4,
                legacy_unknown_refusals=unknown, evidence_preserved=len(evidence),
                separate_new_decisions=1, restored=True)


def check_extensions(current, single, work):
    """Run the four offline entry points twice and compare every private output byte."""
    scenarios = (
        ("fee-review", "review", ("--as-of", "2026-12-21", "--demo")),
        ("calendar", "calendar", ("--demo",)),
        ("companies", "companies", ("--demo",)),
        ("spot-demo", "spot", ()),
    )
    results = {}
    for cmd, stem, args in scenarios:
        expected = {stem+".json", stem+".html"}
        if cmd == "companies":
            expected.update(f"cards/{i:02}.html" for i in range(1, 11))
        outputs = []
        for root, launcher in ((current, "replay.py"), (single, "scripts/run.py")):
            dest = work/root.name/cmd
            doc = json.loads(run(root, launcher, cmd, *args, "--out", dest))
            files = {f.relative_to(dest).as_posix(): f.read_bytes() for f in dest.rglob("*") if f.is_file()}
            require(set(files) == expected and doc == json.loads(files[stem+".json"])
                    and doc["paper_only"] and doc["synthetic"] and doc["private"], "Sortie privée inattendue")
            outputs.append(files)
            results[cmd] = doc
        require(outputs[0] == outputs[1], "Rapports des extensions différents pour "+cmd)
    review, events, companies, spot = (results[cmd] for cmd, _, _ in scenarios)
    require(len(review["sources"]) == 37 and review["counts"]["affected"] == 1
            and review["replays"][0]["delta_net"] == "-2" and not review["activated"], "Revue incorrecte")
    require(events["status"] == "partial" and events["counts"]["scheduled"] == 1
            and "17:02" not in json.dumps(events), "Publication future dans la démo")
    require(companies["coverage"]["issuers"] == 10 and companies["coverage"]["metrics_available"] == 31
            and not companies["expansion_approved"], "Couverture des fiches incorrecte")
    require(Decimal(spot["target"]["net"]) == Decimal("-1.99")
            and Decimal(spot["target"]["remaining_quantity"]) == Decimal(".09")
            and Decimal(spot["gap"]["net"]) == Decimal("-23.8195"), "Sortie fractionnée incorrecte")
    return dict(identical=True, commands=list(results), files=2*len(results)+len(companies["cards"]))


PRIVATE_PROBES = """card.json report.html weekly.json annual.json bars.json study.json study.html
review.json review.html companies.json companies.html cards/01.html spot.json spot.html calendar.json
calendar.html pilot.json pilot.html failure.json reference.json avec/A.html sans/F.html
paper.sqlite3 paper.sqlite3-wal paper.sqlite3-shm paper.sqlite3-journal studies.sqlite3 studies.sqlite3-wal
studies.sqlite3-shm studies.sqlite3-journal prices.csv prices.csv.gz history.json.gz positions.local.json reuse.local.json
.env .env.local report.json summary.json profiles.json plan.json backup.zip""".split()
# These locations have anchored ignore rules. Probe with names that do not match a global extension.
PRIVATE_ROOTS = """reports/proof.json dist/SHA256SUMS.txt private/input.json raw/history.json
out/result.json run1/result.json journal/checkpoint.json fixtures/data.json""".split()


def git_read(*args, data=None):
    """Read local Git objects only. Never fetch missing objects from a partial clone."""
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=package.ROOT,
                            input=data, capture_output=True, timeout=60, env=env)
    require(result.returncode == 0, "Contrôle Git local impossible. Vérifier la révision et le dépôt.")
    return result.stdout


def check_exclusions():
    probes = {"audit-output/"+name for name in PRIVATE_PROBES} | set(PRIVATE_ROOTS)
    report = git_read("check-ignore", "--no-index", "-v", "--", *sorted(probes), *package.repository_contents())
    rows = [line.partition("\t") for line in report.decode().splitlines()]
    require({path for _, _, path in rows} == probes and all(rule.startswith(".gitignore:") for rule, _, _ in rows),
            "Export privé non couvert par le dépôt ou source masquée par une règle Git")
    return len(probes)


def extract_revision(revision, destination):
    """Read only regular blobs from a closed manifest. Verify every byte before creating files."""
    require(re.fullmatch(r"HEAD|[0-9a-f]{7,64}", revision), "Utiliser HEAD ou un identifiant de commit local")
    commit = git_read("rev-parse", "--verify", revision+"^{commit}").decode("ascii").strip()
    require(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit), "Identifiant Git inattendu")
    expected = package.repository_contents()
    objects = {}
    for entry in git_read("ls-tree", "-r", "-l", "-z", commit).split(b"\0"):
        if not entry:
            continue
        header, _, name = entry.partition(b"\t")
        path = name.decode("utf-8")
        mode, kind, oid, size = header.split()
        require(path in expected and path not in objects and mode in (b"100644", b"100755")
                and kind == b"blob" and size.isdigit() and int(size) <= 2*len(expected[path]),
                "Chemin, type ou taille hors manifeste dans la révision Git")
        objects[path] = (oid, int(size))
    require(objects.keys() == expected.keys(), "Manifeste incomplet dans la révision Git")
    request = b"".join(oid+b"\n" for oid, _ in objects.values())
    stream = io.BytesIO(git_read("cat-file", "--batch", data=request))
    files = {}
    for path, (oid, size) in objects.items():
        require(stream.readline().split() == [oid, b"blob", str(size).encode()], "Objet Git incohérent")
        raw = stream.read(size)
        # Match package.repository_contents()'s UTF-8 universal-newline convention, including Windows checkouts.
        normalized = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        require(stream.read(1) == b"\n" and normalized == expected[path], "Source Git différente du manifeste local")
        files[path] = normalized
    require(not stream.read(1), "Contenu Git supplémentaire")
    destination.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        target = destination/name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(content)
    return commit


def check_revision(revision, archives, destination):
    commit = extract_revision(revision, destination)
    count = check_exclusions()
    twin = destination.parent/"dist"
    run(destination, "tools/package.py", "--out", twin)
    require(snapshot(twin) == snapshot(archives), "Archives reconstruites depuis Git différentes")
    return dict(commit=commit, private_paths=count, manifest_equal=True, identical_rebuild=True)


def check_versions(files, release):
    """Match the public entry points and the skill front matter with the actual launcher."""
    match = re.fullmatch(r"trade-replay/(\d+\.\d+\.\d+)", release)
    require(match, "Version du lanceur inattendue")
    number = match[1]
    for path in ("README.md", "README.fr.md"):
        versions = re.findall(r"(?im)^(?:La )?Version \*\*([^*]+)\*\*", files[path].decode())
        require(versions == [number], "Version absente, ambiguë ou différente dans "+path)
    lines = files[(package.SKILL/"SKILL.md").as_posix()].decode().splitlines()
    require(lines and lines[0] == "---" and "---" in lines[1:], "En-tête SKILL.md absent")
    front = lines[1:lines.index("---", 1)]
    require([line for line in front if re.match(r"\s*name\s*:", line)] == ["name: trade-replay"]
            and len([line for line in front if line.startswith("description: ") and line[13:].strip()]) == 1,
            "Nom ou description du skill incorrect")
    require(front.count("metadata:") == 1
            and [line for line in front if re.match(r"\s*version\s*:", line)] == [f'  version: "{number}"']
            and front[front.index("metadata:")+1:][:1] == [f'  version: "{number}"'],
            "Version absente, ambiguë ou différente dans SKILL.md")
    return number


def check_fict(doc, release):
    """Fixed paper example shared by the pre-trade card and the full replay."""
    require(doc["symbol"] == "FICT" and doc["date"] == "2025-03-03" and doc["version"] == release
            and doc["state"] == "BLOCK" and doc["paper_only"] is True and doc["synthetic"] is True,
            "Cas FICT, version, verdict ou provenance incorrects")
    expected = dict(quantity=5, entry_cost=465.180149, gross_target=8.863636, target_friction=7.546967,
                    target_net=1.31667, stop_net=-13.503238, gap_5_net=-36.132538, guard_price=95.19,
                    risk_budget=35, break_even_limit=103.16, break_even_market=103.19,
                    break_even_win_rate=.911155346, gap_break_even_win_rate=.964841191,
                    target_combined_stress_net=-1.006994)
    plan = doc["sizing"]
    for field, amount in expected.items():
        require(plan[field] == amount, "Cas FICT incohérent pour "+field)
    loss = round(doc["funding"]["held_loss"], 6)
    require(loss == 39.435345 and set(plan["blocks"]) == {"gap_budget", "stress_budget"},
            "Réservation ou blocage FICT incorrect")
    passive = plan["passive"]
    savings = passive["savings"]
    require(passive["capital"] == plan["entry_cost"] and passive["minutes"] == 340
            and passive["currency"] == "EUR" and savings["annual_pct"] == 2
            and savings["as_of"] == doc["date"] and savings["source"] == "SYNTHETIC"
            and savings["net_interest"] == .00601831, "Comparaison passive FICT incorrecte")
    return dict(symbol=doc["symbol"], state=doc["state"], paper_only=doc["paper_only"],
                synthetic=doc["synthetic"], stress_loss=loss, savings_net=savings["net_interest"],
                **{field: plan[field] for field in expected})


def installation_tree(folder):
    """Fingerprint only a clean extract prepared by the release check."""
    files, pending = {}, [folder]
    while pending:
        path = pending.pop()
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400),
                "Lien dans une installation propre")
        if stat.S_ISDIR(info.st_mode):
            files[path.relative_to(folder)] = None
            pending.extend(path.iterdir())
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Fichier lié ou non standard")
            files[path.relative_to(folder)] = path.read_bytes()
    return files


# Exercise the trusted entry points with Python networking disabled, including DNS.
# This is a regression check for our own code, not a sandbox for third-party scripts.
OFFLINE_ENTRY = """
import runpy, sys
def offline(event, args):
    if event.startswith("socket.") or event in {"subprocess.Popen", "os.system"}:
        raise RuntimeError("offline check: forbidden operation")
sys.addaudithook(offline)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def offline_entry(root, launcher, *args):
    return run(root, "-I", "-S", "-c", OFFLINE_ENTRY, launcher, *args)


def skill_prompt(directory):
    """Check our small fixed UI schema, without requiring a YAML package at runtime."""
    lines = (directory/"agents/openai.yaml").read_text(encoding="utf-8").splitlines()
    require(len(lines) == 6 and lines[0] == "interface:" and lines[4:] ==
            ["policy:", "  allow_implicit_invocation: true"], "Interface du skill absente ou ambiguë")
    fields = {}
    for key, line in zip(("display_name", "short_description", "default_prompt"), lines[1:4]):
        prefix = "  " + key + ": "
        require(line.startswith(prefix), "Propriété du skill absente ou ambiguë")
        value = json.loads(line[len(prefix):])
        require(isinstance(value, str) and value.strip() and value.isprintable(), "Texte du skill invalide")
        fields[key] = value
    require(fields["display_name"] == "Trade Replay Lab" and 25 <= len(fields["short_description"]) <= 64
            and fields["default_prompt"].startswith("$trade-replay "), "Nom ou invocation du skill incorrect")
    return fields["default_prompt"]


def check_invocation(root, launcher, expected):
    directory = root if launcher == "scripts/run.py" else root/package.SKILL
    prompt = skill_prompt(directory)
    with tempfile.TemporaryDirectory(prefix="skill test ") as elsewhere:
        # Keep the fixed entry point separate from the prompt, which is always a literal argument.
        script = (directory/"scripts/run.py").resolve()
        result = json.loads(offline_entry(Path(elsewhere), script, "frais", prompt, "--json"))
        require(result == {**expected, "synthetic": False} and not list(Path(elsewhere).iterdir()),
                "L’invocation du skill depuis un autre dossier a échoué")


def check_paper_tools(root, launcher, version):
    """Run the same five economic questions from the installed skill, lab and revision."""
    demos = {}
    for command in ("apports", "robustness", "rythme", "belgian-tax", "choc"):
        data = json.loads(offline_entry(root, launcher, command, "--demo", "--json"))
        require(data.get("state") == "ESTIMATE" and data.get("version") == version
                and data.get("paper_only") is True and data.get("synthetic") is True,
                "Démo hors périmètre " + command)
        demos[command] = data
    flows = demos["apports"]
    require(flows["change"] == 430 and flows["net"] == -70 and flows["twr_pct"] == -12
            and flows["cash"]["closing"] == 1500 and flows["costs"] is None and not flows["forecast"],
            "Un apport a modifié la performance")
    audit = demos["robustness"]
    require(audit["gross"] == 6 and audit["costs"] == 16 and audit["net"] == -10
            and audit["net_without_best"] == -16 and audit["split"]["drawdown_change"] == 12,
            "Test de robustesse non reproduit")
    cadence = demos["rythme"]
    require(cadence["total_budget"] == 1224 and cadence["monthly"]["final_cash"] == 1198
            and cadence["grouped"]["final_cash"] == 1214 and cadence["max_wait_months"] == 2,
            "Calendriers ou trésorerie incohérents")
    shock = demos["choc"]
    require(shock["current"]["net"] == 3995.60 and shock["shocked"]["net"] == 3296
            and shock["liquidation_loss"] == 699.60 and shock["displayed_loss"] == 704
            and shock["limit"]["remaining"] == .40 and shock["zero"]["net"] == 500,
            "Les bases du choc de portefeuille divergent")
    tax = demos["belgian-tax"]
    require(tax["base"]["debit"] == 503.75 and tax["base"]["previous_tick"]["net"] == -.03
            and tax["base"]["break_even_price"] == 50.76 and tax["base"]["at_break_even"]["net"] == .07
            and tax["exits"]["gap"]["net"] == -57.33 and not tax["tax"]["live_verified"],
            "Calcul avec TOB non reproduit")
    return demos


def check_brief_install(root, launcher, version):
    """Run each bundled exercise against the same catalogue without reading a private plan."""
    cases = {}
    for command, name in (("bilan", "defi"), ("brief", "risk"), ("bilan", "comparer"), ("brief", "step")):
        data = json.loads(offline_entry(root, launcher, command, "--demo", name, "--json"))
        require(data.get("version") == version and data.get("state") == "ESTIMATE"
                and data.get("paper_only") is True and data.get("synthetic") is True
                and data["base"]["tariff"]["url"].startswith("https://")
                and not data["base"]["tariff"]["live_verified"], "Exercice du skill non reproductible")
        cases[name] = data
    require(cases["defi"]["exits"]["move"]["net"] == -3 and cases["defi"]["base"]["rise_pct"] == 4
            and cases["risk"]["limits"]["cash"]["entry_shortfall"] == 1
            and cases["risk"]["limits"]["loss"]["exceeded_by"] == {"gap": 14}
            and cases["risk"]["two_outcomes"]["rate"] == .7
            and cases["comparer"]["split"]["unchanged_net"] == -22
            and cases["comparer"]["alternative"]["unchanged_net"] == -10
            and cases["step"]["exits"]["exit"]["net"] == -9.99, "Chiffres du bilan incohérents")
    average = json.loads(offline_entry(root, launcher, "lots", "--demo", "moyenne", "--json"))
    exits = json.loads(offline_entry(root, launcher, "tickets", "--demo", "exits", "--json"))
    require(average["weighted_entry"] == 49.6 and average["paid_per_share"] == 50
            and average["break_even_price"] == 50.2 and average["net"] == -2
            and exits["break_even_price"] == 50.6 and exits["net"] == -1
            and exits["single_sale"]["net"] == 1
            and all(d["version"] == version and d["paper_only"] and d["synthetic"] for d in (average, exits)),
            "Prix moyen ou reventes séparées incohérents")
    series = json.loads(offline_entry(root, launcher, "serie", "--demo", "--json"))
    require(series["count"] == 4 and series["positive_gross"] == 3 and series["positive_net"] == 1
            and series["net"] == -10 and series["max_drawdown"] == 14 and not series["forecast"],
            "Série fictive incohérente")
    company = offline_entry(root, launcher, "companies", "--demo", "--summary", "fr", "--issuer", "PAPER-E")
    journal = offline_entry(root, launcher, "rehearse", "--summary", "en")
    require("PAPER-E" in company and "PAPER-A" not in company and "15 %" in company
            and "non comparable" in company and "REVIEW" in journal and "29.96" in journal,
            "Résumé incomplet")
    return cases, series, company, journal, average, exits, check_paper_tools(root, launcher, version)


def check_fee_install(launchers, version):
    """Run each clean installation without any third-party site packages."""
    require(launchers, "Aucune installation du vérificateur de frais")
    first = None
    for root, launcher, _ in launchers:
        before = installation_tree(root)
        data = json.loads(offline_entry(root, launcher, "frais", "--demo", "--json"))
        require(data.get("version") == version and data.get("state") == "ESTIMATE"
                and data.get("paper_only") is True and data.get("synthetic") is True
                and data.get("scope") == "brokerage_only" and data.get("currency") == "EUR"
                and data.get("quantity") == 10 and data.get("unit_price") == 50
                and data.get("debit") == 502 and data.get("unchanged_net") == -4
                and data.get("zero_value_net") == -502 and data.get("rise_pct") == .8
                and data.get("rise_eur") == 4 and data.get("break_even_price") == 50.40
                and data["previous_tick"]["net"] == -.1 and data["at_break_even"]["net"] == 0
                and data["tariff"]["id"] == "SAXO-BE-BRU-BRONZE"
                and data["tariff"]["effective_from"] == "2025-10-01"
                and data["tariff"]["consulted_on"] == "2026-12-21"
                and data["tariff"]["url"].startswith("https://www.home.saxo/"),
                "Résultat ou source du vérificateur de frais incohérent")
        check_invocation(root, launcher, data)
        lines = [offline_entry(root, launcher, cmd, "--demo") for cmd in ("frais", "fee-check")]
        require(all(len(s.splitlines()) == 1 for s in lines) and "+0,80 %" in lines[0]
                and "−4,00 €" in lines[0] and "+0.80%" in lines[1] and "−€4.00" in lines[1],
                "Verdict court absent ou incomplet")
        statement = json.loads(offline_entry(root, launcher, "frais", "--demo-releve", "--json"))
        require(statement.get("synthetic") is True and statement.get("paper_only") is True
                and statement.get("scope") == "recorded_entry_and_exit_brokerage"
                and statement["statement"]["date"] == "2026-12-21" and statement["statement"]["other_fees"] == 1
                and statement["statement"]["total_charges"] == 3 and statement["tariff"] == data["tariff"]
                and statement["debit"] == 503 and statement["unchanged_credit"] == 498
                and statement["unchanged_net"] == -5 and statement["break_even_price"] == 50.5
                and statement["previous_tick"]["net"] == -.1 and statement["at_break_even"]["net"] == 0,
                "Frais déjà comptabilisés deux fois ou source de sortie non vérifiée")
        # A local, deliberately fictional row in a disposable non-synced directory.
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve()/"fixture 01.csv"
            content = ("date;side;quantity;unit_price;currency;commission;taxes;other_fees;tariff\n"
                       "2025-01-21;BUY;10;50.00;EUR;2.00;0.00;1.00;SAXO-BE-BRU-BRONZE\n").encode()
            path.write_bytes(content)
            local = json.loads(offline_entry(root, launcher, "fee-check", "--statement", path, "--row", "2", "--json"))
            require(path.read_bytes() == content and list(path.parent.iterdir()) == [path]
                    and local["synthetic"] is False and local["statement"]["date"] == "2025-01-21"
                    and local["at_break_even"] == statement["at_break_even"] and local["debit"] == statement["debit"]
                    and str(path.name) not in json.dumps(local), "Lecture privée du CSV incorrecte")
        briefs = check_brief_install(root, launcher, version)
        if first is None:
            first = (data, lines, statement, local, briefs)
        require(first == (data, lines, statement, local, briefs) and before == installation_tree(root),
                "Installations ou contenus différents")
    return dict(copies=len(launchers), no_site_packages=True, python_sockets_blocked=True, languages=["en", "fr"],
                break_even_eur=50.4, unchanged_net_eur=-4, local_csv_checked=True, brief_exercises=4, ticket_exercises=2,
                series_and_short_reports_checked=True, ui_prompt_from_external_cwd=True, paper_tools=4)


def check_examples(launchers, card):
    """Compare only fresh extracts. The terminal exercise must not change any file."""
    require(launchers, "Aucune copie FICT à vérifier")
    reference = {}
    for root, launcher, _ in launchers:
        before = installation_tree(root)
        require(json.loads(run(root, launcher, "example", "--json")) == card, "Fiches FICT différentes")
        for lang in ("en", "fr"):
            args = ("--lang", lang) if lang == "fr" else ()
            text = run(root, launcher, "example", *args)
            expected = reference.setdefault(lang, text)
            require(text.startswith("BLOCK") and ("1,13" if lang == "fr" else "1.13") in text
                    and text == expected, "Exemple FICT différent en "+lang)
        require(before == installation_tree(root), "L’exemple FICT a modifié un dossier ou un fichier")
    return dict(languages=sorted(reference), copies=len(launchers), identical_card=True, unchanged_files=True)


def check_reuse(labs, card, version, outside):
    """Run the lesson as an isolated consumer, using only the two examples and synthetic inputs."""
    outside.mkdir()
    fields = ("gross_target", "target_friction", "target_net", "break_even_limit",
              "stop_net", "gap_5_net", "risk_budget", "blocks")
    expected = {key: card["sizing"][key] for key in fields}
    copies = []
    for lab in labs:
        raw = run(lab, "examples/costs.py")
        require(json.loads(raw) == expected, "Données FICT incompatibles avec la fiche")
        script = outside/"lesson.py"
        shutil.copyfile(lab/"examples/lesson.py", script)
        html = {}
        for lang, budget, value in (("en", "35.00", "1.13"), ("fr", "35,00", "1,13")):
            child = subprocess.run([sys.executable, "-I", "-S", "-B", "lesson.py", "--html", "--lang", lang],
                                   cwd=outside, input=raw.encode(), capture_output=True, timeout=30)
            page = child.stdout.decode("utf-8")
            prompt, _, correction = page.partition("<details>")
            require(child.returncode == 0 and budget+" EUR" in prompt and value+" EUR" not in prompt
                    and value+" EUR" in correction and page.count("<details>") == 4
                    and "BLOCK" in page and "gap_budget + stress_budget" in page, "Leçon FICT incomplète")
            html[lang] = page
        require(set(outside.iterdir()) == {script} and script.read_bytes() == (lab/"examples/lesson.py").read_bytes(),
                "La leçon a écrit dans le dossier isolé")
        fees = json.loads(run(lab, "examples/commission.py"))
        require(fees["version"] == version and fees["live_terms_verified"] is False
                and fees["synthetic"] is True and fees["paper_only"] is True
                and [item["tariff"] for item in fees["schedules"]] == ["SAXO-BE-NASDAQ-BRONZE", "BOLERO-DE"]
                and all(len(item["cases"]) == 3 and all(c["buy"] == c["sell"] == c["expected"]
                                                        for c in item["cases"]) for item in fees["schedules"]),
                "Contrôle des commissions incomplet")
        copies.append((html, fees))
    require(copies and all(item == copies[0] for item in copies), "Exercices différents entre les copies")
    return dict(copies=len(copies), fields=len(fields), languages=sorted(copies[0][0]),
                commission_checks=2*sum(len(item["cases"]) for item in copies[0][1]["schedules"]),
                isolated_consumer=True, independent_use_verified=False)


def rehearse(archives, legacy_dir=None, revision=None):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        clean = work/"install"
        counts = verify_pair(archives.resolve(), clean)
        current, single = clean/LAB, clean/SINGLE
        source = None
        if revision is not None:
            current = work/"revision"/LAB
            source = check_revision(revision, archives, current)
        version = run(current, "replay.py", "--version")
        check_versions(package.contents(), version)
        require(run(single, "scripts/run.py", "--version") == version
                and run(clean/LAB, "replay.py", "--version") == version, "Versions distinctes")
        card = cli(current, "card", "--profile", package.SKILL/"assets/example.json", "--symbol", "FICT",
                   "--entry", "101.50", "--stop", "100.20", "--target", "103.45", "--qty", "5")
        fict = check_fict(card, version)
        outputs = []
        launchers = [(clean/LAB, "replay.py", LAB), (single, "scripts/run.py", SINGLE)]
        if source:
            launchers.append((current, "replay.py", "source"))
        examples = check_examples(launchers, card)
        for root, launcher, name in launchers:
            folder = work/name
            run(root, launcher, "demo", "--out", folder, "--tape")
            files = snapshot(folder)
            require(set(files) == {"report.json", "report.html", "bars.json"}, "Sorties FICT incomplètes")
            outputs.append(files)
        require(all(output == outputs[0] for output in outputs[1:]), "Sorties FICT différentes")
        replay = json.loads(outputs[0]["report.json"])
        require(check_fict(replay, version) == fict and replay["sim"]["n"] == 10000,
                "Fiche initiale et rejeu FICT incompatibles")
        result = dict(version=version, files=counts, identical_rebuild=True, identical_demo=True, fict=fict,
                      examples=examples, fee_install=check_fee_install(launchers, version),
                      reuse=check_reuse([clean/LAB, current] if source else [current], card, version, work/"lesson"),
                      extensions=check_extensions(current, single, work/"extensions"),
                      batch=batch(current, work/"load"), legacy={}, legacy_checked=False)
        if source:
            result["revision"] = source
        if legacy_dir:
            for v in LEGACY:
                result["legacy"][v] = upgrade(current, legacy_dir.resolve(), v, work/v, work/LAB/"report.json")
            result["limit_cases"] = check_limit_cases(current, work/"0.7.5"/LAB, work/"0.7.5")
            result["legacy_checked"] = True
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archives", type=Path, required=True)
    p.add_argument("--legacy-dir", type=Path, help="Local 0.4.0 to 0.11.3 archive folders, no live journals")
    p.add_argument("--revision", help="Local repository only. Compare HEAD or a commit ID to the full manifest")
    arguments = p.parse_args()
    print(json.dumps(rehearse(arguments.archives, arguments.legacy_dir, arguments.revision), ensure_ascii=False, indent=2))
