from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import __version__
from .matcher import reconcile
from .overlap import drop_overlaps
from .readers_csv import parse_overrides, read_bank_csv, read_invoices_csv
from .readers_pdf import read_bank_pdf, read_invoice_pdf
from .report import write_csvs, write_xlsx


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="recon-kit",
        description="Match bank transactions (CSV or text-layer PDF) to invoices; write an Excel workbook with a partial-payment ledger.",
    )
    p.add_argument("--bank", nargs="+", required=True, metavar="FILE", help="bank statement files (.csv or .pdf)")
    p.add_argument("--invoices", nargs="+", required=True, metavar="FILE", help="invoice list (.csv) and/or invoice PDFs")
    p.add_argument("--out", default="recon.xlsx", help="Excel output path (default recon.xlsx)")
    p.add_argument("--csv-dir", help="also write invoices/ledger/unmatched/review CSVs to this folder")
    p.add_argument("--direction", choices=["in", "out"], default="in", help="in = customer payments (default); out = supplier payments")
    p.add_argument("--default-currency", default="", help="ISO code used when a file has no currency, e.g. USD")
    p.add_argument("--tolerance", default="0.01", help="amount tolerance (default 0.01)")
    p.add_argument("--window-days", type=int, default=120, help="max days a payment may follow its invoice (default 120)")
    p.add_argument("--decimal", choices=[".", ","], help="force the decimal mark in numbers")
    p.add_argument("--as-of", help="date for overdue days, YYYY-MM-DD (default today)")
    p.add_argument("--map-bank", help="bank CSV column overrides, e.g. 'date=Booking Date,amount=Amt'")
    p.add_argument("--map-invoice", help="invoice CSV column overrides, e.g. 'number=Doc No,amount=Gross'")
    p.add_argument("--keep-overlaps", action="store_true",
                   help="keep rows that repeat across bank files (default: drop copies from overlapping exports)")
    p.add_argument("--version", action="version", version=f"recon-kit {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ccy = args.default_currency.upper()
    bank_map, inv_map = parse_overrides(args.map_bank), parse_overrides(args.map_invoice)
    txns, invoices, warnings = [], [], []
    for f in args.bank:
        path = Path(f)
        if not path.exists():
            print(f"error: {f} not found", file=sys.stderr)
            return 2
        r = (read_bank_pdf(path, ccy, args.decimal) if path.suffix.lower() == ".pdf"
             else read_bank_csv(path, bank_map, ccy, args.decimal))
        txns += r.items
        warnings += r.warnings
    for f in args.invoices:
        path = Path(f)
        if not path.exists():
            print(f"error: {f} not found", file=sys.stderr)
            return 2
        r = (read_invoice_pdf(path, ccy, args.decimal) if path.suffix.lower() == ".pdf"
             else read_invoices_csv(path, inv_map, ccy, args.decimal))
        invoices += r.items
        warnings += r.warnings
    if not args.keep_overlaps:
        before = len(txns)
        txns, notes = drop_overlaps(txns)
        warnings += notes
        if before != len(txns):
            print(f"dropped {before - len(txns)} transaction(s) repeated in overlapping bank files (see Review; --keep-overlaps to keep)")
    # one invoice number from two files (e.g. CSV and its PDF): keep the first
    seen, unique = set(), []
    for inv in invoices:
        if inv.number in seen:
            warnings.append(f"invoice {inv.number} appears more than once ({inv.source}); kept the first")
            continue
        seen.add(inv.number)
        unique.append(inv)
    if not unique or not txns:
        for w in warnings:
            print("warning:", w, file=sys.stderr)
        print(f"error: nothing to reconcile ({len(unique)} invoices, {len(txns)} transactions read)", file=sys.stderr)
        return 1
    as_of = date.fromisoformat(args.as_of) if args.as_of else None
    result = reconcile(unique, txns, args.direction, Decimal(args.tolerance), args.window_days, as_of)
    result.warnings = warnings
    out = write_xlsx(result, args.out)
    if args.csv_dir:
        write_csvs(result, args.csv_dir)
    counts: dict[str, int] = {}
    for s in result.statuses:
        counts[s.status] = counts.get(s.status, 0) + 1
    print(f"{len(unique)} invoices, {len(txns)} transactions -> {out}")
    print("  " + ", ".join(f"{k}: {counts.get(k, 0)}" for k in ("paid", "partial", "unpaid", "overpaid")))
    print(f"  unmatched transactions: {sum(1 for u in result.unmatched if not u['note'].startswith('other'))}, "
          f"items to review: {len(result.review) + len(warnings)} (see the Review sheet)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
