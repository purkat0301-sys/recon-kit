# Roadmap

The aim is one meaningful update per week. Plans can change; nothing here is promised until it is in the CHANGELOG.

## Week 1 - v0.1.0 (done)
CSV and text-layer PDF input, matching with reasons, partial-payment ledger, currency field, Excel output, tests, CI.

## Week 2 - real-world statement formats (v0.2.0, done 2026-11-30)
Done: PDF statements with separate debit/credit columns and multi-line descriptions (table reader); CSV header names in German, Turkish and Chinese; rows repeated across overlapping bank files are dropped before matching (`--keep-overlaps` to keep them).
Still open: collect anonymised, user-supplied statement layouts through issues; GBK-encoded Chinese CSV exports (today: save as UTF-8 first).

## Week 3 - currency and carry-over
Optional user-supplied exchange-rate table (CSV, you provide the rates) so a payment in another currency can be matched with a stated rate and a tolerance. `--state` file so open invoices and partial payments carry over between monthly runs.

## Week 4 - integrations
A small MCP server wrapping the same engine (tools: load files, reconcile, explain a match). Example workflow with invoice-pdf-extractor output as input. Release 0.2.0.

## Not planned
OCR, bank connections, posting to accounting systems.
