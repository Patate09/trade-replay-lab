"""Reproduce the two offline workshops with local fee data and pinned CSP hashes."""

import argparse
import hashlib
import json
import re

from build_demo import ROOT, csp_hash, data, license_notice, load
from common import VERSION
from paper_audit import DEMO, calculate_audit
from paper_flows import CURRENCIES
from paper_shock import DEMO as SHOCK


MARK = "<!-- Built by tools/build_lab.py from reviewed offline sources. -->"
PAGES = {"fr": "lab.html", "en": "lab-en.html"}


def config():
    result = calculate_audit(DEMO)
    return dict(**data(), currencies=sorted(CURRENCIES),
                holdings=[[str(p["quantity"]), p["current"], p["shocked"]] for p in SHOCK["positions"]],
                audit=[[str(r["gross"]), str(r["costs"])] for r in result["rows"]])


def render(lang):
    if lang not in PAGES:
        raise ValueError("Unknown language")
    template = re.sub(r"\[\[([^\[\]|\n]+)\|\|([^\[\]|\n]+)\]\]",
                      lambda m: m[1 if lang == "fr" else 2], load("lab.html"))
    if "[[" in template or "]]" in template:
        raise ValueError("Malformed language pair")
    catalog = json.dumps(config(), sort_keys=True, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    controller = load("lab.js")
    if controller.count("/*DATA*/null") != 1:
        raise ValueError("Expected one embedded data tag")
    scripts = [load(name) for name in ("fees.js", "charges.js", "insights.js", "recovery.js")]
    scripts.append(controller.replace("/*DATA*/null", catalog))
    scripts.append(load("navigation.js"))
    script = "\n" + "\n\n".join(scripts) + "\n"
    style = "\n" + load("layout.css") + "\n\n" + load("lab.css") + "\n"
    if "</script" in script.lower() or "</style" in style.lower():
        raise ValueError("Unexpected content in embedded resources")
    values = {"MARK": MARK + "\n" + license_notice(), "LANG": lang, "VERSION": VERSION, "SCRIPT": script, "STYLE": style,
              "JS_HASH": csp_hash(script), "CSS_HASH": csp_hash(style)}
    for key, value in values.items():
        marker = "@@" + key + "@@"
        if template.count(marker) != 1:
            raise ValueError("Missing or repeated template marker " + marker)
        template = template.replace(marker, value)
    if "@@" in template:
        raise ValueError("Unknown marker")
    return template + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Update the two generated lab pages")
    args = parser.parse_args()
    pages = {ROOT / "docs" / name: render(lang) for lang, name in PAGES.items()}
    for path in pages:
        if path.resolve() != path or path.is_symlink() or (path.exists() and path.stat().st_nlink != 1):
            parser.error("Refusing to use a linked destination")
        if args.write and path.exists() and MARK not in path.read_text(encoding="utf-8").splitlines()[:3]:
            parser.error("Unrecognized page")
    for path, html in pages.items():
        if args.write:
            path.write_text(html, encoding="utf-8", newline="\n")
        if not path.is_file() or path.read_text(encoding="utf-8") != html:
            parser.error("Out of date. Review inputs then run tools/build_lab.py --write")
        print(hashlib.sha256(html.encode()).hexdigest(), str(path.relative_to(ROOT).as_posix()), "(UTF-8 LF)")


if __name__ == "__main__":
    main()
