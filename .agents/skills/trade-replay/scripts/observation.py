"""UTC comparison of a declared local instant with its IANA timezone. Minute precision."""

from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common import Problem, iso, minutes

UTC = timezone.utc


def zone(name):
    if name == "UTC":
        return UTC
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_+/-]{1,90}", name):
        raise Problem("Fuseau IANA invalide")
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError) as err:
        raise Problem("Fuseau IANA inconnu ou indisponible localement") from err


def instant(value, tz):
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise Problem("Heure attendue avec décalage explicite UTC à la minute")
    iso(value[:10])
    minutes(value[11:16])
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        utc = stamp.astimezone(UTC)
        back = utc.astimezone(tz)
    except (ValueError, OverflowError) as err:
        raise Problem("Date locale non représentable") from err
    if back.replace(tzinfo=None) != stamp.replace(tzinfo=None) or stamp.utcoffset() != back.utcoffset():
        raise Problem("Heure inexistante ou décalage incompatible avec le fuseau")
    return utc


def boundary(day, at, tz):
    iso(day)
    minutes(at)
    local = datetime.fromisoformat(day+"T"+at)
    candidates = {local.replace(tzinfo=tz, fold=fold).astimezone(UTC) for fold in (0, 1)}
    valid = [x for x in candidates if x.astimezone(tz).replace(tzinfo=None) == local]
    if len(valid) != 1:
        raise Problem("Heure de marché ambiguë ou inexistante")
    return valid[0]


def stamp(utc, tz=UTC):
    return utc.astimezone(tz).isoformat(timespec="minutes")
