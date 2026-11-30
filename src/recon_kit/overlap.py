"""Drop transactions that appear again in a later, overlapping statement export.

Banks let you export any date range, so October's file and an October-November
file often share rows. Counting those rows twice inflates payments. Within one
file, two identical rows are kept (they can be two real payments); across files,
a row is dropped only when the later file has no more copies of it than an
earlier file already had.
"""

from __future__ import annotations

import re
from collections import Counter

from .models import Txn


def _key(t: Txn) -> tuple:
    text = re.sub(r"[^0-9a-z\u0400-\u04ff\u4e00-\u9fff]+", " ", t.text.lower()).strip()
    return (t.date, t.amount, (t.currency or "").upper(), text)


def drop_overlaps(txns: list[Txn]) -> tuple[list[Txn], list[str]]:
    """Return (kept transactions, notes about each dropped copy and renamed id)."""
    order: list[str] = []
    by_source: dict[str, list[Txn]] = {}
    for t in txns:
        if t.source not in by_source:
            order.append(t.source)
            by_source[t.source] = []
        by_source[t.source].append(t)

    earlier: Counter = Counter()  # max copies of a key in any earlier file
    first_seen: dict[tuple, Txn] = {}
    kept: list[Txn] = []
    notes: list[str] = []
    for src in order:
        here: Counter = Counter()
        for t in by_source[src]:
            k = _key(t)
            here[k] += 1
            if here[k] <= earlier[k]:
                orig = first_seen[k]
                notes.append(f"overlap: {t.source} {t.id} dropped; same date, amount, currency and text as "
                             f"{orig.id} in {orig.source} (overlapping statement exports)")
                continue
            first_seen.setdefault(k, t)
            kept.append(t)
        for k, c in here.items():
            earlier[k] = max(earlier[k], c)

    # transaction ids must be unique for the ledger; ids from a bank 'id' column can repeat
    ids: set[str] = set()
    for t in kept:
        if t.id in ids:
            new = f"{t.source}:{t.id}"
            n = 2
            while new in ids:
                new, n = f"{t.source}:{t.id}#{n}", n + 1
            notes.append(f"transaction id {t.id} from {t.source} is used by another row; renamed to {new}")
            t.id = new
        ids.add(t.id)
    return kept, notes
