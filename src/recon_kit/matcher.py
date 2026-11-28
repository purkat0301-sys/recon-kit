"""Matching engine: allocate bank transactions to invoices, with partial payments.

Stages (each only touches what earlier stages left open):
1. reference - the invoice number appears in the transaction text. One
   transaction may pay several invoices; one invoice may be paid by several
   transactions (partial payments).
2. amount    - a transaction equals one invoice's open amount (same currency).
   Ambiguity is resolved by the party name, then by date; otherwise reviewed.
3. party     - the bill-to name appears in the transaction text: allocate as
   partial payments in date order.
4. split-sum - 2 or 3 leftover transactions sum to exactly one open invoice,
   and only one such combination exists.
Everything not allocated is reported; low-confidence matches go to Review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from itertools import combinations

from .models import Allocation, Invoice, Txn
from .parsing import money

ZERO = Decimal("0.00")
_STOP = {"ltd", "llc", "inc", "gmbh", "corp", "co", "company", "the", "and", "limited", "ooo", "too", "llp", "sa", "bv", "oy"}


@dataclass
class InvoiceStatus:
    invoice: Invoice
    paid: Decimal
    outstanding: Decimal
    status: str  # paid | partial | unpaid | overpaid
    days_overdue: int | None
    last_payment: date | None


@dataclass
class Result:
    statuses: list[InvoiceStatus]
    allocations: list[Allocation]
    ledger: list[dict]
    unmatched: list[dict]
    review: list[dict]
    warnings: list[str] = field(default_factory=list)


def _ccy_ok(a: str, b: str) -> bool:
    return not a or not b or a == b


def _ref_pattern(number: str) -> re.Pattern | None:
    chunks = re.findall(r"[A-Za-z0-9]+", number)
    if not chunks or len("".join(chunks)) < 3:
        return None
    body = r"[\W_]*".join(re.escape(c) for c in chunks)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])", re.I)


def _party_tokens(party: str) -> list[str]:
    toks = [t for t in re.findall(r"[^\W\d_]{3,}|\d{4,}", party.lower()) if t not in _STOP]
    return toks


def _party_hit(party: str, text: str) -> bool:
    toks = _party_tokens(party)
    if not toks:
        return False
    low = text.lower()
    return sum(t in low for t in toks) >= min(2, len(toks))


def reconcile(invoices: list[Invoice], txns: list[Txn], direction: str = "in",
              tolerance: Decimal = Decimal("0.01"), window_days: int = 120,
              as_of: date | None = None) -> Result:
    sign = 1 if direction == "in" else -1
    as_of = as_of or date.today()
    pool = []
    other = []
    for t in txns:
        v = money(t.amount * sign)
        (pool if v > 0 else other).append((t, v))
    remaining: dict[str, Decimal] = {t.id: v for t, v in pool}
    tx_by_id = {t.id: t for t, _ in pool}
    open_amt: dict[str, Decimal] = {i.number: money(i.amount) for i in invoices}
    inv_by_no = {i.number: i for i in invoices}
    allocs: list[Allocation] = []
    review: list[dict] = []

    def allocate(t: Txn, inv: Invoice, amount: Decimal, method: str, conf: str, note: str = "") -> None:
        amount = money(amount)
        if amount <= 0:
            return
        remaining[t.id] -= amount
        open_amt[inv.number] -= amount
        allocs.append(Allocation(t.id, inv.number, amount, method, conf, note))
        if conf != "high":
            review.append({"kind": "match to confirm", "txn": t.id, "invoice": inv.number,
                           "detail": f"{method} match of {amount} {inv.currency or t.currency}; please confirm. {note}".strip()})

    def is_open(inv: Invoice) -> bool:
        return open_amt[inv.number] > tolerance

    def in_window(t: Txn, inv: Invoice) -> bool:
        if not t.date or not inv.date:
            return True
        delta = (t.date - inv.date).days
        return -7 <= delta <= window_days

    # stage 1: reference
    patterns = {i.number: _ref_pattern(i.number) for i in invoices}
    for t, _v in sorted(pool, key=lambda p: (p[0].date or date.min)):
        hits = [inv for inv in invoices if patterns[inv.number] and patterns[inv.number].search(t.text)]
        hits.sort(key=lambda i: (i.date or date.max, i.number))
        ok = [inv for inv in hits if _ccy_ok(inv.currency, t.currency)]
        for inv in hits:
            if inv not in ok:
                review.append({"kind": "currency mismatch", "txn": t.id, "invoice": inv.number,
                               "detail": f"transaction is {t.currency}, invoice is {inv.currency}; not matched"})
        if not ok:
            continue
        if len(ok) == 1:
            inv = ok[0]
            take = remaining[t.id]  # an explicit reference takes everything, even an overpayment
            note = ""
            if take - max(open_amt[inv.number], ZERO) > tolerance:
                note = f"overpayment of {money(take - max(open_amt[inv.number], ZERO))}"
                review.append({"kind": "overpayment", "txn": t.id, "invoice": inv.number, "detail": note})
            allocate(t, inv, take, "reference", "high", note)
        else:
            for inv in ok:
                if remaining[t.id] <= tolerance:
                    break
                allocate(t, inv, min(remaining[t.id], max(open_amt[inv.number], ZERO)), "reference", "high")
            if remaining[t.id] > tolerance:
                review.append({"kind": "unallocated remainder", "txn": t.id, "invoice": ", ".join(i.number for i in ok),
                               "detail": f"{money(remaining[t.id])} left after paying the referenced invoices"})

    # stage 2: exact amount
    for t, _v in sorted(pool, key=lambda p: (p[0].date or date.min)):
        rem = remaining[t.id]
        if rem <= tolerance:
            continue
        cands = [i for i in invoices if is_open(i) and _ccy_ok(i.currency, t.currency)
                 and abs(open_amt[i.number] - rem) <= tolerance and in_window(t, i)]
        if not cands:
            continue
        with_party = [i for i in cands if _party_hit(i.party, t.text)]
        if len(with_party) == 1:
            allocate(t, with_party[0], rem, "amount", "high", "amount and party name agree")
        elif len(cands) == 1:
            allocate(t, cands[0], rem, "amount", "medium", "amount equal; no reference or party in the text")
        else:
            pick = min(cands, key=lambda i: abs(((t.date or date.min) - (i.date or date.min)).days))
            allocate(t, pick, rem, "amount", "low",
                     f"{len(cands)} open invoices have this amount ({', '.join(i.number for i in cands)}); took the closest date")

    # stage 3: party name, partial payments in date order
    for inv in sorted(invoices, key=lambda i: (i.date or date.max, i.number)):
        if not is_open(inv) or not _party_tokens(inv.party):
            continue
        for t, _v in sorted(pool, key=lambda p: (p[0].date or date.min)):
            if not is_open(inv):
                break
            rem = remaining[t.id]
            if rem <= tolerance or not _ccy_ok(inv.currency, t.currency) or not in_window(t, inv):
                continue
            if _party_hit(inv.party, t.text):
                allocate(t, inv, min(rem, open_amt[inv.number]), "party", "medium", "matched on the customer name only")

    # stage 4: split-sum
    free = [t for t, _ in pool if remaining[t.id] > tolerance]
    if len(free) <= 40:
        for inv in sorted(invoices, key=lambda i: (i.date or date.max, i.number)):
            if not is_open(inv):
                continue
            target = open_amt[inv.number]
            usable = [t for t in free if remaining[t.id] > tolerance and _ccy_ok(inv.currency, t.currency) and in_window(t, inv)]
            found = []
            for k in (2, 3):
                found = [c for c in combinations(usable, k) if abs(sum(remaining[x.id] for x in c) - target) <= tolerance]
                if found:
                    break
            if len(found) == 1:
                for t in found[0]:
                    allocate(t, inv, remaining[t.id], "split-sum", "low",
                             f"{len(found[0])} transactions add up to the invoice")

    # unmatched, hints, duplicates
    unmatched = []
    for t, v in pool:
        if remaining[t.id] > tolerance:
            unmatched.append({"txn": t, "amount": money(remaining[t.id]), "note": "partly allocated" if remaining[t.id] != v else ""})
    for t, v in other:
        unmatched.append({"txn": t, "amount": money(t.amount), "note": "other direction (not matched)"})
    for u in unmatched:
        t = u["txn"]
        if u["note"] == "other direction (not matched)":
            continue
        for inv in invoices:
            if is_open(inv) and inv.currency and t.currency and inv.currency != t.currency \
                    and abs(open_amt[inv.number] - u["amount"]) <= tolerance:
                review.append({"kind": "currency mismatch", "txn": t.id, "invoice": inv.number,
                               "detail": f"amount equals open invoice but currencies differ ({t.currency} vs {inv.currency})"})
    seen: dict[tuple, str] = {}
    for t, v in pool:
        key = (t.date, v, t.text.lower())
        if key in seen:
            review.append({"kind": "possible duplicate", "txn": t.id, "invoice": "",
                           "detail": f"same date, amount and text as {seen[key]}"})
        else:
            seen[key] = t.id

    # statuses + ledger (running outstanding per invoice)
    statuses = []
    per_inv: dict[str, list[Allocation]] = {}
    for a in allocs:
        per_inv.setdefault(a.invoice, []).append(a)
    ledger = []
    for inv in invoices:
        total = money(inv.amount)
        running = total
        rows = sorted(per_inv.get(inv.number, []), key=lambda a: (tx_by_id[a.txn_id].date or date.min, a.txn_id))
        for a in rows:
            running = money(running - a.amount)
            t = tx_by_id[a.txn_id]
            ledger.append({"invoice": inv.number, "party": inv.party, "txn": t.id, "date": t.date, "currency": t.currency or inv.currency,
                           "txn_amount": money(t.amount * sign), "allocated": a.amount, "outstanding_after": running,
                           "method": a.method, "confidence": a.confidence, "note": a.note})
        paid = money(sum((a.amount for a in rows), ZERO))
        outstanding = money(total - paid)
        if outstanding < -tolerance:
            status = "overpaid"
        elif outstanding <= tolerance:
            status = "paid"
        elif paid > tolerance:
            status = "partial"
        else:
            status = "unpaid"
        overdue = None
        if inv.due and status in ("unpaid", "partial") and inv.due < as_of:
            overdue = (as_of - inv.due).days
        last = max((tx_by_id[a.txn_id].date for a in rows if tx_by_id[a.txn_id].date), default=None)
        statuses.append(InvoiceStatus(inv, paid, outstanding, status, overdue, last))
    return Result(statuses, allocs, ledger, unmatched, review)
