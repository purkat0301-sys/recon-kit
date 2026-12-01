> **Need to know which invoices are paid, partly paid or still open, without matching bank lines by hand? Start here.**
> recon-kit matches bank transactions to invoices on your own machine and explains every match.

<div align="center">

# recon-kit

**Bank-to-invoice reconciliation with a partial-payment ledger, from CSV or PDF, into one Excel workbook.**

[![CI](https://github.com/purkat0301-sys/recon-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/recon-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)

<img src="docs/ledger.png" alt="Ledger sheet of recon.xlsx" width="900">

<sub>The <b>Ledger</b> sheet of <code>recon.xlsx</code>, produced from the fictional files in <a href="examples">examples/</a>.</sub>

</div>

---

## Why

Customers pay late, pay in parts, pay two invoices at once, or forget the invoice number. Matching that by eye in a spreadsheet takes hours and mistakes are silent.
recon-kit does the matching, keeps a running **outstanding balance per invoice**, and puts everything it is not sure about on a **Review** sheet.

## Features

- 📥 **Inputs**: bank statements as **CSV or text-layer PDF**; invoices as a **CSV list and/or invoice PDFs**
- 🧠 **Four matching rules**: invoice number in the payment text, exact amount, customer name, unique split-sum; each match says *why* and *how sure*
- 🧮 **Partial payments**: one invoice paid in several transactions, one transaction paying several invoices, outstanding after each payment
- 💱 **Currency-aware**: never matches across currencies; same amount in another currency goes to Review
- ♻️ **Overlapping exports**: a row repeated in a later bank file (e.g. October and October-November exports) is counted once
- 🔎 **Review sheet**: uncertain matches, overpayments, possible duplicate transactions, currency mismatches, skipped lines
- 🧾 **Smart CSV reading**: English, Russian, German, Turkish and Chinese headers, `, ; tab |` delimiters, UTF-8 / cp1251, bank preamble lines skipped, debit/credit or signed amounts
- 📊 **Output**: `recon.xlsx` (Summary, Invoices, Ledger, Unmatched, Review) plus optional CSVs
- 🔒 **Local only**: no network calls

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/recon-kit
recon-kit --bank statement.csv --invoices invoices.csv --out recon.xlsx
```

Real run on the bundled examples:

<img src="docs/demo.png" alt="recon-kit terminal output" width="900">

<img src="docs/invoices.png" alt="Invoices sheet with paid and partial status" width="700">

## How it works

```mermaid
flowchart LR
    A[bank CSV / PDF] --> C[normalize: dates, amounts,<br/>currency, party text]
    B[invoice CSV / PDF] --> C
    C --> D[1 reference]
    D --> E[2 amount]
    E --> F[3 party name]
    F --> G[4 split-sum]
    G --> H[allocation ledger]
    H --> I[recon.xlsx: Summary, Invoices,<br/>Ledger, Unmatched, Review]
```

### Matching rules, in order

1. **reference**: the invoice number is in the payment text (`INV-1003`, `INV 1003`, `inv1003` all match; `INV-1` does not match inside `INV-12`). Confidence high. An explicit reference takes the whole payment, so an overpayment shows up as `overpaid`.
2. **amount**: payment equals one invoice's open amount. High if the customer name agrees, medium if it is the only candidate, low if several invoices have the same amount (closest date is taken, and it is listed under Review).
3. **party**: the customer name is in the payment text; allocated as partial payments, oldest first. Medium.
4. **split-sum**: two or three leftover payments add up to one open invoice and only one such combination exists. Low.

Anything uncertain lands on the **Review** sheet: matches to confirm, overpayments, possible duplicate transactions (same date, amount and text), currency mismatches, lines skipped by the readers.

| Option | Meaning |
|---|---|
| `--direction in\|out` | `in`: customer payments against your invoices (default). `out`: payments you made against supplier bills |
| `--default-currency USD` | used where a file has no currency |
| `--decimal . \| ,` | force the decimal mark (otherwise guessed; a lone `1.234` is read as 1.234, a lone `1,234` as 1234) |
| `--tolerance 0.01`, `--window-days 120` | amount tolerance; how long after an invoice a payment may arrive |
| `--map-bank 'date=Booked,amount=Amt'`, `--map-invoice 'number=Doc No,amount=Gross'` | column names for exports with unusual headers |
| `--as-of YYYY-MM-DD` | date for "days overdue" (default today) |
| `--keep-overlaps` | keep rows that repeat across bank files (by default a later file's copy is dropped and listed on Review) |

CSV columns are detected by common English, Russian, German, Turkish and Chinese header names (Chinese files must be UTF-8; GBK is not detected yet), delimiter (`, ; tab |`) and encoding (UTF-8, cp1251) are detected, and banks' preamble lines before the header are skipped. Debit/credit columns or one signed amount column both work.

## Compared with tiedout

Inspired by [GillMacedo/tiedout](https://github.com/GillMacedo/tiedout) (MIT), a small local matcher whose README lists CSV-only input, no partial-payment tracking and no currency handling as its limits. recon-kit is written from scratch.

| | recon-kit | tiedout |
|---|---|---|
| Bank input | CSV + text-layer PDF | CSV |
| Invoice input | CSV + invoice PDFs | CSV |
| Partial payments ledger | ✅ | listed as a limit |
| Currency handling | ✅ per-currency, mismatch review | listed as a limit |
| Match explanations + confidence | ✅ | see project |
| Excel workbook output | ✅ 5 sheets | see project |

## FAQ

**Is this accounting software?** No. It is a matching assistant. Review medium and low confidence rows before you post anything to your books.

**Does it remember matches between runs?** Not yet. Give it all open invoices and the payments you want considered.

**My bank's CSV is not recognized.** Use `--map-bank 'date=...,amount=...'`, or clean it first with [csv-rescue](https://github.com/purkat0301-sys/csv-rescue).

## Limitations

- **PDF means a text layer.** Scanned statements have no text and are reported as unreadable; there is no OCR in this project. Statement PDFs are read in two steps. First the table reader from [invoice-pdf-extractor](https://github.com/purkat0301-sys/invoice-pdf-extractor) looks for a header row (English, Russian or Kazakh) with debit / credit or amount and balance columns, takes the direction from the column, and warns when the printed balances do not chain. If there is no such header, the PDF is read one transaction per line as `date  description  amount [balance]`, with the amount signed (minus, parentheses, or CR/DR), and the reader warns when lines look like debits but are unsigned. The table reader is checked on 20 synthetic statements written by the author (433 of 433 rows right, against 253 of 433 for the line reader alone); it has not been measured on real bank PDFs, and its sister project's held-out result on unfamiliar invoices is low, so check the warnings. Multi-line descriptions are joined only in the table reader.
- Only tested on small, **fictional** examples and the unit tests in `tests/`. It has not been tried on real bank exports from specific banks; expect to need `--map-bank` or a CSV clean-up for some.
- No currency conversion and no exchange-rate table yet (see ROADMAP).
- Matching state is not kept between runs: give it all payments and invoices you want considered, or run it on the open invoices.
- Matching is heuristic. Review medium and low rows before posting anything to your books. This is not accounting, tax or audit software.
- Numbers use `Decimal`; amounts are rounded to 0.01. Currencies with no decimals or three decimals are not treated specially.

## Roadmap

See [ROADMAP.md](ROADMAP.md). History: [CHANGELOG.md](CHANGELOG.md).

## Related tools

- [invoice-pdf-extractor](https://github.com/purkat0301-sys/invoice-pdf-extractor): turn invoice and statement PDFs into rows first.
- [csv-rescue](https://github.com/purkat0301-sys/csv-rescue): fix broken encodings, decimal commas and title rows in bank exports.
- Get the spreadsheet: the paid *[Invoice & Payment Reconciliation Workbook](https://purkat.gumroad.com/l/bxrtlz)* ($5.99). Built and tested in LibreOffice; not yet opened in real Excel or Google Sheets. It uses `MAXIFS` (Excel 2019/365). Also in the [set of 3](https://purkat.gumroad.com/l/klgdrt) ($18.99). This tool is free and complete without it.

## Contributing

Issues and pull requests are welcome. `pip install -e '.[dev]' && pytest`; `python scripts/make_examples.py` regenerates `examples/`.

## License

[MIT](LICENSE)
