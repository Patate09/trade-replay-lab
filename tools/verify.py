"""Verify a clean Git revision using bundled examples and local runtimes only."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

import package
import release_check as release
from release_check import require


def clean_head():
    require(not release.git_read("status", "--porcelain=v1", "-z", "--untracked-files=all"),
            "Utiliser un dépôt propre, sans changement local ni fichier non suivi")
    return release.git_read("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()


def check_context(commit, version, env):
    """For a PR the event SHA can be a merge commit. Never substitute the branch tip."""
    if env.get("GITHUB_ACTIONS") != "true":
        return {"runner": "local"}
    require(env.get("GITHUB_SHA") == commit, "Le commit vérifié diffère du commit GitHub Actions")
    ref = env.get("GITHUB_REF", "")
    if ref.startswith("refs/tags/"):
        require(ref == "refs/tags/v"+version, "Étiquette différente de la version")
    run_id = env.get("GITHUB_RUN_ID", "")
    attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    require(re.fullmatch(r"[1-9]\d*", run_id) and re.fullmatch(r"[1-9]\d*", attempt),
            "Identifiant ou tentative GitHub Actions manquants")
    return {"runner": "github-actions", "run_id": run_id, "attempt": int(attempt)}


def run(root, *args):
    env = dict(os.environ, PYTHON=sys.executable, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONNOUSERSITE="1", NO_COLOR="1")
    for key in ("PYTHONPATH", "PYTHONHOME", "NODE_OPTIONS", "NODE_PATH", "FORCE_COLOR"):
        env.pop(key, None)
    result = subprocess.run(args, cwd=root, env=env, encoding="utf-8", capture_output=True, timeout=600)
    if result.returncode:
        # Only the temporary, generated cases are exercised here.
        raise ValueError(f"Échec de {args[-1]} ({result.returncode})\n"
                         + result.stdout[-2400:] + result.stderr[-2400:])
    return result.stdout, result.stderr


def test_counts(python_log, node_tap):
    """Both runners can exit successfully with no tests, or with skipped cases."""
    python = re.search(r"(?m)^Ran ([1-9]\d*) tests? in [^\n]+s\s+OK\s*\Z", python_log)
    require(python, "Suite Python vide, partielle ou en échec")
    counts = {}
    for key in ("tests", "pass", "fail", "cancelled", "skipped", "todo"):
        values = re.findall(r"(?m)^# "+key+r" (\d+)$", node_tap)
        require(len(values) == 1, "Bilan Node incomplet ou ambigu")
        counts[key] = int(values[0])
    require(counts["pass"] == counts["tests"] > 0
            and not any(counts[key] for key in ("fail", "cancelled", "skipped", "todo")),
            "Suite Node vide, partielle ou en échec")
    return {"python": int(python[1]), "node": counts["pass"]}


def suites(source, version):
    python = (sys.executable, "-B", "-s", "-E", "-X", "utf8")
    print("Python + Node", file=sys.stderr, flush=True)
    _, log = run(source, *python, "-m", "unittest", "discover", "-s", "tests")
    tap, _ = run(source, "node", "--test", "--test-reporter=tap", "tests/portable.test.mjs")
    counts = test_counts(log, tap)
    checks = {}
    for i in range(6):
        label = f"P{i}"
        print(label, file=sys.stderr, flush=True)
        args = ["--stress"] if i == 5 else []
        output, _ = run(source, *python, f"tools/check_p{i}.py", *args)
        data = json.loads(output)
        if i < 4:
            require(data["paper_only"] is True and data["synthetic"] is True
                    and data["version"] == version, "Périmètre ou version incorrects pour "+label)
        checks[label] = data
    # The pilot measures software only. Omit variable timings from the summary.
    require(checks["P4"]["human_observations"] == 0, "Exercice non synthétique")
    totals = dict(p0_ticks=checks["P0"]["price_ticks"], p1_checks=checks["P1"]["price_checks"],
                  p2_closed=checks["P2"]["settled"], p3_days=checks["P3"]["days"],
                  p4_checks=checks["P4"]["history"]["checks"], p5_cases=checks["P5"]["stress"]["cases"])
    require(all(type(n) is int and n > 0 for n in totals.values()), "Contrôle P0 à P5 vide")
    return counts, totals


def verify(revision):
    head = clean_head()
    with tempfile.TemporaryDirectory() as tmp:
        source, archives = Path(tmp)/"source", Path(tmp)/"archives"
        commit = release.extract_revision(revision, source)
        require(commit == head, "La révision doit être le commit courant")
        version = release.run(source, "replay.py", "--version")
        number = release.check_versions(package.contents(), version)
        context = check_context(commit, number, os.environ)
        node = run(source, "node", "--version")[0].strip()
        print(f"{commit} · {version} · Python {platform.python_version()} · Node {node}",
              file=sys.stderr, flush=True)
        counts, checks = suites(source, version)
        print("FICT + ZIP + SHA-256", file=sys.stderr, flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            package.build(archives)
        result = release.rehearse(archives, revision=commit)
        require(result["version"] == version and result["revision"]["commit"] == commit
                and clean_head() == commit, "Source modifiée pendant les vérifications")
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(archives.glob("*.zip"))}
        return dict(context=context, commit=commit, version=version, python=platform.python_version(), node=node,
                    zlib=zlib.ZLIB_RUNTIME_VERSION, tests=counts, checks=checks, sha256=hashes, release=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="HEAD or the commit ID at the current tip")
    try:
        proof = verify(parser.parse_args().revision)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(proof, ensure_ascii=False, indent=2))
