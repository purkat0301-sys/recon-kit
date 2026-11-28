from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class Txn:
    """One bank transaction. `amount` is signed: positive = money in."""

    id: str
    date: date | None
    amount: Decimal
    currency: str
    description: str
    reference: str = ""
    source: str = ""

    @property
    def text(self) -> str:
        return f"{self.description} {self.reference}".strip()


@dataclass
class Invoice:
    number: str
    amount: Decimal
    currency: str
    date: date | None = None
    due: date | None = None
    party: str = ""
    source: str = ""


@dataclass
class Allocation:
    """Part (or all) of a transaction assigned to an invoice."""

    txn_id: str
    invoice: str
    amount: Decimal
    method: str  # reference | amount | party | split-sum
    confidence: str  # high | medium | low
    note: str = ""


@dataclass
class ReadResult:
    items: list = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
