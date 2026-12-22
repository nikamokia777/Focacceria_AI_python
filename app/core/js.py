"""Small helpers that copy JavaScript's behaviour, so the Python results match the old app exactly.

JavaScript turns values into numbers and text in its own way (`Number("")` is 0, `Number("1,5")` is NaN,
`String(null)`…). The old code relied on that everywhere; these functions do the same.
"""

import math
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any


def to_num(v: Any) -> float | int | None:
    """JavaScript's Number(v). Returns None where JavaScript gives NaN. Whole numbers come back as int."""
    if v is None:
        return 0
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if math.isnan(v):
            return None
        return int(v) if v.is_integer() and abs(v) < 2**53 else v
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0
        try:
            if re.fullmatch(r"[+-]?0[xX][0-9a-fA-F]+", s):
                return int(s, 16)
            if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?|[+-]?Infinity", s):
                return None
            f = float(s.replace("Infinity", "inf"))
        except ValueError:
            return None
        return to_num(f)
    if isinstance(v, list):
        return to_num(v[0]) if len(v) == 1 else (0 if not v else None)
    return None


def num(v: Any, default: float | int = 0) -> float | int:
    """`Number(v) || default`: NaN and 0 both give the default."""
    n = to_num(v)
    return n if n else default


def finite(v: Any) -> float | int:
    """`Number.isFinite(Number(v)) ? Number(v) : 0`"""
    n = to_num(v)
    if n is None or (isinstance(n, float) and math.isinf(n)):
        return 0
    return n


def clean_number(x: float) -> float | int:
    """A float that is whole goes back as int (JavaScript prints 5, not 5.0)."""
    if isinstance(x, float) and x.is_integer() and abs(x) < 2**53:
        return int(x)
    return x


def js_str(v: Any) -> str:
    """String(v ?? "")"""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        return repr(v)
    if isinstance(v, list):
        return ",".join(js_str(x) for x in v)
    if isinstance(v, dict):
        return "[object Object]"
    return str(v)


def clip(v: Any, max_len: int = 200) -> str:
    """String(v ?? "").trim().slice(0, max)"""
    return js_str(v).strip()[:max_len]


def truthy(v: Any) -> bool:
    """JavaScript's idea of true (empty list and empty dict are true there)."""
    if isinstance(v, list | dict):
        return True
    if isinstance(v, float) and math.isnan(v):
        return False
    return bool(v)


def round2(x: float) -> float | int:
    """Math.round(x * 100) / 100 (JavaScript rounds .5 up, Python's round() does not)."""
    return clean_number(math.floor(x * 100 + 0.5) / 100)


def js_round(x: float) -> int:
    """Math.round: .5 always goes up (towards +infinity)."""
    return math.floor(x + 0.5)


def to_fixed(x: float, digits: int = 2) -> str:
    """Number.prototype.toFixed: rounds the exact stored value, like JavaScript (1.005 → "1.00", 0.125 → "0.13")."""
    from decimal import ROUND_HALF_UP, Decimal

    x = float(x)
    if x != x:
        return "NaN"
    q = Decimal(1).scaleb(-digits)
    return str(Decimal(x).quantize(q, rounding=ROUND_HALF_UP))  # -0.001 → "-0.00", as in JavaScript


def now_iso() -> str:
    """new Date().toISOString() → "2026-12-21T09:15:02.123Z" """
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def iso_of(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(s: Any) -> datetime | None:
    """Date.parse for the ISO strings this app writes. None when it can't be read."""
    if not s:
        return None
    t = str(s).strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            return datetime.fromisoformat(t).replace(tzinfo=UTC)
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def ms(dt: datetime | None = None) -> int:
    """Date.now() / Date.parse() in milliseconds."""
    return int((dt or datetime.now(UTC)).timestamp() * 1000)


def random_id(nbytes: int = 9) -> str:
    return secrets.token_hex(nbytes)


def utc_day(offset_days: int = 0) -> str:
    """new Date(Date.now() + n days).toISOString().slice(0, 10)"""
    return (datetime.now(UTC) + timedelta(days=offset_days)).strftime("%Y-%m-%d")


def locale_key(s) -> tuple:
    """A sort key close to JavaScript's a.localeCompare(b): case is ignored first, then decides."""
    t = js_str(s)
    return (t.casefold(), t)


def locale_cmp(a, b) -> int:
    ka, kb = locale_key(a), locale_key(b)
    return (ka > kb) - (ka < kb)


def rnd(n: float, d: int = 2) -> float | int:
    """Math.round(n * 10 ** d) / 10 ** d"""
    f = 10**d
    return clean_number(math.floor(n * f + 0.5) / f)


def parse_int(s) -> int | None:
    """parseInt(s, 10): the leading digits, None when there are none."""
    m = re.match(r"\s*([+-]?\d+)", js_str(s))
    return int(m.group(1)) if m else None


def parse_float(s) -> float | None:
    """parseFloat(s): the leading number, None (NaN) when there is none."""
    m = re.match(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|[+-]?Infinity)", js_str(s))
    if not m:
        return None
    return clean_number(float(m.group(1).replace("Infinity", "inf")))


def _is_index(k) -> bool:
    return isinstance(k, str) and re.fullmatch(r"0|[1-9][0-9]*", k) is not None and int(k) < 2**32 - 1


def js_keys(d: dict) -> list:
    """The keys of a dict in the order JavaScript walks an object's keys: whole-number keys (such as 9-digit tax IDs)
    first, from small to large, then the other keys in the order they were added. Keeps lists in the same order
    as the old app showed them."""
    return sorted((k for k in d if _is_index(k)), key=int) + [k for k in d if not _is_index(k)]


def js_values(d: dict) -> list:
    return [d[k] for k in js_keys(d)]
