"""Règles de facturation : montants, dates, numéros, enregistrement. Aucune entrée/sortie.

Les fonctions `parse_*` lèvent ValueError avec un message affichable, pour que la CLI puisse
reposer la question ou s'arrêter selon le contexte.
"""

import calendar
import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

DEFAULT_VAT_RATE = 20
DEFAULT_PAYMENT_TERMS_DAYS = 30
# Jusqu'en 2026 les séries étaient tenues par client ; ensuite une seule série par année.
GLOBAL_SEQUENCE_FROM = 2027
NUMBER = re.compile(r"(\d{4,})-(\d{8})-([A-Z0-9][A-Z0-9_-]*)")


def _decimal(value: float | Decimal) -> Decimal:
    return Decimal(str(value))


def _cents(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------- montants


def totals(items: list[dict], rate: float) -> dict:
    """Arrondit chaque ligne au centime, puis calcule la TVA une seule fois sur le total HT."""
    lines = [_cents(_decimal(i["quantity"]) * _decimal(i["unit_price_ht"])) for i in items]
    ht = sum(lines, Decimal("0.00"))
    vat = _cents(ht * _decimal(rate) / 100)
    return {"lines": lines, "ht": ht, "vat": vat, "ttc": ht + vat}


def check_total(announced: float | None, computed: Decimal) -> None:
    """Refuse un total différent de celui du mail : une ligne a sans doute été mal lue."""
    if announced is None or _cents(_decimal(announced)) == computed:
        return
    gap = computed - _cents(_decimal(announced))
    raise ValueError(
        f"total annoncé {fmt_money(announced)} € ≠ calculé {fmt_money(computed)} € "
        f"(écart {fmt_money(gap)} €)"
    )


def vat_rate(client: dict, issuer: dict) -> float:
    """Taux unique de la facture : celui du client l'emporte sur celui de l'émetteur."""
    return client.get("vat_rate", issuer.get("default_vat_rate", DEFAULT_VAT_RATE))


# ---------------------------------------------------------------- dates


def parse_date(raw: str) -> str:
    """Accepte AAAA-MM-JJ ou JJ/MM/AAAA et rend une date ISO qui existe vraiment."""
    if match := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", raw):
        day, month, year = match.groups()
    elif match := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", raw):
        year, month, day = match.groups()
    else:
        raise ValueError(f"date invalide '{raw}' (ex. 31/10/2026 ou 2026-10-31)")
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        raise ValueError(f"date invalide '{raw}' : ce jour n'existe pas") from None


def default_issue_date(dates: list[str]) -> str:
    """Dernier jour du mois de la dernière prestation : on facture en fin de mois."""
    last = date.fromisoformat(max(dates))
    return last.replace(day=calendar.monthrange(last.year, last.month)[1]).isoformat()


# ---------------------------------------------------------------- numéros


def format_number(sequence: int, issue_date: str, client_id: str) -> str:
    """0010-20261031-CLIENT : le numéro identifie seul la facture, sa date et son client."""
    return f"{sequence:04d}-{issue_date.replace('-', '')}-{client_id.upper()}"


def parse_number(raw: str) -> int:
    """Rend la séquence de '9' ou '0009-20261031-CLIENT' ; date et client sont recalculés."""
    match = re.fullmatch(r"(\d+)(?:-\d{8}-.+)?", raw)
    if not match or int(match.group(1)) < 1:
        raise ValueError(f"numéro invalide '{raw}' (ex. 9 ou 0009-20261031-CLIENT)")
    return int(match.group(1))


def _series(invoices: list[dict], issue_date: str, client_id: str) -> dict[int, dict]:
    """Factures partageant la même suite de numéros, indexées par séquence."""
    year = issue_date[:4]
    return {
        parse_number(invoice["number"]): invoice
        for invoice in invoices
        if invoice["issue_date"][:4] == year
        and (int(year) >= GLOBAL_SEQUENCE_FROM or invoice["client"]["id"] == client_id)
    }


def suggest_sequence(
    invoices: list[dict], issue_date: str, client_id: str, first: dict[str, int]
) -> int:
    """Séquence suivante ; `first` permet de reprendre une série commencée hors de l'outil."""
    used = _series(invoices, issue_date, client_id)
    return max(used) + 1 if used else first.get(issue_date[:4], 1)


def find_sequence(
    invoices: list[dict], issue_date: str, client_id: str, sequence: int
) -> dict | None:
    """Facture qui occupe déjà cette séquence, même si sa date (donc son numéro) diffère."""
    return _series(invoices, issue_date, client_id).get(sequence)


def already_billed(invoices: list[dict], client_id: str, items: list[dict]) -> dict[str, int]:
    """Factures du client partageant des prestations (date, unité, quantité), et combien."""
    work = {(item["date"], item["unit"], item["quantity"]) for item in items}
    shared = {
        invoice["number"]: len(work & {(i["date"], i["unit"], i["quantity"]) for i in invoice["items"]})
        for invoice in invoices
        if invoice["client"]["id"] == client_id
    }
    return {number: count for number, count in shared.items() if count}


# ---------------------------------------------------------------- enregistrement


def build_record(
    issuer: dict,
    client: dict,
    items: list[dict],
    issue_date: str,
    number: str,
    announced_total: float | None = None,
) -> dict:
    """Assemble la facture avec une copie figée de l'émetteur et du client.

    Sans ces copies, un déménagement ou un nouveau taux changerait les factures passées.
    """
    days = client.get(
        "payment_terms_days", issuer.get("payment_terms_days", DEFAULT_PAYMENT_TERMS_DAYS)
    )
    record = {
        "number": number,
        "issue_date": issue_date,
        "due_date": (date.fromisoformat(issue_date) + timedelta(days=days)).isoformat(),
        "vat_rate": vat_rate(client, issuer),
        "items": items,
    }
    if announced_total is not None:
        record["expected_total_ttc"] = announced_total
    record["issuer"] = dict(issuer)
    record["client"] = {key: value for key, value in client.items() if key != "rates"}
    return record


def pdf_name(number: str) -> str:
    """'Facture CLIENT 0010-20261031.pdf' : le client d'abord, pour trier le dossier."""
    sequence, day, client = NUMBER.fullmatch(number).groups()
    return f"Facture {client} {sequence}-{day}.pdf"


# ---------------------------------------------------------------- affichage


def fmt_date(value: str) -> str:
    """Date ISO au format français."""
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def fmt_money(value: float | Decimal) -> str:
    """'2 385,00'."""
    return f"{_decimal(value):,.2f}".replace(",", " ").replace(".", ",")


def fmt_number(value: float | Decimal) -> str:
    """'1,5' plutôt que '1.50'."""
    return f"{_decimal(value).normalize():f}".replace(".", ",")


def fmt_quantity(quantity: float, unit: str) -> str:
    """'1,5 h', '6 j', '1' ; une durée sans écriture décimale exacte s'affiche '1h20'."""
    if unit == "hour" and round(quantity, 2) != quantity:
        hours, minutes = divmod(round(quantity * 60), 60)
        return f"{hours}h{minutes:02d}"
    return fmt_number(quantity) + {"hour": " h", "day": " j", "fixed": ""}[unit]
