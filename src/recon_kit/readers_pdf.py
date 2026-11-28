"""Readers for PDFs that have a text layer (no OCR).

Bank statements, two readers in this order:
1. a column-aware table reader from invoice-pdf-extractor (English / Russian / Kazakh headers, separate
   debit and credit columns, a balance column that is checked row by row);
2. when the PDF has no recognisable table header, one transaction per text line,
   `date  description  amount [balance]`, with a *signed* amount (minus, parentheses, or trailing CR/DR).
Invoices: invoice number, total, currency, date and bill-to are found by label.
Anything that cannot be read is reported as a warning, never guessed.
"""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader
from invoice_pdf_extractor.pdf_text import read_pdf_text
from invoice_pdf_extractor.statement import parse_statement
from invoice_pdf_extractor import statement_table

from .models import Invoice, ReadResult, Txn
from .parsing import DATE_IN_TEXT, detect_currency, detect_dayfirst, parse_amount, parse_date

AMOUNT = (
    r"[-+(]?\s?(?:[A-Z]{3}\s?|[$€£₸₽]\s?)?"
    r"(?:\d{1,3}(?:[ .,'\u00a0]\d{3})+|\d+)[.,]\d{2}\)?(?:\s?-|\s?(?:CR|DR|Cr|Dr))?"
)
_BANK_LINE = re.compile(
    rf"^\s*(?P<date>{DATE_IN_TEXT})\s+(?P<rest>.+?)\s+(?P<amt>{AMOUNT})(?:\s+(?P<bal>{AMOUNT}))?\s*$"
)


def pdf_lines(path: Path) -> tuple[list[str], str | None]:
    try:
        reader = PdfReader(str(path))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # unreadable / encrypted / corrupt
        return [], f"{path.name}: cannot read PDF ({type(exc).__name__}: {exc})"
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return [], f"{path.name}: no text layer (scanned image?). OCR is not part of recon-kit; export a CSV instead"
    return lines, None


def _signed(raw: str, decimal: str | None) -> Decimal | None:
    value = parse_amount(raw, decimal)
    if value is None:
        return None
    if re.search(r"\bDR\b|\bDr\b", raw):
        value = -abs(value)
    elif re.search(r"\bCR\b|\bCr\b", raw):
        value = abs(value)
    return value


def _read_bank_table(path: Path, default_currency: str) -> ReadResult | None:
    """Table reader. Returns None when the PDF has no recognisable table so the line reader can try."""
    try:
        text = read_pdf_text(path.read_bytes())["text"]
    except Exception:  # unreadable here: let the line reader report the error
        return None
    if not statement_table.read_rows(text):
        return None
    doc = parse_statement(text)
    result = ReadResult()
    ccy = (doc.get("currency") or default_currency or "").upper()
    for i, tx in enumerate(doc["transactions"]):
        d = parse_date(tx["date"], True)
        if d is None or tx.get("amount") is None:
            continue
        result.items.append(Txn(
            id=f"{path.stem}:{i + 1}", date=d, amount=Decimal(str(round(tx["amount"], 2))),
            currency=ccy, description=(tx.get("description") or "").strip(), source=path.name,
        ))
    if not result.items:
        return None
    if doc["status"] == "NEEDS_REVIEW":
        shown = "; ".join(doc["validation_issues"][:3])
        result.warnings.append(
            f"{path.name}: the printed balances do not chain ({shown}). Direction and amounts were read from the "
            "debit/credit columns; check the flagged rows against the PDF"
        )
    return result


def read_bank_pdf(path: str | Path, default_currency: str = "", decimal: str | None = None) -> ReadResult:
    path = Path(path)
    table = _read_bank_table(path, default_currency)
    if table is not None:
        return table
    result = ReadResult()
    lines, err = pdf_lines(path)
    if err:
        result.warnings.append(err)
        return result
    head_currency = detect_currency(" ".join(lines[:40])) or default_currency.upper()
    matches = [(i, _BANK_LINE.match(ln)) for i, ln in enumerate(lines)]
    dayfirst = detect_dayfirst([m.group("date") for _, m in matches if m])
    skipped_unsigned = 0
    for i, m in matches:
        if not m:
            continue
        amount = _signed(m.group("amt"), decimal)
        d = parse_date(m.group("date"), dayfirst)
        if amount is None or d is None:
            continue
        raw_amt = m.group("amt")
        if amount > 0 and not re.search(r"CR|Cr|\+", raw_amt) and re.search(r"(?i)\b(payment to|debit|withdrawal|purchase|fee)\b", m.group("rest")):
            skipped_unsigned += 1
        result.items.append(Txn(
            id=f"{path.stem}:{i + 1}", date=d, amount=amount,
            currency=detect_currency(raw_amt) or head_currency,
            description=m.group("rest").strip(), source=path.name,
        ))
    if not result.items:
        result.warnings.append(f"{path.name}: no transaction lines found (expected 'date description amount' on one line)")
    if skipped_unsigned:
        result.warnings.append(
            f"{path.name}: {skipped_unsigned} line(s) look like debits but carry no minus/CR/DR marker; "
            "they were read as money IN. Check the statement layout or use a CSV export"
        )
    return result


_INV_NUM = re.compile(
    r"(?i)\binvoice\s*(?:no\.?|number|nr\.?|num\.?|#|№)?\s*[:#]?\s*([A-Z0-9][A-Z0-9][A-Z0-9\-/_.]{1,30})"
)
_TOTAL_LABELS = [
    r"amount\s+due", r"balance\s+due", r"total\s+due", r"grand\s+total", r"total\s+amount", r"invoice\s+total", r"total",
]
_PARTY = re.compile(r"(?i)^(?:bill(?:ed)?\s+to|customer|client|buyer|sold\s+to)\s*[:\-]\s*(.+)$")
_DATE_LABEL = re.compile(rf"(?i)\b(invoice\s+date|date\s+of\s+issue|issued|date)\b\s*[:\-]?\s*({DATE_IN_TEXT})")
_DUE_LABEL = re.compile(rf"(?i)\b(due\s+date|payment\s+due|due)\b\s*[:\-]?\s*({DATE_IN_TEXT})")


def read_invoice_pdf(path: str | Path, default_currency: str = "", decimal: str | None = None) -> ReadResult:
    path = Path(path)
    result = ReadResult()
    lines, err = pdf_lines(path)
    if err:
        result.warnings.append(err)
        return result
    number = ""
    for ln in lines[:60]:
        m = _INV_NUM.search(ln)
        if m and re.search(r"\d", m.group(1)):
            number = m.group(1).rstrip(".-")
            break
    amount = None
    ccy = ""
    for label in _TOTAL_LABELS:  # first label with a hit wins; within it, the last line
        rx = re.compile(rf"(?i)\b{label}\b[^\d\n-]*({AMOUNT})\s*$")
        hits = [rx.search(ln) for ln in lines]
        hits = [h for h in hits if h]
        if hits:
            raw = hits[-1].group(1)
            amount = parse_amount(raw, decimal)
            ccy = detect_currency(hits[-1].group(0))
            break
    if not number or amount is None:
        result.warnings.append(
            f"{path.name}: could not read both an invoice number ({number or 'missing'}) "
            f"and a total ({'missing' if amount is None else amount}); skipped"
        )
        return result
    text = "\n".join(lines)
    date_m = next((m for m in _DATE_LABEL.finditer(text) if not m.group(1).lower().startswith("due")), None)
    due_m = _DUE_LABEL.search(text)
    dayfirst = detect_dayfirst([m.group(2) for m in (date_m, due_m) if m])
    party = ""
    for ln in lines:
        pm = _PARTY.match(ln)
        if pm:
            party = pm.group(1).strip()
            break
    result.items.append(Invoice(
        number=number, amount=amount,
        currency=ccy or detect_currency(text) or default_currency.upper(),
        date=parse_date(date_m.group(2), dayfirst) if date_m else None,
        due=parse_date(due_m.group(2), dayfirst) if due_m else None,
        party=party, source=path.name,
    ))
    return result
