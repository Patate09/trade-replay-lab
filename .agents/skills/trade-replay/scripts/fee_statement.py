"""Read one anonymous purchase from a bounded local CSV. No filenames or raw fields in replies."""
from __future__ import annotations

import csv
import io
import os
import re
import stat
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path, PureWindowsPath

from common import Problem, SYNC_PREFIXES, private_destination
from fee_question import Purchase, QuestionError, checked_day, normalize, number
from pricing import find


FR = "date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif"
EN = "date;side;quantity;unit_price;currency;commission;taxes;other_fees;tariff"
# A fictional extra charge of one euro illustrates the entry debit, never a provider rate.
DEMO = FR + "\n2026-12-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;SAXO-BE-BRU-BRONZE\n"
MAX_BYTES = 128 * 1024
MAX_PURCHASES = 200


@dataclass(frozen=True)
class Recorded:
    day: str
    line: int
    brokerage: Decimal
    taxes: Decimal
    other: Decimal

    @property
    def total(self):
        return self.brokerage + self.taxes + self.other


def guard_file(raw):
    """Check path spelling before any filesystem traversal. Never follow a link to read a statement."""
    if not isinstance(raw, str) or not raw or len(raw) > 1024 or any(ord(c) < 32 for c in raw):
        raise QuestionError("local")
    windows = PureWindowsPath(raw)
    if (raw.replace("\\", "/").startswith("//") or "://" in raw or windows.suffix.lower() != ".csv"
            or ".." in windows.parts or any(":" in p for p in windows.parts if p != windows.anchor)
            or (windows.drive and (os.name != "nt" or not windows.is_absolute()))):
        raise QuestionError("local")
    target = Path(raw).absolute()
    for part in target.parts:
        if re.sub(r"[\s_-]", "", part.casefold()).startswith(SYNC_PREFIXES):
            raise QuestionError("local")
    if os.name == "nt":
        import ctypes
        # Removable, fixed and RAM disks. Refuse mapped drives and unknown device types.
        if ctypes.windll.kernel32.GetDriveTypeW(target.anchor) not in (2, 3, 6):
            raise QuestionError("local")
        if any(re.match(r"(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(?:[ .]|$)", p) for p in target.parts):
            raise QuestionError("local")
    for item in [*reversed(target.parents), target]:
        info = item.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise QuestionError("local")
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
        raise QuestionError("local")
    if private_destination(target) != target:
        raise QuestionError("local")
    return target, info


def read_local(path):
    try:
        file, info = guard_file(path)
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(file, flags), "rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise QuestionError("local")
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) != info.st_size or len(raw) > MAX_BYTES:
            raise QuestionError("local")
    except (OSError, ValueError, RuntimeError):
        raise QuestionError("local") from None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeError:
        raise QuestionError("csv") from None


def charge(text):
    if not re.fullmatch(r"[0-9]{1,9}(?:[.,][0-9]{1,2})?", text):
        raise QuestionError("csv")
    return Decimal(text.replace(",", "."))


def parse_item(fields, line):
    if len(fields) != 9 or any(not s or s != s.strip() or len(s) > 64 for s in fields):
        raise QuestionError("csv")
    day, side, qty, price, currency, fee, taxes, extra, code = fields
    if side.upper() not in ("ACHAT", "BUY"):
        raise QuestionError("buy")
    if currency.upper() != "EUR":
        raise QuestionError("currency")
    if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+", code):
        raise QuestionError("unknown")
    observed = Recorded(checked_day(day), line, charge(fee), charge(taxes), charge(extra))
    try:
        count = number(qty, quantity=True)
        quote = number(price)
    except QuestionError:
        raise QuestionError("csv") from None
    return count, quote, code.upper(), observed


def parse_statement(text, line=None, day=None, *, example=False):
    """No aggregation. Physical row numbers include the header, so the first purchase is row two."""
    if not text or len(text) > MAX_BYTES or any(ord(c) < 32 and c not in "\r\n" for c in text):
        raise QuestionError("csv")
    physical = text.splitlines()
    if not 2 <= len(physical) <= MAX_PURCHASES + 1 or any(not s or len(s) > 1024 for s in physical):
        raise QuestionError("csv")
    if line is None and len(physical) > 2:
        raise QuestionError("line")
    if line is not None and (not re.fullmatch(r"[1-9][0-9]{0,2}", line) or not 2 <= int(line) <= len(physical)):
        raise QuestionError("line")
    number_wanted = int(line or 2)
    delim = ";" if ";" in physical[0] else ","
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, strict=True)
        labels = [normalize(field).replace(" ", "_") for field in next(reader)]
        if labels not in (FR.split(";"), EN.split(";")):
            raise QuestionError("csv")
        selected = None
        today = date.today().isoformat()
        for index, fields in enumerate(reader, 2):
            if reader.line_num != index:
                raise QuestionError("csv")
            count, quote, code, observed = parse_item(fields, index)
            if not example and observed.day > today:
                raise QuestionError("when")
            # An unselected tariff column must not become a free-text field.
            try:
                row, ref = find("equity", code)
            except Problem:
                raise QuestionError("unknown") from None
            if row["quote"] != "EUR":
                raise QuestionError("currency")
            if index == number_wanted:
                selected = count, quote, code, observed, ref
    except (csv.Error, StopIteration):
        raise QuestionError("csv") from None
    if selected is None:
        raise QuestionError("line")
    qty, price, code, observed, ref = selected
    consulted = checked_day(ref.get("consulted_on"))
    # Do not backdate the hypothetical resale schedule onto a historical receipt.
    as_of = checked_day(day) if day is not None else max(observed.day, consulted)
    if as_of < observed.day:
        raise QuestionError("when")
    return Purchase(qty, price, code, as_of), observed


def request_statement(args):
    if args.question is not None and args.statement is not None:
        raise QuestionError("statement_args")
    if args.question is not None or args.tariff is not None or args.demo:
        raise QuestionError("conflict")
    if args.demo_statement:
        if args.statement is not None or args.line is not None or args.date is not None:
            raise QuestionError("conflict")
        return parse_statement(DEMO, example=True)
    if args.statement is None:
        raise QuestionError("line")
    return parse_statement(read_local(args.statement), args.line, args.date)
