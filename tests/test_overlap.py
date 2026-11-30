from datetime import date
from decimal import Decimal

from conftest import inv
from recon_kit.cli import main
from recon_kit.matcher import reconcile
from recon_kit.models import Txn
from recon_kit.overlap import drop_overlaps
from recon_kit.readers_csv import read_bank_csv


def T(tid, src, amount, text, d=date(2026, 10, 5), ccy="USD"):
    return Txn(id=tid, date=d, amount=Decimal(str(amount)), currency=ccy, description=text, source=src)


def test_row_repeated_in_later_file_is_dropped():
    a = [T("a1", "oct.csv", 100, "ACME INV-1"), T("a2", "oct.csv", 50, "Beta")]
    b = [T("b1", "octnov.csv", 100, "Acme  inv-1"), T("b2", "octnov.csv", 70, "Gamma")]
    kept, notes = drop_overlaps(a + b)
    assert [t.id for t in kept] == ["a1", "a2", "b2"]
    assert len(notes) == 1 and "b1 dropped" in notes[0] and "a1 in oct.csv" in notes[0]


def test_identical_rows_inside_one_file_are_kept():
    rows = [T("a1", "oct.csv", 100, "Rent"), T("a2", "oct.csv", 100, "Rent")]
    kept, notes = drop_overlaps(rows)
    assert len(kept) == 2 and notes == []


def test_later_file_with_more_copies_keeps_the_extra_one():
    a = [T("a1", "oct.csv", 100, "Rent")]
    b = [T("b1", "all.csv", 100, "Rent"), T("b2", "all.csv", 100, "Rent")]
    kept, notes = drop_overlaps(a + b)
    assert [t.id for t in kept] == ["a1", "b2"] and len(notes) == 1


def test_different_date_amount_or_currency_is_not_an_overlap():
    a = [T("a1", "x.csv", 100, "Rent")]
    b = [T("b1", "y.csv", 100, "Rent", d=date(2026, 10, 6)),
         T("b2", "y.csv", 100.5, "Rent"), T("b3", "y.csv", 100, "Rent", ccy="EUR")]
    kept, notes = drop_overlaps(a + b)
    assert len(kept) == 4 and notes == []


def test_repeated_bank_ids_with_different_content_are_renamed():
    a = [T("42", "x.csv", 100, "Rent")]
    b = [T("42", "y.csv", 300, "Other")]
    kept, notes = drop_overlaps(a + b)
    assert [t.id for t in kept] == ["42", "y.csv:42"] and "renamed" in notes[0]


def test_overlap_no_longer_double_counts_a_payment():
    a = [T("a1", "oct.csv", 60, "INV-7 part")]
    b = [T("b1", "octnov.csv", 60, "INV-7 part"), T("b2", "octnov.csv", 40, "INV-7 rest", d=date(2026, 11, 2))]
    kept, _ = drop_overlaps(a + b)
    r = reconcile([inv("INV-7", 100)], kept, as_of=date(2026, 12, 1))
    assert r.statuses[0].status == "paid"
    r2 = reconcile([inv("INV-7", 100)], a + b, as_of=date(2026, 12, 1))
    assert r2.statuses[0].status == "overpaid"


def test_cli_drops_overlap_and_flag_keeps_it(tmp_path, capsys):
    (tmp_path / "oct.csv").write_text("Date,Description,Amount,Currency\n2026-10-05,ACME INV-1,100.00,USD\n")
    (tmp_path / "both.csv").write_text("Date,Description,Amount,Currency\n2026-10-05,ACME INV-1,100.00,USD\n"
                                        "2026-11-03,Beta INV-2,50.00,USD\n")
    (tmp_path / "inv.csv").write_text("Invoice Number,Customer,Total,Currency,Date\nINV-1,ACME,100,USD,2026-10-01\n"
                                       "INV-2,Beta,50,USD,2026-10-20\n")
    args = ["--bank", str(tmp_path / "oct.csv"), str(tmp_path / "both.csv"), "--invoices", str(tmp_path / "inv.csv"),
            "--out", str(tmp_path / "o.xlsx"), "--as-of", "2026-11-30"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "dropped 1 transaction" in out and "paid: 2" in out and "overpaid: 0" in out
    assert main(args + ["--keep-overlaps"]) == 0
    assert "overpaid: 1" in capsys.readouterr().out


def test_german_turkish_chinese_headers(tmp_path):
    de = tmp_path / "de.csv"
    de.write_text("Buchungstag;Verwendungszweck;Soll;Haben;Währung\n05.10.2026;RE INV-1;;1.234,50;EUR\n", encoding="utf-8")
    tr = tmp_path / "tr.csv"
    tr.write_text("İşlem Tarihi;AÇIKLAMA;Tutar;Para Birimi\n05.10.2026;INV-2 ödeme;250,00;TRY\n", encoding="utf-8")
    zh = tmp_path / "zh.csv"
    zh.write_text("交易日期,摘要,支出,收入,币种\n2026-10-05,货款 INV-3,,880.00,CNY\n", encoding="utf-8")
    r = read_bank_csv(de)
    assert r.warnings == [] and r.items[0].amount == Decimal("1234.50") and r.items[0].currency == "EUR"
    r = read_bank_csv(tr)
    assert r.warnings == [] and r.items[0].amount == Decimal("250.00") and "INV-2" in r.items[0].description
    r = read_bank_csv(zh)
    assert r.warnings == [] and r.items[0].amount == Decimal("880.00") and r.items[0].date == date(2026, 10, 5)
