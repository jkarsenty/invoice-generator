# Repository Guidelines

Python 3.11 CLI that turns a pasted billing mail into a one-page A4 invoice PDF. Commands: `invoice new`, `invoice list`, `invoice pdf`, `invoice inbox`, `invoice qonto`. Documentation, messages and code comments are in French.

## Structure

- `bin/invoice`: entry point (runs `python -m invoice.cli`, sets the WeasyPrint library path on macOS).
- `invoice/`: `mail.py` (text parsing), `core.py` (business rules), `data.py` (JSON files and validation), `pdf.py` (rendering), `cli.py` (questions and flow), `inbox.py` (reads forwarded mails), `qonto.py` (imports PDFs into Qonto).
- `templates/`: invoice HTML/CSS.
- `plugin/`: Claude Code plugin `invoice-maker`, listed by `.claude-plugin/marketplace.json`. The skill must hold no business rules.
- `docs/`: `PRD.md` (product), `specs/` (behaviour), `adr/` (decisions; never edited, superseded by a new one), `ROADMAP.md` (next steps), `qonto.md` (future work).
- `config/`, `clients/`, `invoices/`: only `*.example.json` is tracked.

## Commands

- `uv run pytest`: test suite. On macOS prefix with `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`, otherwise the real PDF tests are skipped.
- `uv run pytest tests/test_cli.py::test_manual_entry`: a single test.
- `uvx ruff check .`: lint.
- `INVOICE_DATA_DIR=/some/dir bin/invoice ...`: run against another data directory. Use it for any manual trial, never the real data.
- `claude plugin validate ./plugin` and `claude plugin validate .`: check the plugin.

## Rules

- `mail.py` and `core.py` do no I/O; `cli.py` holds no calculation.
- No client-specific rule in the parser: prices always come from the client file.
- Nothing is written before the final confirmation. `--yes` never overwrites an invoice.
- The mailbox is read-only and the tool sends no mail; questions and confirmation happen in the terminal (ADR-006).
- Qonto: only list, import and read, never send or delete. Never use the real session: tests use a fake `qonto` program and a local server; the real program may only run with `QONTO_CLI_BASE_URL` set to a local server and a fake token (ADR-007).
- Rounding rules must not change: totals of past invoices are recomputed, not stored (ADR-004).
- Behaviour changes update the SPEC; a changed decision gets a new ADR.
- Replace superseded code and docs, do not keep both.

## Tests

Use the `invoice` fixture for CLI flows: `answers=[...]` simulates a terminal, no `answers` means none is reachable. It stubs the PDF; real rendering belongs in `test_pdf.py`. Reference mails live in `tests/mails.py`, anonymized. `tests/fake_gmail.py` is a local IMAP server: never test against a real mailbox.

## Commits

Short Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `refactor:`, `chore:`), imperative mood.

## Confidentiality

Never commit real issuer or client data, invoices, logos, PDFs or `privacy/`, including inside tests and docs.
