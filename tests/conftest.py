from datetime import date
from decimal import Decimal

import pytest

from recon_kit.models import Invoice, Txn


def D(x):
    return Decimal(str(x))


def inv(number, amount, party="", ccy="USD", d=date(2026, 10, 1), due=None):
    return Invoice(number=number, amount=D(amount), currency=ccy, date=d, due=due, party=party)


_n = [0]


def txn(amount, text="", ccy="USD", d=date(2026, 10, 10), tid=None):
    _n[0] += 1
    return Txn(id=tid or f"t{_n[0]}", date=d, amount=D(amount), currency=ccy, description=text)


@pytest.fixture()
def make_pdf(tmp_path):
    from fpdf import FPDF

    def _make(name, lines):
        doc = FPDF()
        doc.add_page()
        doc.set_font("Helvetica", size=11)
        for ln in lines:
            doc.cell(0, 7, ln, new_x="LMARGIN", new_y="NEXT")
        path = tmp_path / name
        doc.output(str(path))
        return path

    return _make
