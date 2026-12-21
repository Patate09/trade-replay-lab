"""Build reproducible source and single-skill archives from a closed list of text files."""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SKILL = Path(".agents/skills/trade-replay")
TOP = """.gitignore CONTRIBUTING.md LICENSE README.fr.md README.md SECURITY.md
docs/install.md docs/validation.md pyproject.toml replay.py tests/base.py tests/portable.test.mjs
tests/test_flows.py tests/test_pricing.py tests/test_replay.py tests/test_sources.py
tools/evaluate.py tools/load_test.py tools/package.py .github/ISSUE_TEMPLATE/fee-schedule.md
.github/ISSUE_TEMPLATE/unexpected-result.md""".split()
FILES = """LICENSE SKILL.md agents/openai.yaml assets/example.json assets/fee-book.json assets/price-check.json
references/COVERAGE.md references/EVIDENCE.md references/FEES.md references/FORMATS.md
references/LICENSE-UPSTREAM.txt references/METHOD.md references/ORIGIN.md""".split()
MODULES = """batch common documents economics engine evidence market openings paper pricing reference report
run sample scanner simulation sources tape universe""".split()
FILES += ["scripts/" + name + ".py" for name in MODULES] + ["scripts/replay.d.mts", "scripts/replay.mjs"]


def contents():
    output = {}
    for rel in [*(Path(x) for x in TOP), *(SKILL / x for x in FILES)]:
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
    with ZipFile(path, "w") as z:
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
    out.mkdir(exist_ok=True, parents=True)
    skill = {k: (data[(SKILL / k).as_posix()]) for k in FILES}
    files = [archive(out, "trade-replay", skill), archive(out, "trade-replay-lab", data)]
    manifest = "".join(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n" for f in files)
    (out / "SHA256SUMS.txt").write_text(manifest, encoding="utf-8")
    print(manifest, end="")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    build(cli.parse_args().out)
