"""CSV readers for bank exports and invoice lists (auto-detected columns)."""

from __future__ import annotations

import csv
import io
import re
from decimal import Decimal
from pathlib import Path

from .models import Invoice, ReadResult, Txn
from .parsing import detect_currency, detect_dayfirst, normalize_currency, parse_amount, parse_date

BANK_ALIASES = {
    "date": ["date", "booking date", "transaction date", "posting date", "posted date", "value date", "completed date", "дата", "дата операции", "buchungstag", "buchungsdatum", "valuta", "datum", "tarih", "işlem tarihi", "日期", "交易日期", "记账日期"],
    "description": ["description", "details", "narrative", "memo", "payee", "counterparty", "purpose", "transaction description", "payment details", "назначение платежа", "описание", "комментарий", "verwendungszweck", "buchungstext", "beschreibung", "açıklama", "açiklama", "aciklama", "摘要", "交易摘要", "备注", "附言"],
    "reference": ["reference", "payment reference", "ref", "remittance information", "remittance", "номер документа", "referenz", "referans", "dekont no", "参考号", "流水号"],
    "amount": ["amount", "sum", "value", "transaction amount", "сумма", "betrag", "umsatz", "tutar", "işlem tutarı", "金额", "交易金额"],
    "debit": ["debit", "withdrawal", "withdrawals", "paid out", "money out", "outgoing", "дебет", "расход", "soll", "lastschrift", "borç", "borc", "支出", "借方金额", "借方"],
    "credit": ["credit", "deposit", "deposits", "paid in", "money in", "incoming", "кредит", "приход", "haben", "gutschrift", "alacak", "收入", "贷方金额", "贷方"],
    "currency": ["currency", "ccy", "cur", "валюта", "währung", "waehrung", "para birimi", "döviz", "币种", "货币"],
    "id": ["transaction id", "txn id", "id", "transaction number", "number"],
}
INVOICE_ALIASES = {
    "number": ["invoice number", "invoice no", "invoice no.", "invoice #", "invoice", "number", "no", "no.", "inv", "inv no", "document number", "№", "номер"],
    "date": ["invoice date", "date", "issued", "issue date", "дата"],
    "due": ["due date", "due", "payment due", "срок оплаты"],
    "party": ["customer", "client", "party", "buyer", "bill to", "name", "company", "контрагент", "клиент"],
    "amount": ["total", "amount", "amount due", "gross", "invoice total", "grand total", "balance", "сумма"],
    "currency": ["currency", "ccy", "cur", "валюта"],
}


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _norm(h: str) -> str:
    # str.lower() turns Turkish dotted capital I into "i" + U+0307; drop the combining dot
    return re.sub(r"\s+", " ", (h or "").strip().lower().replace("\u0307", ""))


def _rows(text: str) -> list[list[str]]:
    sample = text[:4096]
    try:
        delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delim = max(",;\t|", key=lambda d: sample.count(d))
    return [r for r in csv.reader(io.StringIO(text), delimiter=delim)]


def _with_overrides(aliases: dict[str, list[str]], override: dict[str, str]) -> dict[str, list[str]]:
    out = {k: list(v) for k, v in aliases.items()}
    for field, name in override.items():
        out.setdefault(field, []).insert(0, _norm(name))
    return out


def _find_header(rows: list[list[str]], aliases: dict[str, list[str]], need: set[str]) -> int:
    best, best_score = -1, 0
    for i, row in enumerate(rows[:30]):
        cells = {_norm(c) for c in row}
        hit = {k for k, al in aliases.items() if cells & set(al)}
        if len(hit) > best_score and (need & hit):
            best, best_score = i, len(hit)
    return best


def _map_columns(header: list[str], aliases: dict[str, list[str]], override: dict[str, str]) -> dict[str, int]:
    cols = [_norm(c) for c in header]
    mapping: dict[str, int] = {}
    for field, names in aliases.items():
        if field in override:
            want = _norm(override[field])
            if want in cols:
                mapping[field] = cols.index(want)
            continue
        for name in names:  # alias priority = list order
            if name in cols:
                mapping[field] = cols.index(name)
                break
    return mapping


def _cell(row: list[str], mapping: dict[str, int], field: str) -> str:
    i = mapping.get(field)
    return row[i].strip() if i is not None and i < len(row) else ""


def read_bank_csv(path: str | Path, overrides: dict[str, str] | None = None,
                  default_currency: str = "", decimal: str | None = None) -> ReadResult:
    path = Path(path)
    result = ReadResult()
    rows = _rows(_read_text(path))
    h = _find_header(rows, _with_overrides(BANK_ALIASES, overrides or {}), {"amount", "credit", "debit"})
    if h < 0:
        result.warnings.append(f"{path.name}: no header with an amount (or debit/credit) column found; use --map-bank")
        return result
    mapping = _map_columns(rows[h], BANK_ALIASES, overrides or {})
    if "date" not in mapping or not ({"amount"} <= mapping.keys() or {"debit", "credit"} & mapping.keys()):
        result.warnings.append(f"{path.name}: need a date and an amount (or debit/credit) column; found {sorted(mapping)}")
        return result
    body = [r for r in rows[h + 1:] if any(c.strip() for c in r)]
    dayfirst = detect_dayfirst([_cell(r, mapping, "date") for r in body])
    for n, row in enumerate(body, start=h + 2):
        d = parse_date(_cell(row, mapping, "date"), dayfirst)
        if "amount" in mapping and _cell(row, mapping, "amount"):
            amount = parse_amount(_cell(row, mapping, "amount"), decimal)
        else:
            cr = parse_amount(_cell(row, mapping, "credit"), decimal) or Decimal(0)
            db = parse_amount(_cell(row, mapping, "debit"), decimal) or Decimal(0)
            amount = abs(cr) - abs(db) if (cr or db) else None
        if amount is None or d is None:
            result.warnings.append(f"{path.name} line {n}: skipped (no readable date/amount): {','.join(row)[:80]}")
            continue
        raw_ccy = _cell(row, mapping, "currency")
        ccy = normalize_currency(raw_ccy or _cell(row, mapping, "amount"), default_currency)
        tid = _cell(row, mapping, "id") or f"{path.stem}:{n}"
        result.items.append(Txn(
            id=tid, date=d, amount=amount, currency=ccy,
            description=_cell(row, mapping, "description"), reference=_cell(row, mapping, "reference"),
            source=path.name,
        ))
    return result


def read_invoices_csv(path: str | Path, overrides: dict[str, str] | None = None,
                      default_currency: str = "", decimal: str | None = None) -> ReadResult:
    path = Path(path)
    result = ReadResult()
    rows = _rows(_read_text(path))
    h = _find_header(rows, _with_overrides(INVOICE_ALIASES, overrides or {}), {"number"})
    if h < 0:
        result.warnings.append(f"{path.name}: no header with an invoice number column found; use --map-invoice")
        return result
    mapping = _map_columns(rows[h], INVOICE_ALIASES, overrides or {})
    if "number" not in mapping or "amount" not in mapping:
        result.warnings.append(f"{path.name}: need invoice number and amount columns; found {sorted(mapping)}")
        return result
    body = [r for r in rows[h + 1:] if any(c.strip() for c in r)]
    dayfirst = detect_dayfirst([_cell(r, mapping, "date") for r in body] + [_cell(r, mapping, "due") for r in body])
    seen: set[str] = set()
    for n, row in enumerate(body, start=h + 2):
        number = _cell(row, mapping, "number")
        amount = parse_amount(_cell(row, mapping, "amount"), decimal)
        if not number or amount is None:
            result.warnings.append(f"{path.name} line {n}: skipped (no invoice number or amount)")
            continue
        if number in seen:
            result.warnings.append(f"{path.name} line {n}: duplicate invoice number {number}; kept the first")
            continue
        seen.add(number)
        ccy = normalize_currency(_cell(row, mapping, "currency") or _cell(row, mapping, "amount"), default_currency)
        result.items.append(Invoice(
            number=number, amount=amount, currency=ccy,
            date=parse_date(_cell(row, mapping, "date"), dayfirst),
            due=parse_date(_cell(row, mapping, "due"), dayfirst),
            party=_cell(row, mapping, "party"), source=path.name,
        ))
    return result


def parse_overrides(spec: str | None) -> dict[str, str]:
    """'date=Booking Date,amount=Amt' -> dict."""
    out: dict[str, str] = {}
    for part in (spec or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip().lower()] = v.strip()
    return out
