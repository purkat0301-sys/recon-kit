"""Excel and CSV output."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .matcher import Result

STATUS_FILL = {
    "paid": "C6EFCE", "partial": "FFEB9C", "unpaid": "FFC7CE", "overpaid": "BDD7EE",
}
HEAD_FILL = PatternFill("solid", fgColor="DDDDDD")


def _plain(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def _put(ws, row: int, col: int, value):
    """Write a cell; text is always stored as text so '=1+1' can never run as a formula."""
    cell = ws.cell(row=row, column=col, value=_plain(value))
    if isinstance(value, str):
        cell.data_type = "s"
    if isinstance(value, (date,)):
        cell.number_format = "yyyy-mm-dd"
    elif isinstance(value, (Decimal, float)):
        cell.number_format = "#,##0.00"
    return cell


def _sheet(wb, title: str, headers: list[str], rows: list[list], status_col: int | None = None):
    ws = wb.create_sheet(title)
    for c, h in enumerate(headers, start=1):
        cell = _put(ws, 1, c, h)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
    for r, row in enumerate(rows, start=2):
        for c, v in enumerate(row, start=1):
            cell = _put(ws, r, c, v)
            if status_col and c == status_col and str(v) in STATUS_FILL:
                cell.fill = PatternFill("solid", fgColor=STATUS_FILL[str(v)])
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    for c, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r[c - 1])) for r in rows[:200] if c - 1 < len(r)])
        ws.column_dimensions[get_column_letter(c)].width = min(max(width + 2, 10), 60)
    return ws


def tables(result: Result) -> dict[str, tuple[list[str], list[list]]]:
    inv_rows = [[
        s.invoice.number, s.invoice.party, s.invoice.date, s.invoice.due, s.invoice.currency,
        s.invoice.amount, s.paid, s.outstanding, s.status, s.days_overdue, s.last_payment, s.invoice.source,
    ] for s in result.statuses]
    ledger_rows = [[r["invoice"], r["party"], r["txn"], r["date"], r["currency"], r["txn_amount"], r["allocated"],
                    r["outstanding_after"], r["method"], r["confidence"], r["note"]] for r in result.ledger]
    un_rows = [[u["txn"].id, u["txn"].date, u["txn"].currency, u["amount"], u["txn"].description, u["txn"].reference,
                u["note"], u["txn"].source] for u in result.unmatched]
    rev_rows = [[r["kind"], r["txn"], r["invoice"], r["detail"]] for r in result.review]
    rev_rows += [["reader warning", "", "", w] for w in result.warnings]
    return {
        "Invoices": (["Invoice", "Customer", "Invoice date", "Due date", "Currency", "Amount", "Paid", "Outstanding",
                      "Status", "Days overdue", "Last payment", "Source"], inv_rows),
        "Ledger": (["Invoice", "Customer", "Transaction", "Date", "Currency", "Transaction amount", "Allocated",
                    "Outstanding after", "Method", "Confidence", "Note"], ledger_rows),
        "Unmatched": (["Transaction", "Date", "Currency", "Amount", "Description", "Reference", "Note", "Source"], un_rows),
        "Review": (["Kind", "Transaction", "Invoice", "Detail"], rev_rows),
    }


def summary_rows(result: Result) -> list[list]:
    by_ccy: dict[str, dict[str, Decimal]] = {}
    for s in result.statuses:
        d = by_ccy.setdefault(s.invoice.currency or "(none)", {"billed": Decimal(0), "paid": Decimal(0), "out": Decimal(0), "n": Decimal(0)})
        d["billed"] += s.invoice.amount
        d["paid"] += s.paid
        d["out"] += max(s.outstanding, Decimal(0))
        d["n"] += 1
    rows = [[ccy, int(d["n"]), d["billed"], d["paid"], d["out"]] for ccy, d in sorted(by_ccy.items())]
    return rows


def write_xlsx(result: Result, path: str | Path) -> Path:
    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    headers = ["Currency", "Invoices", "Billed", "Paid (allocated)", "Outstanding"]
    for c, h in enumerate(headers, start=1):
        cell = _put(ws, 1, c, h)
        cell.font = Font(bold=True)
        cell.fill = HEAD_FILL
    rows = summary_rows(result)
    for r, row in enumerate(rows, start=2):
        for c, v in enumerate(row, start=1):
            _put(ws, r, c, v)
    r = len(rows) + 3
    counts: dict[str, int] = {}
    for s in result.statuses:
        counts[s.status] = counts.get(s.status, 0) + 1
    for k in ("paid", "partial", "unpaid", "overpaid"):
        _put(ws, r, 1, f"{k} invoices")
        cell = _put(ws, r, 2, counts.get(k, 0))
        cell.fill = PatternFill("solid", fgColor=STATUS_FILL[k])
        r += 1
    _put(ws, r, 1, "unmatched transactions")
    _put(ws, r, 2, sum(1 for u in result.unmatched if not u["note"].startswith("other")))
    _put(ws, r + 1, 1, "items to review")
    _put(ws, r + 1, 2, len(result.review) + len(result.warnings))
    ws.column_dimensions["A"].width = 26
    for col in "BCDE":
        ws.column_dimensions[col].width = 18
    for title, (hdr, body) in tables(result).items():
        _sheet(wb, title, hdr, body, status_col=9 if title == "Invoices" else None)
    wb.save(path)
    return path


def _csv_safe(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def write_csvs(result: Result, directory: str | Path) -> list[Path]:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for title, (hdr, body) in tables(result).items():
        p = out / f"{title.lower()}.csv"
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(hdr)
            for row in body:
                w.writerow([_csv_safe("" if v is None else v) for v in row])
        paths.append(p)
    return paths
