"""Statements with separate debit / credit columns (RU, KZ, EN) go through the invoice-pdf-extractor table reader."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from recon_kit.readers_pdf import read_bank_pdf

DIR = Path(__file__).parent / "statements"
CASES = ["stm_ru_A_0", "stm_kz_A_0", "stm_en_A_2", "stm_en_B_1"]


@pytest.mark.parametrize("name", CASES)
def test_dates_and_signed_amounts_match_ground_truth(name):
    gt = json.loads((DIR / f"{name}.gt.json").read_text(encoding="utf-8"))
    res = read_bank_pdf(DIR / f"{name}.pdf")
    assert len(res.items) == len(gt["transactions"])
    for got, exp in zip(res.items, gt["transactions"]):
        assert got.date.isoformat() == exp["date"]
        assert got.amount == Decimal(str(round(exp["amount"], 2)))


def test_debits_are_negative_without_any_minus_sign_in_the_pdf():
    res = read_bank_pdf(DIR / "stm_ru_A_0.pdf")
    assert any(t.amount < 0 for t in res.items) and any(t.amount > 0 for t in res.items)
    assert not any("look like debits" in w for w in res.warnings)  # the old line reader's warning


def test_clean_statement_has_no_warnings():
    assert read_bank_pdf(DIR / "stm_en_A_2.pdf").warnings == []


def test_mistyped_balance_is_reported_as_a_warning():
    res = read_bank_pdf(DIR / "stm_en_B_1.pdf")
    assert len(res.items) > 0
    assert any("balances do not chain" in w for w in res.warnings)


def test_signed_single_line_statement_still_uses_the_line_reader(make_pdf):
    pdf = make_pdf("plain.pdf", ["Bank statement", "2026-10-05 Payment from ACME INV-1 250.00", "2026-10-07 Payment to Rent -120.00"])
    res = read_bank_pdf(pdf)
    assert [t.amount for t in res.items] == [Decimal("250.00"), Decimal("-120.00")]
