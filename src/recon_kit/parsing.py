"""Amount, date and currency parsing for messy bank/invoice exports."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

ISO_CODES = {
    "USD", "EUR", "GBP", "CHF", "CNY", "RMB", "JPY", "KZT", "RUB", "UAH", "TRY", "AED", "CAD", "AUD",
    "NZD", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON", "INR", "BRL", "MXN", "ZAR", "SGD", "HKD",
    "KRW", "THB", "IDR", "MYR", "UZS", "KGS", "GEL", "AMD", "AZN", "BYN",
}
SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "₸": "KZT", "₽": "RUB", "₴": "UAH", "₺": "TRY", "₹": "INR", "₩": "KRW"}
_CODE_RE = re.compile(r"(?<![A-Za-z])([A-Za-z]{3})(?![A-Za-z])")
_NUM_RE = re.compile(r"[-+(]?\s*\d[\d\s.,'\u00a0\u202f]*\d[)]?|[-+(]?\s*\d[)]?")


def detect_currency(text: str) -> str:
    """Return an ISO code found in `text` (code first, then symbol), or ''."""
    for m in _CODE_RE.finditer(text or ""):
        code = m.group(1).upper()
        if code in ISO_CODES:
            return "CNY" if code == "RMB" else code
    for sym, code in SYMBOLS.items():
        if sym in (text or ""):
            return code
    return ""


def normalize_currency(text: str, default: str = "") -> str:
    return detect_currency(text) or (default or "").upper()


def parse_amount(raw, decimal: str | None = None) -> Decimal | None:
    """Parse '1,234.56', '1.234,56', '1 234,56', '(12.00)', '12.50-', 'USD 5'.

    `decimal` forces '.' or ',' as the decimal mark. Without it, a lone
    separator followed by exactly three digits is read as thousands for ','
    and as a decimal point for '.', and the choice is the only guess made.
    Returns None if no number is found.
    """
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, (int, float)):
        return Decimal(str(raw))
    s = str(raw).strip()
    if not s:
        return None
    m = _NUM_RE.search(s)
    if not m:
        return None
    token = m.group(0)
    before = s[: m.start()].rstrip()
    after = s[m.end():].lstrip()
    negative = (
        "-" in token
        or "(" in token
        or before.endswith(("-", "\u2212"))
        or after.startswith(("-", "\u2212"))
        or (s.startswith("(") and s.endswith(")"))
    )
    digits = re.sub(r"[^\d.,]", "", token)
    if not digits:
        return None
    if decimal in (".", ","):
        thousands = "," if decimal == "." else "."
        digits = digits.replace(thousands, "").replace(decimal, ".")
    else:
        digits = _guess_decimal(digits)
    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None
    return -value if negative else value


def _guess_decimal(d: str) -> str:
    has_dot, has_comma = "." in d, "," in d
    if has_dot and has_comma:
        if d.rfind(".") > d.rfind(","):
            return d.replace(",", "")
        return d.replace(".", "").replace(",", ".")
    sep = "." if has_dot else "," if has_comma else ""
    if not sep:
        return d
    if d.count(sep) > 1:
        return d.replace(sep, "")
    head, tail = d.split(sep)
    if sep == "," and len(tail) == 3 and 1 <= len(head) <= 3:
        return head + tail
    return f"{head}.{tail}"


_DATE_FORMATS_DAY = ["%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y", "%d/%m/%y", "%d-%m-%y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y"]
_DATE_FORMATS_MONTH = ["%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%m-%d-%y"]
_DATE_FORMATS_ISO = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%b %d, %Y", "%B %d, %Y"]
DATE_IN_TEXT = r"\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{1,2} [A-Za-z]{3,9} \d{4}"


def parse_date(raw, dayfirst: bool = True) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    s = str(raw).strip()
    s = re.split(r"[T ]\d{1,2}:\d{2}", s)[0].strip()
    if not s:
        return None
    day_f, month_f = _DATE_FORMATS_DAY, _DATE_FORMATS_MONTH
    order = _DATE_FORMATS_ISO + (day_f + month_f if dayfirst else month_f + day_f)
    for fmt in order:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def detect_dayfirst(samples: list[str]) -> bool:
    """True unless the data proves month-first (a second field above 12)."""
    first_big = second_big = False
    for s in samples:
        m = re.match(r"\s*(\d{1,2})[./-](\d{1,2})[./-]\d{2,4}", str(s))
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        first_big |= a > 12
        second_big |= b > 12
    if second_big and not first_big:
        return False
    return True


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))
