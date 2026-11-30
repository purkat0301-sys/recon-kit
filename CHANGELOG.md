# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/). Dates are Asia/Shanghai.

## [Unreleased]

## [0.2.0] - 2026-11-30

### Added
- Overlapping bank exports: when the same row (same date, signed amount, currency and description text) appears in a later bank file, the copy is dropped before matching, so a payment is no longer counted twice when, for example, an October file and an October-November file are both given. Identical rows inside one file are still kept (they can be two real payments). Each dropped copy is listed on the Review sheet. `--keep-overlaps` turns this off.
- Transaction ids that repeat across files (from a bank "id" column) are renamed to `<file>:<id>` instead of colliding in the ledger.
- CSV header names in German (e.g. Buchungstag, Verwendungszweck, Soll / Haben, Betrag, Währung), Turkish (e.g. İşlem Tarihi, Açıklama, Tutar, Borç / Alacak, Para Birimi) and Chinese (e.g. 交易日期, 摘要, 支出 / 收入, 金额, 币种). Turkish dotted capital I in headers is matched correctly.
- 8 new tests (70 in total).

### Changed
- PDF bank statements: a column-aware table reader from invoice-pdf-extractor v0.3.0 runs first (debit / credit or amount + balance columns, Russian / Kazakh / English headers, balance chain check as a warning). Statements without a table header fall back to the previous one-line reader. On 20 synthetic statements: 433 / 433 rows right (date and signed amount), previously 253 / 433. The 54 existing tests pass unchanged; 8 new tests cover the table reader.
- New dependency: invoice-pdf-extractor, pinned to the commit of the v0.3.0 tag (ac9b0d5).
- CI and dependencies: GitHub Actions are pinned to commit SHAs, git installs in CI and git dependencies are pinned to commit SHAs, and third-party Python packages are installed with `constraints-ci.txt` (exact versions, regenerated with `uv pip compile`). No code change.
- invoice-pdf-extractor dependency bumped from the v0.3.0 tag (ac9b0d5) to current main (004e651, which includes v0.6.0). The statement table reader API used here is unchanged; all tests re-run.

## [0.1.0] - unreleased

### Added
- CSV bank statements (auto-detected columns, delimiters, encodings; debit/credit or signed amount).
- Text-layer PDF bank statements and invoice PDFs.
- Invoice lists in CSV.
- Matching by reference, amount, customer name and unique split-sum, with a stated reason and confidence for every match.
- Partial-payment ledger with outstanding balance after each payment; statuses paid / partial / unpaid / overpaid; days overdue.
- Currency on every record; no cross-currency matches; currency-mismatch hints.
- Review list: matches to confirm, overpayments, possible duplicates, reader warnings.
- Excel workbook (Summary, Invoices, Ledger, Unmatched, Review) and CSV export; text cells can never run as formulas.
- `--direction out` for supplier payments.
- GitHub Actions test workflow (Python 3.10-3.12).
