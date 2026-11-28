from datetime import date
from decimal import Decimal

from recon_kit.readers_csv import parse_overrides, read_bank_csv, read_invoices_csv
from recon_kit.readers_pdf import read_bank_pdf, read_invoice_pdf


def test_bank_csv_debit_credit_columns(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("Account: 123\nGenerated today\nDate,Description,Debit,Credit,Currency\n"
                 "2026-10-01,Rent,100.00,,USD\n2026-10-02,Customer,,250.50,USD\n,,,,\n", encoding="utf-8")
    r = read_bank_csv(p)
    assert [t.amount for t in r.items] == [Decimal("-100.00"), Decimal("250.50")]
    assert r.items[1].currency == "USD"
    assert r.items[1].date == date(2026, 10, 2)


def test_bank_csv_semicolon_european(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("Datum;Date;Amount;Description\n;31.12.2026;1.234,56;Pay\n", encoding="utf-8")
    r = read_bank_csv(p, default_currency="EUR")
    assert r.items[0].amount == Decimal("1234.56")
    assert r.items[0].currency == "EUR"
    assert r.items[0].date == date(2026, 12, 31)


def test_bank_csv_column_override_and_cp1251(tmp_path):
    p = tmp_path / "b.csv"
    p.write_bytes("Дата,Сумма,Назначение платежа\n01.10.2026,500.00,Оплата INV-7\n".encode("cp1251"))
    r = read_bank_csv(p)
    assert r.items[0].amount == Decimal("500.00")
    assert "INV-7" in r.items[0].description
    q = tmp_path / "c.csv"
    q.write_text("Booked,Money\n2026-10-01,5.00\n", encoding="utf-8")
    assert read_bank_csv(q).items == []  # unknown headers are reported, not guessed
    r2 = read_bank_csv(q, parse_overrides("date=Booked,amount=Money"))
    assert r2.items and r2.items[0].amount == Decimal("5.00")


def test_bank_csv_bad_rows_are_warned(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("Date,Amount,Description\n2026-10-01,10.00,ok\nnot a date,5.00,bad\n", encoding="utf-8")
    r = read_bank_csv(p)
    assert len(r.items) == 1 and len(r.warnings) == 1 and "line 3" in r.warnings[0]


def test_invoice_csv_basic_and_duplicates(tmp_path):
    p = tmp_path / "i.csv"
    p.write_text("Invoice No,Customer,Invoice Date,Due Date,Currency,Total\n"
                 "A-1,Acme,2026-10-01,2026-10-31,usd,100.00\nA-1,Acme,2026-10-02,,USD,999\nA-2,Beta,,,,5\n", encoding="utf-8")
    r = read_invoices_csv(p, default_currency="EUR")
    assert [i.number for i in r.items] == ["A-1", "A-2"]
    assert r.items[0].currency == "USD" and r.items[1].currency == "EUR"
    assert r.items[0].due == date(2026, 10, 31)
    assert any("duplicate" in w for w in r.warnings)


def test_bank_pdf_signed_lines_and_currency(make_pdf):
    p = make_pdf("s.pdf", [
        "Bank statement (EUR)",
        "2026-11-03 ACME payment INV-9 1,975.50 4,975.50",
        "2026-11-05 Card purchase -43.20 4,932.30",
        "2026-11-06 Fee 5.00 DR 4,927.30",
    ])
    r = read_bank_pdf(p)
    assert [t.amount for t in r.items] == [Decimal("1975.50"), Decimal("-43.20"), Decimal("-5.00")]
    assert all(t.currency == "EUR" for t in r.items)


def test_bank_pdf_unsigned_debit_is_warned(make_pdf):
    p = make_pdf("s.pdf", ["2026-11-03 Payment to landlord withdrawal 500.00 100.00"])
    r = read_bank_pdf(p)
    assert r.items[0].amount == Decimal("500.00")
    assert any("look like debits" in w for w in r.warnings)


def test_bank_pdf_without_text_layer(tmp_path):
    from fpdf import FPDF
    doc = FPDF()
    doc.add_page()
    path = tmp_path / "blank.pdf"
    doc.output(str(path))
    r = read_bank_pdf(path)
    assert r.items == [] and "no text layer" in r.warnings[0]


def test_invoice_pdf_fields(make_pdf):
    p = make_pdf("i.pdf", [
        "INVOICE", "Invoice No: INV-2026-042", "Invoice Date: 15.10.2026", "Due Date: 14.11.2026",
        "Bill To: Fjord Co", "Subtotal EUR 100.00", "Total Due EUR 1,234.50",
    ])
    inv = read_invoice_pdf(p).items[0]
    assert inv.number == "INV-2026-042"
    assert inv.amount == Decimal("1234.50")
    assert inv.currency == "EUR"
    assert inv.date == date(2026, 10, 15) and inv.due == date(2026, 11, 14)
    assert inv.party == "Fjord Co"


def test_invoice_pdf_unreadable_is_skipped_with_warning(make_pdf):
    p = make_pdf("i.pdf", ["Hello", "No numbers here"])
    r = read_invoice_pdf(p)
    assert r.items == [] and "skipped" in r.warnings[0]
