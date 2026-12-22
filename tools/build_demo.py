"""Reproduce the offline, single-file GitHub Pages demo from reviewed local inputs."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUTPUT = ROOT / "docs" / "index.html"
MARK = "<!-- Built by tools/build_demo.py from web/ and the dated fee book. -->"
sys.path.insert(0, str(ROOT / ".agents/skills/trade-replay/scripts"))

from before_buy import calculate
from common import RELEASE
from fee_question import EXAMPLE, Purchase, read_question, resolve
from pricing import catalogue


def data():
    """Only EUR terms in the two reviewed source families can enter the demo."""
    book = catalogue()
    rows, sources = [], {}
    for row in book["equity"]:
        key = row["source"]
        if row["quote"] != "EUR" or key not in {"SAXO-BE", "BOLERO"}:
            continue
        _, terms = resolve(Purchase(10, Decimal("50.00"), row["id"], None))
        if set(row["fee"]) - {"commission_bps", "minimum_quote", "brackets"}:
            raise ValueError("Unexpected commission fields")
        sources[key] = {k: terms[k] for k in (
            "provider", "url", "edition", "dated", "effective_from", "effective_until", "consulted_on", "review_due"
        )}
        rows.append({k: row[k] for k in ("id", "market", "source", "tier", "fee", "quote")})
    example = calculate(read_question(EXAMPLE["fr"]))
    if (len(rows) != 49 or example["tariff"]["id"] not in {r["id"] for r in rows}
            or (example["unchanged_net"], example["break_even_price"], example["rise_pct"]) != (-4, 50.4, .8)):
        raise ValueError("Check catalogue, demo and reference amounts before rebuilding")
    return dict(version=RELEASE, rows=rows, sources=sources, example=example["tariff"]["id"])


def load(name):
    file = WEB / name
    if file.resolve() != file:
        raise ValueError("Linked web input")
    return file.read_text(encoding="utf-8").strip()


def license_notice():
    """Standalone HTML copies must keep the original project attribution."""
    path = ROOT / "LICENSE"
    if path.resolve() != path:
        raise ValueError("Linked license")
    text = path.read_text(encoding="utf-8").strip()
    if not text.startswith("MIT License\n") or any(tag in text for tag in ("--", "<", ">")):
        raise ValueError("Review license before embedding in HTML")
    return "<!--\n" + text + "\n-->"


def csp_hash(text):
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def render():
    template = load("template.html")
    catalog = json.dumps(data(), sort_keys=True, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    scripts = [load("fees.js"), load("recovery.js"), load("page.js").replace("/*DATA*/null", catalog),
               load("navigation.js")]
    script = "\n" + "\n\n".join(scripts) + "\n"
    style = "\n" + load("layout.css") + "\n\n" + load("style.css") + "\n"
    if "</script" in script.lower() or "</style" in style.lower() or catalog not in script:
        raise ValueError("Unexpected content in embedded resources")
    values = {"@@MARK@@": MARK + "\n" + license_notice(), "@@SCRIPT@@": script, "@@STYLE@@": style,
              "@@JS_HASH@@": csp_hash(script), "@@CSS_HASH@@": csp_hash(style)}
    for key, value in values.items():
        if template.count(key) != 1:
            raise ValueError("Missing or repeated template marker " + key)
        template = template.replace(key, value)
    return template + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update the generated docs/index.html")
    args = parser.parse_args()
    html = render()
    if OUTPUT.resolve() != OUTPUT or OUTPUT.is_symlink() or (OUTPUT.exists() and OUTPUT.stat().st_nlink != 1):
        parser.error("Refusing to use a linked destination")
    if args.write:
        if OUTPUT.exists() and MARK not in OUTPUT.read_text(encoding="utf-8").splitlines()[:3]:
            parser.error("Refusing to replace unrecognized HTML")
        OUTPUT.write_text(html, encoding="utf-8", newline="\n")
    if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != html:
        parser.error("Out of date. Review inputs then run tools/build_demo.py --write")
    print(hashlib.sha256(html.encode("utf-8")).hexdigest(), " docs/index.html (UTF-8 LF)")


if __name__ == "__main__":
    main()
