from datetime import date
from decimal import Decimal

from conftest import D, inv, txn
from recon_kit.matcher import reconcile

AS_OF = date(2026, 12, 1)


def status(result, number):
    return next(s for s in result.statuses if s.invoice.number == number)


def test_reference_match_full_payment():
    r = reconcile([inv("INV-1", 100)], [txn(100, "Payment INV-1")], as_of=AS_OF)
    s = status(r, "INV-1")
    assert s.status == "paid" and s.outstanding == 0
    assert r.allocations[0].method == "reference" and r.allocations[0].confidence == "high"


def test_reference_is_not_a_substring_match():
    r = reconcile([inv("INV-1", 100), inv("INV-12", 55)], [txn(55, "Payment INV-12")], as_of=AS_OF)
    assert status(r, "INV-1").status == "unpaid"
    assert status(r, "INV-12").status == "paid"


def test_reference_tolerates_separators():
    r = reconcile([inv("INV-1003", 800, ccy="EUR")], [txn(800, "RE INV 1003 thanks", ccy="EUR")], as_of=AS_OF)
    assert status(r, "INV-1003").status == "paid"


def test_partial_payments_build_a_ledger():
    inv1 = inv("INV-1", 1000, "Acme Trading LLC")
    r = reconcile([inv1], [
        txn(400, "INV-1 first part", d=date(2026, 10, 5)),
        txn(350, "ACME TRADING second", d=date(2026, 10, 20)),
    ], as_of=AS_OF)
    s = status(r, "INV-1")
    assert s.status == "partial" and s.paid == D(750) and s.outstanding == D(250)
    assert [row["outstanding_after"] for row in r.ledger] == [D(600), D(250)]


def test_one_payment_for_two_invoices():
    r = reconcile([inv("AB-101", 100, d=date(2026, 9, 1)), inv("AB-102", 50, d=date(2026, 9, 5))],
                  [txn(150, "Pay AB-101 and AB-102")], as_of=AS_OF)
    assert status(r, "AB-101").status == "paid" and status(r, "AB-102").status == "paid"
    assert len(r.allocations) == 2


def test_overpayment_is_flagged():
    r = reconcile([inv("INV-1", 100)], [txn(130, "INV-1")], as_of=AS_OF)
    s = status(r, "INV-1")
    assert s.status == "overpaid" and s.outstanding == D(-30)
    assert any(x["kind"] == "overpayment" for x in r.review)


def test_amount_only_match_is_medium_and_reviewed():
    r = reconcile([inv("X-1", 321.45)], [txn(321.45, "transfer")], as_of=AS_OF)
    assert r.allocations[0].method == "amount" and r.allocations[0].confidence == "medium"
    assert any(x["kind"] == "match to confirm" for x in r.review)


def test_ambiguous_amount_prefers_party_name():
    invoices = [inv("X-1", 100, "Acme Trading"), inv("X-2", 100, "Birch Studio")]
    r = reconcile(invoices, [txn(100, "BIRCH STUDIO payment")], as_of=AS_OF)
    assert status(r, "X-2").status == "paid" and status(r, "X-1").status == "unpaid"
    assert r.allocations[0].confidence == "high"


def test_ambiguous_amount_without_hint_is_low_confidence():
    invoices = [inv("X-1", 100, d=date(2026, 10, 1)), inv("X-2", 100, d=date(2026, 10, 9))]
    r = reconcile(invoices, [txn(100, "transfer", d=date(2026, 10, 10))], as_of=AS_OF)
    assert status(r, "X-2").status == "paid"
    assert r.allocations[0].confidence == "low"


def test_split_sum_unique_combination():
    r = reconcile([inv("S-1", 300)], [txn(100, "a"), txn(200, "b"), txn(55, "c")], as_of=AS_OF)
    assert status(r, "S-1").status == "paid"
    assert {a.method for a in r.allocations} == {"split-sum"}


def test_split_sum_ambiguous_is_left_alone():
    r = reconcile([inv("S-1", 300)], [txn(100, "a"), txn(200, "b"), txn(150, "c"), txn(150, "d")], as_of=AS_OF)
    assert status(r, "S-1").status == "unpaid"


def test_currency_never_crosses_silently():
    r = reconcile([inv("INV-1", 100, ccy="EUR")], [txn(100, "INV-1", ccy="USD")], as_of=AS_OF)
    assert status(r, "INV-1").status == "unpaid"
    assert any(x["kind"] == "currency mismatch" for x in r.review)


def test_currency_hint_on_equal_amount_without_reference():
    r = reconcile([inv("INV-1", 100, ccy="EUR")], [txn(100, "transfer", ccy="USD")], as_of=AS_OF)
    assert any(x["kind"] == "currency mismatch" for x in r.review)
    assert len(r.unmatched) == 1


def test_missing_currency_is_compatible():
    r = reconcile([inv("INV-1", 100, ccy="")], [txn(100, "INV-1", ccy="USD")], as_of=AS_OF)
    assert status(r, "INV-1").status == "paid"


def test_outgoing_direction_matches_supplier_invoices():
    r = reconcile([inv("BILL-7", 80)], [txn(-80, "pay BILL-7"), txn(500, "customer")], direction="out", as_of=AS_OF)
    assert status(r, "BILL-7").status == "paid"
    assert any(u["note"].startswith("other direction") for u in r.unmatched)


def test_overdue_days_only_for_unpaid_or_partial():
    invs = [inv("INV-A", 10, due=date(2026, 11, 1)), inv("INV-B", 10, due=date(2026, 11, 1))]
    r = reconcile(invs, [txn(10, "INV-B")], as_of=AS_OF)
    assert status(r, "INV-A").days_overdue == 30
    assert status(r, "INV-B").days_overdue is None


def test_duplicate_transactions_are_flagged_not_dropped():
    r = reconcile([inv("INV-1", 50)], [txn(50, "INV-1"), txn(50, "INV-1")], as_of=AS_OF)
    assert any(x["kind"] == "possible duplicate" for x in r.review)
    assert status(r, "INV-1").status == "overpaid"


def test_payment_before_window_is_not_matched_by_amount():
    r = reconcile([inv("X-1", 100, d=date(2026, 10, 1))], [txn(100, "x", d=date(2025, 1, 1))], as_of=AS_OF)
    assert status(r, "X-1").status == "unpaid"


def test_tolerance():
    r = reconcile([inv("X-1", 100)], [txn(99.995, "X-1")], tolerance=Decimal("0.01"), as_of=AS_OF)
    assert status(r, "X-1").status == "paid"


def test_reference_matches_compact_and_lowercase_forms():
    for text in ("inv1003", "INV 1003", "inv-1003 thanks", "ref:INV/1003"):
        r = reconcile([inv("INV-1003", 100)], [txn(100, text)], as_of=AS_OF)
        assert r.allocations[0].method == "reference", text
