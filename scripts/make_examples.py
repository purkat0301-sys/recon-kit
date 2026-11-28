#!/usr/bin/env python3
"""Generate the fictional example inputs in examples/ (needs fpdf2: pip install -e '.[dev]')."""

from pathlib import Path

from fpdf import FPDF

OUT = Path(__file__).resolve().parents[1] / "examples"
OUT.mkdir(exist_ok=True)

(OUT / "invoices.csv").write_text(
    "Invoice No,Customer,Invoice Date,Due Date,Currency,Total\n"
    "INV-1001,Acme Trading LLC,2026-10-01,2026-10-31,USD,1200.00\n"
    "INV-1002,Birch Studio,2026-10-05,2026-11-04,USD,450.00\n"
    "INV-1003,Cedar GmbH,2026-10-10,2026-11-09,EUR,800.00\n"
    "INV-1004,Delta Foods,2026-10-12,2026-11-11,USD,300.00\n"
    "INV-1005,Echo Labs,2026-10-15,2026-11-14,USD,250.00\n",
    encoding="utf-8",
)

(OUT / "bank_october.csv").write_text(
    "Date,Description,Debit,Credit,Currency\n"
    "2026-10-09,Incoming payment ACME TRADING LLC ref INV-1001 part 1,,600.00,USD\n"
    "2026-10-14,BIRCH STUDIO INV 1002,,450.00,USD\n"
    "2026-10-20,Cedar GmbH wire RE INV-1003,,800.00,EUR\n"
    "2026-10-25,ACME TRADING LLC remaining balance,,600.00,USD\n"
    "2026-10-26,Office rent,1500.00,,USD\n"
    "2026-10-28,Unknown sender,,77.70,USD\n"
    "2026-10-30,Echo Labs invoice payment,,260.00,USD\n"
    "2026-10-30,Echo Labs invoice payment,,260.00,USD\n",
    encoding="utf-8",
)


def pdf(path: Path, lines: list[str]) -> None:
    doc = FPDF()
    doc.add_page()
    doc.set_font("Helvetica", size=11)
    for ln in lines:
        doc.cell(0, 7, ln, new_x="LMARGIN", new_y="NEXT")
    doc.output(str(path))


pdf(OUT / "invoice_INV-1006.pdf", [
    "INVOICE",
    "Invoice No: INV-1006",
    "Invoice Date: 2026-10-20",
    "Due Date: 2026-11-19",
    "Bill To: Fjord Co",
    "Consulting, October",
    "Subtotal USD 975.50",
    "Total Due USD 975.50",
])

pdf(OUT / "bank_november.pdf", [
    "Example Bank - Statement November 2026 (USD)",
    "Date Description Amount Balance",
    "2026-11-03 FJORD CO payment INV-1006 975.50 4,975.50",
    "2026-11-05 Card purchase office supplies -43.20 4,932.30",
    "2026-11-09 DELTA FOODS part payment 100.00 5,032.30",
])
print("examples written to", OUT)
