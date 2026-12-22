"""Build reproducible source and single-skill archives from a closed list of text files."""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(".agents/skills/trade-replay")
TOP = """.gitignore CONTRIBUTING.md LICENSE README.fr.md README.md SECURITY.md JOURNAL.md A_VALIDER.md
docs/.nojekyll docs/index.html docs/classroom.md docs/fict.md docs/install.md docs/public.md docs/releve.md docs/reuse.md docs/validation.md docs/verification.md examples/costs.py examples/costs.mjs
examples/commission.py examples/lesson.py
web/lab.html web/lab.css web/lab.js tools/build_lab.py docs/lab.html docs/lab-en.html tests/test_lab_page.py tests/test_lab_trade_states.py tests/test_web_readability.py tests/test_report_readability.py
web/charges.js web/insights.js tests/test_charges_web.py tests/test_insights_web.py tests/test_shock_web.py
web/layout.css web/navigation.js web/recovery.js web/template.html web/style.css web/fees.js web/page.js tools/build_demo.py
tests/test_paper_shock.py tests/test_paper_audit.py tests/test_paper_cadence.py tests/test_classroom.py tests/test_belgian_tob.py tests/test_paper_flows.py tests/test_tickets.py tests/test_ticket_oracle.py tests/test_short_reports.py tests/test_paper_series.py tests/test_brief.py tests/test_brief_oracle.py tests/test_passive_days.py tests/test_fee_web.py tests/test_fee_page.py tests/test_statement_recovery.py tests/test_fee_statement.py
pyproject.toml replay.py tests/base.py tests/portable.test.mjs tests/test_first_minute.py tests/test_reuse.py tests/test_fee_question.py tests/test_fee_threshold.py tests/test_fee_receipt.py
tests/dialogues.json tests/test_flows.py tests/test_p0.py tests/test_p1.py tests/test_p2.py tests/test_p3.py tests/test_p4.py tests/test_p5.py tests/test_pricing.py tests/test_protections.py tests/test_replay.py tests/test_sources.py
tests/test_lot1.py tests/test_lot2.py tests/test_lot3.py tests/test_lot4.py tests/test_lot5.py tests/test_priority1.py tests/test_verification.py
tools/check_p0.py tools/check_p1.py tools/check_p2.py tools/check_p3.py tools/check_p4.py tools/check_p5.py tools/evaluate.py
tools/load_test.py tools/package.py tools/release_check.py tools/verify.py""".split()
# Git-only paths are required for --revision and forbidden in both distributions.
REPOSITORY_ONLY = """.github/ISSUE_TEMPLATE/fee-schedule.md .github/ISSUE_TEMPLATE/unexpected-result.md
.github/ISSUE_TEMPLATE/offline-exercise.md
.github/pull_request_template.md .github/workflows/offline.yml""".split()
FILES = """LICENSE SKILL.md agents/openai.yaml assets/example.json assets/fee-book.json assets/price-check.json
references/SAFETY.md references/SHOCK.md references/AUDIT.md references/CADENCE.md references/TOB.md references/FLOWS.md references/BRIEF.md references/PAPER.md references/COVERAGE.md references/EVIDENCE.md references/EXTENSIONS.md references/FEES.md references/FORMATS.md references/JOURNAL.md references/REVIEW.md
references/LICENSE-UPSTREAM.txt references/METHOD.md references/ORIGIN.md references/VALIDATION.md references/WORKFLOWS.md""".split()
MODULES = """agenda basis basket batch card coach common companies company_accounts company_html company_sample
documents economics engine evidence funding journal market observation openings paper pricing reconcile reference report
fee_trials financing first_look history_check lessons local_html maintenance pilot pilot_html protocol review review_html review_passive review_sample run sample scanner sessions simulation sources study study_html tape tracking universe validation""".split()
MODULES += ["paper_audit", "paper_shock"]
MODULES += ["paper_cadence"]
MODULES += ["belgian_tob"]
MODULES += ["trade_brief", "brief_view", "passive_days", "short_reports", "paper_flows", "paper_series", "paper_tickets"]
MODULES += ["spot_cash", "spot_demo", "fee_question", "before_buy", "fee_receipt", "fee_statement"]
FILES += ["scripts/" + name + ".py" for name in MODULES] + ["scripts/replay.d.mts", "scripts/replay.mjs"]


def contents():
    """The lab archive contains exactly these sources, even outside a Git checkout."""
    return _contents([*(Path(x) for x in TOP), *(SKILL / x for x in FILES)])


def repository_contents():
    """The complete revision also has an explicit, disjoint list of maintenance files."""
    return _contents([*(Path(x) for x in TOP + REPOSITORY_ONLY), *(SKILL / x for x in FILES)])


def _contents(paths):
    output = {}
    seen = set()
    for rel in paths:
        key = rel.as_posix().casefold()
        if rel.is_absolute() or rel.drive or ".." in rel.parts or key in seen:
            raise ValueError(f"Unsafe or duplicate manifest entry {rel}")
        seen.add(key)
        path = ROOT / rel
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Missing, linked or unexpected source {rel}")
        text = path.read_text(encoding="utf-8")
        if "\0" in text or re.search(
            r"-----BEGIN (?:\w+ )?PRIVATE KEY|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{32,}", text
        ):
            raise ValueError(f"Review potentially sensitive material in {rel}")
        output[rel.as_posix()] = text.encode()
    for path, data in output.items():
        if not path.endswith(".md"):
            continue
        for link in re.findall(r"\]\(([^)]+)\)", data.decode()):
            name = link.split("#")[0]
            if not name or name.startswith("https://"):
                continue
            target = (ROOT / path).parent.joinpath(name).resolve().relative_to(ROOT)
            if target.as_posix() not in output:
                raise ValueError(f"Broken relative link in {path} to {target}")
    return output


def archive(out, stem, files):
    path = out / (stem + ".zip")
    with ZipFile(path, "x") as z:
        for name, value in sorted(files.items()):
            info = ZipInfo(f"{stem}/{name}", (2026, 12, 21, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, value, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as z:
        if (
            z.testzip()
            or len(z.namelist()) != len(files)
            or any(z.read(f"{stem}/{name}") != value for name, value in files.items())
        ):
            raise ValueError("Archive verification failed")
    return path


def build(out):
    data = contents()
    out.mkdir(mode=0o700, exist_ok=False, parents=True)
    skill = {k: (data[(SKILL / k).as_posix()]) for k in FILES}
    files = [archive(out, "trade-replay", skill), archive(out, "trade-replay-lab", data)]
    manifest = "".join(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n" for f in files)
    with (out / "SHA256SUMS.txt").open("x", encoding="utf-8", newline="\n") as f:
        f.write(manifest)
    print(manifest, end="")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    build(cli.parse_args().out)
