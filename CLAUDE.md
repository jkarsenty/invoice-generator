# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Commands, rules and conventions are in AGENTS.md:

@AGENTS.md

## Architecture

`invoice new` is one pipeline in `invoice/cli.py`; the other modules are its steps:

```text
text -> mail.parse_mail -> client (SIREN, else asked) -> _complete (missing date, quantity, price)
     -> core.totals + check against the mail's total -> _pick_number -> confirmation
     -> core.build_record -> pdf.render -> data.save_client / save_invoice
```

What is not obvious from a single file:

- **`None` means "ask".** The parser never guesses: an unread field stays `None`, and `_ask` turns it into a question, or into an error naming the gap when no terminal is reachable (ADR-003).
- **`_ask` is the only way to ask.** It loops on the `ValueError` raised by a `parse` function; `_option` runs the same parsers on command-line options and raises `InvoiceError`, the only exception shown to the user.
- **`_has_terminal` reopens `/dev/tty`**, because stdin is the mail in `pbpaste | invoice new`. Tests replace this function.
- **Numbering works on series, not on file names** (`core._series`): per client up to 2026, global per year from 2027. Two different numbers can therefore conflict (ADR-002).
- **A record is self-contained**: issuer and client are copied into `invoices/<NUMERO>.json`, and `invoice pdf` reads nothing else (ADR-004).
- **One page**: `pdf.render` lays out on a larger page and zooms back to A4, from 100 % down to 50 %. `templates/invoice.html` receives `scale` for this.
- **`invoice inbox` runs the same `_create` as `invoice new`**, once per billing. `inbox.pending` returns texts, one per billing found in a thread; done ones are remembered by a hash of their parsed lines and total, so a quoted or re-forwarded billing never comes back. `Gmail` is the only class touching the network.
- **Qonto import assumes duplicates are possible**: `qonto.send` writes the state `en cours` before calling, so a lost answer leads to a question, never to a silent retry. Unread fields give `à vérifier`, rechecked on every run.
