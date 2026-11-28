from datetime import date
from decimal import Decimal

import pytest

from recon_kit.parsing import detect_currency, detect_dayfirst, parse_amount, parse_date


@pytest.mark.parametrize("raw,expected", [
    ("1,234.56", "1234.56"),
    ("1.234,56", "1234.56"),
    ("1 234,56", "1234.56"),
    ("1'234.50", "1234.50"),
    ("12,5", "12.5"),
    ("1,234", "1234"),
    ("(12.00)", "-12.00"),
    ("12.50-", "-12.50"),
    ("-45.10", "-45.10"),
    ("USD 99.99", "99.99"),
    ("€ 1.000,00", "1000.00"),
    ("1,234,567.89", "1234567.89"),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


def test_parse_amount_forced_decimal_mark():
    assert parse_amount("1.234", decimal=",") == Decimal("1234")
    assert parse_amount("1.234", decimal=".") == Decimal("1.234")


@pytest.mark.parametrize("raw", ["", "abc", None, "  "])
def test_parse_amount_none(raw):
    assert parse_amount(raw) is None


def test_parse_date_formats():
    assert parse_date("2026-10-05") == date(2026, 10, 5)
    assert parse_date("05.10.2026") == date(2026, 10, 5)
    assert parse_date("05/10/2026") == date(2026, 10, 5)
    assert parse_date("05/10/2026", dayfirst=False) == date(2026, 5, 10)
    assert parse_date("2026-10-05 13:45:00") == date(2026, 10, 5)
    assert parse_date("5 Oct 2026") == date(2026, 10, 5)
    assert parse_date("nonsense") is None


def test_detect_dayfirst():
    assert detect_dayfirst(["13/01/2026", "02/02/2026"]) is True
    assert detect_dayfirst(["01/13/2026", "02/02/2026"]) is False
    assert detect_dayfirst(["01/02/2026"]) is True  # ambiguous -> day first


def test_detect_currency():
    assert detect_currency("Total EUR 10") == "EUR"
    assert detect_currency("$10") == "USD"
    assert detect_currency("₸5000") == "KZT"
    assert detect_currency("nothing here") == ""
    assert detect_currency("RMB 5") == "CNY"
    assert detect_currency("Total due") == ""  # 'due' is not a code
