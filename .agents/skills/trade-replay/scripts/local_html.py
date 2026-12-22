"""Shared script-free layout for local research notes. Escape every data field at the boundary."""

from decimal import Decimal
from html import escape

from common import RELEASE, fresh_folder, save, write_file


def clean(value):
    return "indisponible" if value is None else escape(str(value))


def timestamp(value):
    """Localise an already validated ISO minute, keeping the offset explicit."""
    if not value:
        return None
    offset = value[16:].replace("Z", "+00:00").replace("-", "−")
    return f"{value[8:10]}/{value[5:7]}/{value[:4]} · {value[11:16]} UTC{offset}"


def fr(value, places=0):
    """Keep the original precision, with optional trailing zeros and French separators."""
    if value is None:
        return None
    amount = Decimal(str(value))
    integer, _, tail = format(amount, ",f").partition(".")
    tail = tail.rstrip("0").ljust(places, "0")
    return integer.replace(",", " ").replace("-", "−") + ((","+tail) if tail else "")


def table(headers, rows, *, first_links=False):
    """The first cell may contain an internal link constructed by the caller."""
    body = []
    for row in rows:
        cells = []
        for i, (head, value) in enumerate(zip(headers, row, strict=True)):
            text = value if first_links and i == 0 else clean(value)
            cells.append(f'<td data-label="{clean(head)}">{text}</td>')
        body.append("<tr>"+"".join(cells)+"</tr>")
    if not body:
        return "<p>Aucune ligne à afficher.</p>"
    labels = "".join(f'<th scope="col">{clean(k)}</th>' for k in headers)
    return f"<table><thead><tr>{labels}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def panel(title, body):
    return f"<section><h2>{clean(title)}</h2>{body}</section>"


def page(title, category, intro, contents):
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'">
<title>{clean(title)} · Trade Replay Lab</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;color:#153245;background:#edf2f3;font:16px/1.5 system-ui}}
main{{margin:0 auto;padding:24px;max-width:1120px;overflow-wrap:anywhere}}
header,section,footer{{padding:22px 26px;background:white;margin:0 0 16px;border-radius:8px}}
header{{background:#10364c;color:white;border-left:7px solid #45c2b1}}header p{{max-width:86ch}}
h1{{font-size:clamp(23px,3vw,32px);line-height:1.16;margin:9px 0}}h2{{margin:0 0 9px;font-size:20px}}
h3{{font-size:16px;margin:12px 0 4px}}p{{margin:7px 0}}small{{font-size:13px}}header small{{font-weight:700}}
a{{color:#04665f;font-weight:650;text-underline-offset:3px}}a:focus-visible{{outline:3px solid #a34a00}}
table{{width:100%;border-collapse:collapse;font:14px/1.45 system-ui;font-variant-numeric:tabular-nums}}
th,td{{padding:9px 8px;vertical-align:top;text-align:left;border-bottom:1px solid #d5e0e5}}
th{{background:#dfeeed;color:#10364c}}td:first-child{{font-weight:620}}tr:nth-child(even){{background:#f5f8fa}}
summary{{cursor:pointer;color:#115e60;font-weight:650}}details{{margin:10px 0}}
.note{{padding:12px 16px;border-left:4px solid #a85a12;background:#fff2db;color:#633608}}
footer{{border-left:4px solid #147d78}}li{{margin:6px 0}}
@media(max-width:900px){{main{{padding:10px}}header,section,footer{{padding:15px}}
table,tbody,tr,td{{display:block}}thead{{display:none}}tr{{margin:12px 0}}td{{padding:6px 8px}}
td:first-child{{background:#e3efef}}td::before{{content:attr(data-label);font-weight:650;display:block;
color:#405c6a;font-size:12px}}}}
@media print{{main{{padding:0}}body{{background:white;color:black}}header{{background:white;color:black}}
h2,h3{{break-after:avoid}}tr,p{{break-inside:avoid}}}}
</style></head><body><main><header><small>TRADE REPLAY LAB · PAPIER · {clean(category)}</small>
<h1>{clean(title)}</h1><p>{clean(intro)}</p></header>{contents}
<footer><small>{clean(RELEASE)} · Document local privé. Aucune transmission, aucun ordre, aucune recommandation.</small>
</footer></main></body></html>"""


def output(data, out, stem, render):
    if out:
        folder = fresh_folder(out)
        save(folder/(stem+".json"), data)
        write_file(folder/(stem+".html"), render(data))
    return data
