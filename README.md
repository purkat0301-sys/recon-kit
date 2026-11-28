# recon-kit

Match bank transactions to invoices on your own machine and get an Excel workbook with a **partial-payment ledger**.

- Input: bank statements as **CSV or text-layer PDF**, invoices as a **CSV list and/or invoice PDFs**.
- Matching: invoice number in the payment text, exact amount, customer name, or a unique group of payments that adds up. Every match says *why* it was made and how sure it is.
- Partial payments: one invoice can be paid in several transactions, one transaction can pay several invoices; the ledger shows what is still outstanding after each payment.
- Currency: every transaction and invoice carries a currency. A payment is never matched across currencies; an equal amount in another currency is flagged for review instead. No conversion is done.
- Output: `recon.xlsx` (Summary, Invoices, Ledger, Unmatched, Review) and optional CSVs. Nothing leaves your computer; there are no network calls.

The idea of a small local bank-vs-invoice matcher was inspired by [GillMacedo/tiedout](https://github.com/GillMacedo/tiedout) (MIT), whose own README lists CSV-only input, no tracking of partial payments across runs and no currency handling as limits. recon-kit is a clean-room, from-scratch implementation: no code was copied from it.

## Install

```bash
git clone https://github.com/purkat0301-sys/recon-kit   # repository is being published; see the Status section
cd recon-kit
python -m pip install .
```

Python 3.10+. Dependencies: `pypdf`, `openpyxl`.

## Use

```bash
recon-kit --bank examples/bank_october.csv examples/bank_november.pdf \
          --invoices examples/invoices.csv examples/invoice_INV-1006.pdf \
          --out recon.xlsx --csv-dir out/ --as-of 2026-11-29
```

Output of that exact command on the bundled (fictional) examples:

```
6 invoices, 11 transactions -> recon.xlsx
  paid: 5, partial: 1, unpaid: 0, overpaid: 0
  unmatched transactions: 3, items to review: 3 (see the Review sheet)
```

| Option | Meaning |
|---|---|
| `--direction in\|out` | `in`: customer payments against your invoices (default). `out`: payments you made against supplier bills |
| `--default-currency USD` | used where a file has no currency |
| `--decimal . \| ,` | force the decimal mark (otherwise guessed; a lone `1.234` is read as 1.234, a lone `1,234` as 1234) |
| `--tolerance 0.01`, `--window-days 120` | amount tolerance; how long after an invoice a payment may arrive |
| `--map-bank 'date=Booked,amount=Amt'`, `--map-invoice 'number=Doc No,amount=Gross'` | column names for exports with unusual headers |
| `--as-of YYYY-MM-DD` | date for "days overdue" (default today) |

CSV columns are detected by common English and Russian header names, delimiter (`, ; tab |`) and encoding (UTF-8, cp1251) are detected, and banks' preamble lines before the header are skipped. Debit/credit columns or one signed amount column both work.

## How matching works

1. **reference**: the invoice number is in the payment text (`INV-1003`, `INV 1003`, `inv1003` all match; `INV-1` does not match inside `INV-12`). Confidence high. An explicit reference takes the whole payment, so an overpayment shows up as `overpaid`.
2. **amount**: payment equals one invoice's open amount. High if the customer name agrees, medium if it is the only candidate, low if several invoices have the same amount (closest date is taken, and it is listed under Review).
3. **party**: the customer name is in the payment text; allocated as partial payments, oldest first. Medium.
4. **split-sum**: two or three leftover payments add up to one open invoice and only one such combination exists. Low.

Anything uncertain lands on the **Review** sheet: matches to confirm, overpayments, possible duplicate transactions (same date, amount and text), currency mismatches, lines skipped by the readers.

## Limitations (please read)

- **PDF means a text layer.** Scanned statements have no text and are reported as unreadable; there is no OCR in this project. Statement PDFs are read one transaction per line as `date  description  amount [balance]`, with the amount signed (minus, parentheses, or CR/DR). Statements with separate debit and credit *columns* are not understood in PDF form (the reader warns when lines look like debits but are unsigned); use a CSV export for those. Multi-line descriptions are not joined.
- Only tested on small, **fictional** examples and the unit tests in `tests/`. It has not been tried on real bank exports from specific banks; expect to need `--map-bank` or a CSV clean-up for some.
- No currency conversion and no exchange-rate table yet (see ROADMAP).
- Matching state is not kept between runs: give it all payments and invoices you want considered, or run it on the open invoices.
- Matching is heuristic. Review medium and low rows before posting anything to your books. This is not accounting, tax or audit software.
- Numbers use `Decimal`; amounts are rounded to 0.01. Currencies with no decimals or three decimals are not treated specially.

## Develop

```bash
python -m pip install -e '.[dev]'
python -m pytest
python scripts/make_examples.py    # regenerate examples/
```

CI (GitHub Actions) runs the tests on Python 3.10, 3.11 and 3.12 for every push and pull request.

## Status

Version 0.1.0. Weekly plan: [ROADMAP.md](ROADMAP.md). History: [CHANGELOG.md](CHANGELOG.md).

## Related

- [invoice-pdf-extractor](https://github.com/purkat0301-sys/invoice-pdf-extractor): turns invoice and bank-statement PDFs into CSV/Excel/JSON (same author; being published at the same time).
- Spreadsheet version for people who prefer Excel formulas: *Invoice & Payment Reconciliation Workbook*, $6.99 on Gumroad: https://purkat.gumroad.com/l/bxrtlz

## License

MIT, see [LICENSE](LICENSE).
