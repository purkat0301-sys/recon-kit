import csv
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from conftest import inv, txn
from recon_kit.cli import main
from recon_kit.matcher import reconcile
from recon_kit.report import write_csvs, write_xlsx

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_xlsx_has_expected_sheets_and_text_is_never_a_formula(tmp_path):
    r = reconcile([inv("INV-1", 100, party="=HYPERLINK(\"http://x\",\"y\")")],
                  [txn(100, "+cmd|calc INV-1")], as_of=date(2026, 12, 1))
    path = write_xlsx(r, tmp_path / "o.xlsx")
    wb = load_workbook(path)
    assert wb.sheetnames == ["Summary", "Invoices", "Ledger", "Unmatched", "Review"]
    cell = wb["Invoices"]["B2"]
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")
    assert wb["Invoices"]["I2"].value == "paid"
    assert wb["Invoices"]["F2"].value == 100


def test_csv_export_neutralises_formulas(tmp_path):
    r = reconcile([inv("INV-1", 100, party="=evil()")], [txn(100, "INV-1")], as_of=date(2026, 12, 1))
    write_csvs(r, tmp_path)
    rows = list(csv.reader((tmp_path / "invoices.csv").open(encoding="utf-8")))
    assert rows[1][1] == "'=evil()"


def test_cli_end_to_end_on_examples(tmp_path, capsys):
    out = tmp_path / "recon.xlsx"
    code = main([
        "--bank", str(EXAMPLES / "bank_october.csv"), str(EXAMPLES / "bank_november.pdf"),
        "--invoices", str(EXAMPLES / "invoices.csv"), str(EXAMPLES / "invoice_INV-1006.pdf"),
        "--out", str(out), "--csv-dir", str(tmp_path / "csv"), "--as-of", "2026-11-29",
    ])
    assert code == 0
    text = capsys.readouterr().out
    assert "6 invoices, 11 transactions" in text
    assert "paid: 5, partial: 1, unpaid: 0, overpaid: 0" in text
    wb = load_workbook(out)
    statuses = {row[0].value: row[8].value for row in wb["Invoices"].iter_rows(min_row=2)}
    assert statuses == {"INV-1001": "paid", "INV-1002": "paid", "INV-1003": "paid",
                        "INV-1004": "partial", "INV-1005": "paid", "INV-1006": "paid"}
    ledger = list(csv.DictReader((tmp_path / "csv" / "ledger.csv").open(encoding="utf-8")))
    acme = [r for r in ledger if r["Invoice"] == "INV-1001"]
    assert [r["Outstanding after"] for r in acme] == ["600.00", "0.00"]


def test_cli_missing_file_and_nothing_to_do(tmp_path, capsys):
    assert main(["--bank", str(tmp_path / "nope.csv"), "--invoices", str(EXAMPLES / "invoices.csv")]) == 2
    empty = tmp_path / "e.csv"
    empty.write_text("nothing\n", encoding="utf-8")
    assert main(["--bank", str(empty), "--invoices", str(EXAMPLES / "invoices.csv"), "--out", str(tmp_path / "x.xlsx")]) == 1
    assert "nothing to reconcile" in capsys.readouterr().err
