"""Shared file formats and strict parsing. No network or broker access."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
from datetime import date
from pathlib import Path


VERSION = "0.11.0"
RELEASE = "trade-replay/" + VERSION


class Problem(ValueError):
    """Invalid or insufficient input. Never silently fill holes."""


class PrivateDestination(Problem):
    """The requested destination cannot be used for a private calculation."""


def code(value):
    s = str(value).strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_:.&\-]{0,47}", s) or ".." in s:
        raise Problem(f"Identifiant de marché invalide {s[:50]!r}")
    return s


def number(value, field="valeur", *, minimum=None, maximum=1e24):
    if isinstance(value, bool):
        raise Problem(f"{field} attend un nombre")
    try:
        x = float(value)
    except (ValueError, TypeError, OverflowError) as err:
        raise Problem(f"{field} attend un nombre") from err
    if not math.isfinite(x) or abs(x) > maximum or (minimum is not None and x < minimum):
        raise Problem(f"{field} hors limites")
    return x


def integer(value, field, lo=0, hi=1_000_000_000):
    x = number(value, field, minimum=lo, maximum=hi)
    if x != int(x):
        raise Problem(f"{field} attend un entier")
    return int(x)


def iso(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise Problem("Date attendue au format AAAA-MM-JJ")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as err:
        raise Problem("Date inexistante") from err


def minutes(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise Problem(f"Heure locale invalide {value!r}")
    return 60 * int(value[:2]) + int(value[3:])


def clock(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def strictly_json(p, max_bytes=8_000_000, *, parse_float=None):
    def pairs(items):
        data = dict(items)
        if len(data) != len(items):
            raise Problem("Clé JSON dupliquée")
        return data

    def reject(s):
        raise Problem("Nombre JSON non fini")

    p = Path(p)
    if p.stat().st_size > max_bytes:
        raise Problem("Fichier JSON trop volumineux")
    return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs, parse_constant=reject,
                      parse_float=parse_float)


def packed(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(obj):
    return hashlib.sha256(packed(obj).encode()).hexdigest()


def file_digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for buf in iter(lambda: f.read(1024 * 512), b""):
            h.update(buf)
    return h.hexdigest()


SYNC_PREFIXES = ("onedrive", "dropbox", "iclouddrive", "googledrive",
                 "mobiledocuments", "cloudstorage", "com~apple~clouddocs")


def private_destination(path):
    """Reject recognizable shares and sync roots before writing. Unknown sync tools are undetectable."""
    message = ("Destination privée refusée. Choisir un dossier local non synchronisé "
               "ou renoncer à l’export.")

    def check(value):
        if str(value).replace("\\", "/").startswith("//"):
            raise PrivateDestination(message)
        for part in Path(value).parts:
            if re.sub(r"[\s_-]", "", part.casefold()).startswith(SYNC_PREFIXES):
                raise PrivateDestination(message)

    check(path)
    p = Path(path)
    check(p.absolute())
    resolved = p.resolve()
    check(resolved)
    if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
        raise PrivateDestination(message)
    return resolved


def fresh_folder(path):
    """Reserve a distinct directory before any part of a multi-file job, including a fetch."""
    private_destination(path)
    p = Path(path)
    try:
        p.mkdir(mode=0o700, parents=True, exist_ok=False)
    except FileExistsError as err:
        raise Problem("Sortie existante. Choisir un nouveau dossier pour chaque calcul.") from err
    return p


def new_file(path):
    private_destination(path)
    p = Path(path)
    if p.exists() or p.is_symlink() or ":" in p.name:
        raise Problem("Fichier de sortie existant ou réservé. Choisir un nouveau fichier.")
    return p


def write_file(path, data):
    """Never replace a file, even if a concurrent process wins the race after preflight."""
    p = new_file(path)
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    content = data.encode("utf-8") if isinstance(data, str) else data
    try:
        with open(p, mode="xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
            f.write(content)
    except FileExistsError as err:
        raise Problem("Destination déjà utilisée. Choisir un nouveau fichier.") from err


def save(path, obj):
    write_file(path, json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_out(path, fields, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for r in rows:
        writer.writerow({k: safe_cell(r.get(k, "")) for k in fields})
    write_file(path, "\ufeff" + stream.getvalue())


class CSVFormatError(Problem):
    """The record boundaries or column contract are invalid for the entire input."""


def rows(path, fields, *, optional=None):
    opener = gzip.open if str(path).lower().endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        header = data.fieldnames or []
        if not set(fields).issubset(header) or len(set(header)) != len(header):
            raise CSVFormatError("Colonnes attendues " + ", ".join(fields) + " (sans doublons)")
        if optional is not None and set(header) - set(fields) - set(optional):
            raise CSVFormatError("Colonne CSV non prise en charge. Vérifier les champs et les horodatages.")
        for i, row in enumerate(data, 2):
            if None in row or None in row.values():
                raise CSVFormatError(f"Nombre de champs incorrect, ligne {i}")
            yield row


def verify_keys(data, allowed, required=()):
    if not isinstance(data, dict):
        raise Problem("Objet JSON attendu")
    extra = set(data) - set(allowed)
    missing = set(required) - set(data)
    if extra or missing:
        raise Problem(f"Clés absentes {sorted(missing)}, inconnues {sorted(extra)}")


def pretty_counter(values):
    from collections import Counter

    return dict(sorted(Counter(values).items(), key=lambda p: (-p[1], p[0])))
