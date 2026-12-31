"""Commandes `invoice new`, `inbox`, `qonto`, `list` et `pdf` : questions, récapitulatif, enchaînement.

Une question n'est posée que si l'information manque. Sans terminal (agent, script), la valeur
proposée est prise et affichée ; s'il n'y en a pas, l'outil s'arrête en nommant ce qui manque.
Rien n'est écrit avant la confirmation finale.
"""

import functools
import re
import subprocess
import sys
import unicodedata
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from invoice import core, data, inbox, pdf, qonto
from invoice.data import InvoiceError
from invoice.mail import Line, Mail, parse_mail, parse_quantity

NEW_CLIENT = "nouveau"
UNIT_NAMES = {"hour": "heure", "day": "jour", "fixed": "forfait"}
QUANTITY = "Quantité (ex. 1,5h, 6j ou 1 forfait)"

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Crée une facture PDF à partir d'un mail collé ou d'une saisie à la main.",
)


def _error(message: object) -> None:
    typer.echo(f"Erreur: {message}", err=True)


def _guarded(command):
    """Affiche une erreur métier sur une ligne, code retour 1, sans trace Python."""

    @functools.wraps(command)
    def wrapper(*args, **kwargs):
        try:
            return command(*args, **kwargs)
        except InvoiceError as exc:
            _error(exc)
            raise typer.Exit(1) from None

    return wrapper


# ---------------------------------------------------------------- questions


def _has_terminal() -> bool:
    """Dit si l'on peut poser une question, en rebranchant le terminal après `pbpaste |`."""
    if sys.stdin.isatty():
        return True
    try:
        sys.stdin = open("/dev/tty", encoding="utf-8")  # noqa: SIM115 - reste ouvert
    except OSError:
        return False
    return True


def _ask(
    label: str,
    parse: Callable[[str], Any] = str,
    default: str | None = None,
    optional: bool = False,
    missing: str | None = None,
) -> Any:
    """Pose une question jusqu'à une réponse valide (`parse` lève ValueError sinon).

    `missing` décrit le manque : contexte affiché avant la question, ou erreur sans terminal.
    """
    if not _has_terminal():
        if default is None:
            raise InvoiceError(missing or f"information manquante : {label}")
        typer.echo(f"{label} : {default}")
        return parse(default)
    if missing:
        typer.echo(f"\n{missing}")
    while True:
        raw = typer.prompt(
            label, default=default or "", show_default=bool(default), prompt_suffix=" : "
        ).strip()
        if not raw and optional:
            return None
        try:
            if not raw:
                raise ValueError("une réponse est attendue")
            return parse(raw)
        except ValueError as exc:
            _error(exc)


def _yes_no(raw: str) -> bool:
    if raw.lower() not in ("o", "oui", "y", "yes", "n", "non", "no"):
        raise ValueError("répondez o ou n")
    return raw.lower()[0] in "oy"


def _price(raw: str) -> float:
    try:
        value = float(raw.replace(",", ".").replace(" ", ""))
    except ValueError:
        value = -1
    if not 0 <= value < float("inf"):
        raise ValueError(f"nombre positif attendu, pas '{raw}'")
    return value


def _vat_rate(raw: str) -> float:
    if (value := _price(raw)) > 100:
        raise ValueError("le taux va de 0 à 100")
    return value


def _quantity(raw: str) -> tuple[str, float]:
    found = parse_quantity(raw)
    if not found or found[0] is None:
        raise ValueError(f"quantité invalide '{raw}' : un nombre suivi de h, j ou forfait")
    return found


def _option(parse: Callable[[str], Any], raw: str | None) -> Any:
    """Valide une option de la ligne de commande avec les mêmes règles qu'une réponse."""
    try:
        return None if raw is None else parse(raw)
    except ValueError as exc:
        raise InvoiceError(exc) from None


# ---------------------------------------------------------------- étapes de `new`


def _read_text(file: Path | None) -> str | None:
    """Texte du mail : fichier, sinon entrée standard ; None si l'on doit saisir à la main."""
    try:
        if file:
            return file.read_text(encoding="utf-8")
        return None if sys.stdin.isatty() else sys.stdin.read()
    except (OSError, UnicodeDecodeError) as exc:
        raise InvoiceError(f"texte illisible : {exc}") from None


def _pick_client(mail: Mail, imposed: str | None) -> tuple[dict, bool]:
    """Rend le client et s'il vient d'être créé (donc reste à enregistrer)."""
    if imposed:
        return data.load_client(imposed), False
    clients, errors = data.list_clients()
    for error in errors:
        typer.echo(f"Avertissement: {error}", err=True)
    matches = [c for c in clients if mail.siren and c.get("siren", "").replace(" ", "") == mail.siren]
    if len(matches) == 1:
        return matches[0], False

    unknown = f"client inconnu (SIREN {mail.siren or 'absent'})"
    if not _has_terminal():
        raise InvoiceError(f"{unknown} : utilisez --client ou créez sa fiche dans clients/")
    ids = [c["id"] for c in clients]
    if not ids:
        return _new_client(mail.client_hint), True

    def choice(raw: str) -> str:
        if raw not in (*ids, NEW_CLIENT):
            raise ValueError(f"client '{raw}' inconnu")
        return raw

    # Un SIREN lu mais inconnu désigne un autre client : ne pas proposer celui qu'on a déjà.
    default = NEW_CLIENT if mail.siren and not matches else ids[0] if len(ids) == 1 else None
    picked = _ask(f"Client ({', '.join([*ids, NEW_CLIENT])})", choice, default,
                  missing=unknown if mail.lines else None)
    if picked == NEW_CLIENT:
        return _new_client(mail.client_hint), True
    return data.load_client(picked), False


def _new_client(hint: dict) -> dict:
    """Demande la fiche d'un client, préremplie avec ce que dit le mail."""
    typer.echo("\nNouveau client (Entrée passe un champ facultatif)")
    client = {}
    for key, label, optional in (
        ("name", "Nom", False),
        ("address", "Adresse", False),
        ("postal_code", "Code postal", False),
        ("city", "Ville", False),
        ("siren", "SIREN", True),
        ("vat_number", "N° TVA", True),
        ("einvoice_id", "ID facturation électronique", True),
    ):
        client[key] = _ask(label, default=hint.get(key), optional=optional)
    client["vat_rate"] = _ask("Taux de TVA % (vide : celui de l'émetteur)", _vat_rate, optional=True)
    rates = {u: _ask(f"Prix HT par {UNIT_NAMES[u]}", _price, optional=True) for u in ("hour", "day")}
    client["rates"] = {unit: price for unit, price in rates.items() if price is not None}

    def identifier(raw: str) -> str:
        if not data.CLIENT_ID.fullmatch(raw) or raw == NEW_CLIENT:
            raise ValueError("identifiant invalide (minuscules, chiffres, '-' ou '_')")
        if data.client_path(raw).exists():
            raise ValueError(f"le client '{raw}' existe déjà")
        return raw

    ascii_name = unicodedata.normalize("NFKD", client["name"]).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    try:
        client["id"] = identifier(slug)
    except ValueError as exc:
        client["id"] = _ask("Identifiant", identifier, missing=str(exc))
    return data.check_client(client, "client")


def _type_lines() -> list[Line]:
    """Saisie à la main ; produit les mêmes lignes que la lecture d'un mail."""
    lines: list[Line] = []
    day = date.today().isoformat()
    while True:
        label = "Description (Entrée pour terminer)" if lines else "Description"
        description = _ask(f"\n{label}", optional=bool(lines))
        if description is None:
            return lines
        day = _ask("Date", core.parse_date, core.fmt_date(day))
        lines.append(Line(day, description, *_ask(QUANTITY, _quantity)))


def _complete(lines: list[Line], client: dict) -> list[dict]:
    """Transforme les lignes en lignes de facture, en demandant ce que le mail ne dit pas."""
    items = []
    for rank, line in enumerate(lines, start=1):
        text = f'"{core.fmt_date(line.date) if line.date else "?"} {line.description}"'
        day = line.date or _ask("Date", core.parse_date, missing=f"ligne {rank} sans date valide : {text}")
        unit, quantity = line.unit, line.quantity
        if quantity is None:
            unit, quantity = _ask(QUANTITY, _quantity, missing=f"ligne {rank} sans quantité : {text}")
        price = client.get("rates", {}).get(unit)
        if price is None:
            price = _ask(
                f"Prix HT par {UNIT_NAMES[unit]}",
                _price,
                missing=f"pas de tarif '{unit}' pour {client['id']} (ligne {rank} : {text})",
            )
        items.append({"date": day, "description": line.description or "Prestation",
                      "quantity": quantity, "unit": unit, "unit_price_ht": price})
    return items


def _show(client: dict, items: list[dict], rate: float, amounts: dict) -> None:
    """Récapitulatif : c'est ici que l'utilisateur relit la facture avant de l'émettre."""
    typer.echo(f"\n{client['name']}")
    for item, amount in zip(items, amounts["lines"]):
        typer.echo(
            f"  {core.fmt_date(item['date'])}  {item['description']}  |  "
            f"{core.fmt_quantity(item['quantity'], item['unit'])} x "
            f"{core.fmt_money(item['unit_price_ht'])} € = {core.fmt_money(amount)} €"
        )
    typer.echo(
        f"  Total HT {core.fmt_money(amounts['ht'])} €  |  TVA {core.fmt_number(rate)} % "
        f"{core.fmt_money(amounts['vat'])} €  |  Total TTC {core.fmt_money(amounts['ttc'])} €\n"
    )


def _pick_number(
    invoices: list[dict], issue_date: str, client_id: str, first: dict, imposed: int | None, yes: bool
) -> tuple[str, dict | None]:
    """Rend le numéro retenu et la facture qu'il remplace, si l'utilisateur l'a accepté."""
    suggested = core.format_number(
        core.suggest_sequence(invoices, issue_date, client_id, first), issue_date, client_id
    )
    while True:
        sequence = imposed or _ask("Numéro de facture", core.parse_number, suggested)
        imposed = None
        number = core.format_number(sequence, issue_date, client_id)
        existing = core.find_sequence(invoices, issue_date, client_id, sequence)
        if existing:
            ttc = core.totals(existing["items"], existing["vat_rate"])["ttc"]
            conflict = f"numéro {existing['number']} déjà utilisé ({core.fmt_money(ttc)} € TTC)"
        elif data.pdf_path(number).exists():
            conflict = f"{data.pdf_path(number)} existe déjà, sans facture enregistrée"
        else:
            return number, None
        if yes or not _has_terminal():
            raise InvoiceError(conflict)
        if existing and existing["client"]["id"] != client_id:
            _error(f"{conflict}, pour un autre client")
            continue
        typer.echo(f"{conflict}\nSi cette facture a déjà été envoyée, faites plutôt un avoir.")
        if existing and "qonto_id" in qonto.load_state().get(existing["number"], {}):
            typer.echo("Elle est aussi dans Qonto, où il faudra supprimer l'ancienne version.")
        if _ask("L'écraser ? (o/n)", _yes_no, "n"):
            return number, existing


def _render(record: dict) -> None:
    output = data.pdf_path(record["number"])
    try:
        pages = pdf.render(record, output, data.root() / "assets" / "logo.png")
    except RuntimeError as exc:
        raise InvoiceError(exc) from None
    if pages > 1:
        typer.echo(f"Avertissement: la facture tient sur {pages} pages", err=True)


def _finish(record: dict, open_after: bool) -> None:
    """Annonce le PDF en dernière ligne : c'est elle qu'un script lit."""
    output = data.pdf_path(record["number"])
    typer.echo(f"PDF : {output}")
    if open_after:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", output], check=False)


def _create(
    text: str | None,
    client_id: str | None = None,
    issue_date: str | None = None,
    sequence: int | None = None,
    yes: bool = False,
    open_after: bool = False,
) -> bool:
    """Parcours complet, du texte au PDF ; rend False si l'utilisateur refuse d'émettre."""
    issuer = data.load_issuer()
    invoices, errors = data.list_invoices()
    if errors:
        # Une facture illisible fausserait la séquence proposée.
        raise InvoiceError(f"numérotation impossible : {errors[0]}")

    mail = parse_mail(text or "")
    if text is not None:
        typer.echo(f"{len(mail.lines)} ligne(s) détectée(s)")
    if not mail.lines and not _has_terminal():
        raise InvoiceError("aucune ligne datée dans le texte")
    client, is_new = _pick_client(mail, client_id)
    items = _complete(mail.lines or _type_lines(), client)

    proposed = core.fmt_date(core.default_issue_date([item["date"] for item in items]))
    issue_date = issue_date or _ask("Date de facture", core.parse_date, proposed)
    rate = core.vat_rate(client, issuer)
    amounts = core.totals(items, rate)
    _show(client, items, rate, amounts)
    _option(lambda total: core.check_total(total, amounts["ttc"]), mail.total_ttc)

    billed = core.already_billed(invoices, client["id"], items)
    for number, count in billed.items():
        typer.echo(f"Attention : {count} prestation(s) déjà sur la facture {number}.")

    number, replaced = _pick_number(
        invoices, issue_date, client["id"], issuer.get("first_invoice_numbers", {}), sequence, yes
    )
    if not yes:
        if not _has_terminal():
            raise InvoiceError(f"confirmation requise pour {number} : relancez avec --yes")
        if not _ask(f"Émettre la facture {number} ? (o/n)", _yes_no, "n" if billed else "o"):
            typer.echo("Abandon : rien n'a été écrit.")
            return False

    record = core.build_record(issuer, client, items, issue_date, number, mail.total_ttc)
    data.check_invoice(record, "facture")
    _render(record)
    if is_new:
        data.save_client(client)
    data.save_invoice(record)
    if replaced and replaced["number"] != number:
        data.delete_invoice(replaced["number"])
    _finish(record, open_after)
    return True


# ---------------------------------------------------------------- commandes

OPEN = typer.Option(False, "--open", help="Ouvrir le PDF produit.")


@app.command("new")
@_guarded
def new(
    file: Annotated[Path | None, typer.Argument(metavar="[FICHIER]", help="Texte du mail (sinon stdin).")] = None,
    client_id: str | None = typer.Option(None, "--client", metavar="ID", help="Imposer le client."),
    raw_date: str | None = typer.Option(None, "--date", metavar="DATE", help="Imposer la date de facture."),
    raw_number: str | None = typer.Option(None, "--number", metavar="N", help="Imposer la séquence du numéro."),
    yes: bool = typer.Option(False, "--yes", help="Émettre sans confirmation ; n'écrase jamais."),
    open_after: bool = OPEN,
) -> None:
    """Créer une facture depuis un mail (fichier ou stdin), sinon à la main."""
    text = _read_text(file)
    issue_date = _option(core.parse_date, raw_date)
    sequence = _option(core.parse_number, raw_number)
    if not _create(text, client_id, issue_date, sequence, yes, open_after):
        raise typer.Exit(1)


@app.command("list")
@_guarded
def list_() -> None:
    """Lister les factures : numéro, client, date, total TTC."""
    invoices, errors = data.list_invoices()
    if not invoices:
        typer.echo("Aucune facture.")
    for invoice in invoices:
        ttc = core.totals(invoice["items"], invoice["vat_rate"])["ttc"]
        typer.echo(
            f"{invoice['number']} | {invoice['client']['name']} | "
            f"{core.fmt_date(invoice['issue_date'])} | {core.fmt_money(ttc)} € TTC"
        )
    for error in errors:
        typer.echo(f"Avertissement: {error}", err=True)


@app.command("pdf")
@_guarded
def pdf_(
    number: str = typer.Argument(metavar="NUMERO", help="Ex. 0009-20261031-CLIENT."),
    open_after: bool = OPEN,
) -> None:
    """Régénérer le PDF d'une facture, à l'identique, depuis son enregistrement."""
    record = data.load_invoice(number.upper())
    _render(record)
    _finish(record, open_after)


def _process(billing: inbox.Billing) -> bool:
    """Traite une facturation comme `invoice new` ; rend False si elle n'a pas donné de facture."""
    try:
        return _create(billing.text)
    except InvoiceError as exc:
        _error(exc)
    except typer.Abort:
        typer.echo("\nInterrompu : rien n'a été écrit.")
    return False


@app.command("inbox")
@_guarded
def inbox_() -> None:
    """Traiter une par une, dans le terminal, les facturations transférées par mail."""
    if not _has_terminal():
        raise InvoiceError("`invoice inbox` pose des questions : lancez-la dans un terminal")
    billings, empty, refused = inbox.pending()
    if refused:
        typer.echo(f"{refused} mail(s) ignoré(s) : expéditeur non autorisé")
    for subject in empty:
        typer.echo(f"Mail sans facturation, ignoré : {subject}")
    if not billings:
        typer.echo("Aucune facturation à traiter.")
        return
    issued = kept = 0
    for rank, billing in enumerate(billings, start=1):
        typer.echo(f"\n=== Facturation {rank}/{len(billings)} : {billing.subject}")
        if _process(billing):
            issued += 1
        elif _ask("La garder pour plus tard ? (o/n)", _yes_no, "o"):
            kept += 1
            continue
        inbox.mark_done(billing)
    typer.echo(f"\n{issued} facture(s) créée(s), {kept} gardée(s) pour plus tard.")


def _import(record: dict, entry: dict, remotes: list[dict]) -> str | None:
    """Propose une facture à l'import ; rend son nouvel état, ou None si elle reste à traiter."""
    linked = {other.get("qonto_id") for other in qonto.load_state().values()}
    remote = qonto.find(record, remotes)
    if remote:
        typer.echo("Déjà dans Qonto.")
        gaps = qonto.link(record, remote)
    else:
        doubt = "Un import précédent est resté sans réponse." if entry.get("status") == qonto.STARTED else None
        if qonto.looks_like(record, [r for r in remotes if r["id"] not in linked]):
            doubt = "Qonto a déjà une facture de même total et même date, sous un autre numéro."
        if doubt:
            typer.echo(f"Attention : {doubt} Vérifiez dans Qonto avant d'importer.")
        if not _ask("L'importer dans Qonto ? (o/n)", _yes_no, "n" if doubt else "o"):
            if _ask("La garder pour plus tard ? (o/n)", _yes_no, "o"):
                return None
            qonto.skip(record)
            return qonto.SKIPPED
        if not data.pdf_path(record["number"]).exists():
            _render(record)
        try:
            gaps = qonto.send(record, data.pdf_path(record["number"]))
        except InvoiceError as exc:
            _error(exc)
            return None
        typer.echo("Importée." if gaps else "Importée et vérifiée.")
    for gap in gaps:
        typer.echo(f"  À vérifier dans Qonto, {gap}")
    return qonto.CHECK if gaps else qonto.DONE


@app.command("qonto")
@_guarded
def qonto_(
    number: Annotated[str | None, typer.Argument(metavar="[NUMERO]", help="Cette facture seulement.")] = None,
) -> None:
    """Importer dans Qonto, une par une, les factures qui n'y sont pas encore."""
    if not _has_terminal():
        raise InvoiceError("`invoice qonto` pose des questions : lancez-la dans un terminal")
    if number:
        invoices, errors = [data.load_invoice(number.upper())], []
    else:
        invoices, errors = data.list_invoices()
    for error in errors:
        typer.echo(f"Avertissement: {error}", err=True)
    remotes = qonto.remote_invoices()
    by_id = {remote["id"]: remote for remote in remotes}
    state = qonto.load_state()

    todo = []
    for record in invoices:
        entry = state.get(record["number"], {})
        remote = by_id.get(entry.get("qonto_id"))
        if remote and qonto.is_modified(record, entry):
            typer.echo(f"{record['number']} a changé depuis son import : supprimez-la dans Qonto, "
                       f"puis lancez invoice qonto {record['number']}")
        elif remote and entry["status"] == qonto.CHECK:
            # Qonto a pu finir de lire le PDF, ou l'utilisateur corriger la facture là-bas.
            for gap in qonto.link(record, remote):
                typer.echo(f"{record['number']} à vérifier dans Qonto, {gap}")
        elif remote:
            if number:
                typer.echo(f"{record['number']} est déjà dans Qonto.")
        elif number or entry.get("status") in (None, qonto.STARTED):
            todo.append((record, entry))
    if not number:
        local = {record["number"] for record in invoices}
        for gone, entry in state.items():
            if not errors and gone not in local and entry.get("qonto_id") in by_id:
                typer.echo(f"{gone} n'existe plus ici, mais est encore dans Qonto.")

    if not todo:
        typer.echo("Aucune facture à importer.")
        return
    results = []
    for rank, (record, entry) in enumerate(todo, start=1):
        ttc = core.totals(record["items"], record["vat_rate"])["ttc"]
        typer.echo(f"\n=== Facture {rank}/{len(todo)} : {record['number']} | "
                   f"{record['client']['name']} | {core.fmt_money(ttc)} € TTC")
        results.append(_import(record, entry, remotes))
    typer.echo(f"\n{results.count(qonto.DONE)} facture(s) dans Qonto, {results.count(qonto.CHECK)} à vérifier, "
               f"{results.count(None)} gardée(s) pour plus tard.")


if __name__ == "__main__":
    app(prog_name="invoice")
