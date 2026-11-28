# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/). Dates are Asia/Shanghai.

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
