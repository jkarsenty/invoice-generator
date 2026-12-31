"""Fichiers JSON : émetteur, clients, factures. Validés à chaque lecture et à chaque écriture.

Une clé inconnue est refusée : une faute de frappe (`vat_rat`) produirait sinon une facture
fausse sans rien dire.
"""

import json
import os
import re
from pathlib import Path

from invoice import core


class InvoiceError(Exception):
    """Seule exception métier ; son message est affiché tel quel à l'utilisateur."""


CLIENT_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
UNITS = ("hour", "day", "fixed")



def fields(kind: str, *names: str, required: bool = False) -> dict:
    return dict.fromkeys(names, (kind, required))


# champ -> (type attendu, obligatoire)
_PARTY = (
    fields("texte", "address", "postal_code", "city", required=True)
    | fields("texte", "country", "vat_number", "einvoice_id", "email")
    | fields("entier", "payment_terms_days")
)
ISSUER = (
    _PARTY
    | fields("texte", "company_name", "siren", required=True)
    | fields("texte", "representative", "phone", "iban", "bic", "payment_method", "footer")
    | fields("booléen", "show_contact")
    | fields("taux", "default_vat_rate")
    | fields("objet", "first_invoice_numbers")
)
CLIENT = (
    _PARTY
    | fields("texte", "id", "name", required=True)
    | fields("texte", "siren", "vat_note")
    | fields("taux", "vat_rate")
    | fields("objet", "rates")
)
ITEM = (
    fields("texte", "description", "unit", required=True)
    | fields("date", "date", required=True)
    | fields("nombre", "quantity", "unit_price_ht", required=True)
)
INVOICE = (
    fields("texte", "number", required=True)
    | fields("date", "issue_date", "due_date", required=True)
    | fields("taux", "vat_rate", required=True)
    | fields("liste", "items", required=True)
    | fields("objet", "issuer", "client", required=True)
    | fields("nombre", "expected_total_ttc")
)


def _is_number(value, top: float = float("inf")) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= top


def _is_date(value) -> bool:
    try:
        return core.parse_date(value) == value
    except (TypeError, ValueError):
        return False


_CHECKS = {
    "texte": lambda v: isinstance(v, str),
    "nombre": _is_number,
    "taux": lambda v: _is_number(v, 100),
    "entier": lambda v: _is_number(v) and isinstance(v, int),
    "booléen": lambda v: isinstance(v, bool),
    "date": _is_date,
    "objet": lambda v: isinstance(v, dict),
    "liste": lambda v: isinstance(v, list) and bool(v),
}


def check(value, fields: dict, label: str) -> dict:
    """Vérifie les champs et rend l'objet sans ses valeurs vides (équivalentes à l'absence)."""
    if not isinstance(value, dict):
        raise InvoiceError(f"{label} : objet JSON attendu")
    value = {k: v for k, v in value.items() if v is not None and v != ""}
    for key in value:
        if key not in fields:
            raise InvoiceError(f"{label} : champ '{key}' inconnu")
    for key, (kind, required) in fields.items():
        if key not in value:
            if required:
                raise InvoiceError(f"{label} : champ '{key}' manquant")
        elif not _CHECKS[kind](value[key]):
            raise InvoiceError(f"{label} : champ '{key}' invalide ({kind} attendu)")
    return value


def check_issuer(value, label: str) -> dict:
    """Valide un émetteur (fichier de configuration ou copie figée)."""
    issuer = check(value, ISSUER, label)
    for year, number in issuer.get("first_invoice_numbers", {}).items():
        if not re.fullmatch(r"\d{4}", year) or not _CHECKS["entier"](number) or number < 1:
            raise InvoiceError(f"{label} : champ 'first_invoice_numbers' invalide ('{year}')")
    return issuer


def check_client(value, label: str) -> dict:
    """Valide un client (fiche ou copie figée)."""
    client = check(value, CLIENT, label)
    if not CLIENT_ID.fullmatch(client["id"]):
        raise InvoiceError(f"{label} : champ 'id' invalide (minuscules, chiffres, '-' ou '_')")
    for unit, price in client.get("rates", {}).items():
        if unit not in UNITS or not _is_number(price):
            raise InvoiceError(
                f"{label} : champ 'rates' invalide ('{unit}') ; attendu : un prix par unité "
                f"({', '.join(UNITS)})"
            )
    return client


def check_invoice(value, label: str) -> dict:
    """Valide une facture, y compris l'accord entre son numéro, sa date et son client."""
    invoice = check(value, INVOICE, label)
    items = [
        check(item, ITEM, f"{label} : ligne {rank}")
        for rank, item in enumerate(invoice["items"], start=1)
    ]
    for rank, item in enumerate(items, start=1):
        if item["unit"] not in UNITS or item["quantity"] <= 0:
            raise InvoiceError(f"{label} : ligne {rank} : quantité ou unité invalide")
    issuer = check_issuer(invoice["issuer"], f"{label} (issuer)")
    client = check_client(invoice["client"], f"{label} (client)")
    match = core.NUMBER.fullmatch(invoice["number"])
    if not match or invoice["number"] != core.format_number(
        int(match.group(1)), invoice["issue_date"], client["id"]
    ):
        raise InvoiceError(f"{label} : champ 'number' incohérent avec la date ou le client")
    return invoice | {"items": items, "issuer": issuer, "client": client}


# ---------------------------------------------------------------- fichiers


def root() -> Path:
    """Dossier des données : INVOICE_DATA_DIR, sinon la racine du dépôt."""
    return Path(os.environ.get("INVOICE_DATA_DIR") or Path(__file__).parents[1]).resolve()


def client_path(client_id: str) -> Path:
    return root() / "clients" / f"{client_id}.json"


def invoice_path(number: str) -> Path:
    return root() / "invoices" / f"{number}.json"


def pdf_path(number: str) -> Path:
    return root() / "output" / core.pdf_name(number)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InvoiceError(f"{path} illisible : {exc}") from None


def write_json(path: Path, value: dict) -> None:
    """Passe par un fichier temporaire : une coupure ne laisse jamais un JSON à moitié écrit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _list(folder: str, load) -> tuple[list[dict], list[str]]:
    """Charge un dossier ; les fichiers invalides sont signalés sans cacher les autres."""
    values, errors = [], []
    for path in sorted((root() / folder).glob("*.json")):
        if path.name.endswith(".example.json"):
            continue
        try:
            values.append(load(path.stem))
        except InvoiceError as exc:
            errors.append(str(exc))
    return values, errors


def load_issuer() -> dict:
    path = root() / "config" / "issuer.json"
    if not path.exists():
        raise InvoiceError(f"{path} introuvable : copiez config/issuer.example.json")
    return check_issuer(read_json(path), str(path))


def load_client(client_id: str) -> dict:
    path = client_path(client_id)
    if not CLIENT_ID.fullmatch(client_id) or not path.exists():
        raise InvoiceError(f"client '{client_id}' inconnu")
    client = check_client(read_json(path), str(path))
    if client["id"] != client_id:
        raise InvoiceError(f"{path} : champ 'id' différent du nom de fichier")
    return client


def list_clients() -> tuple[list[dict], list[str]]:
    return _list("clients", load_client)


def save_client(client: dict) -> None:
    path = client_path(client["id"])
    if path.exists():
        raise InvoiceError(f"le client '{client['id']}' existe déjà")
    write_json(path, check_client(client, "client"))


def load_invoice(number: str) -> dict:
    path = invoice_path(number)
    if not core.NUMBER.fullmatch(number) or not path.exists():
        raise InvoiceError(f"facture '{number}' introuvable (voir : invoice list)")
    invoice = check_invoice(read_json(path), str(path))
    if invoice["number"] != number:
        raise InvoiceError(f"{path} : champ 'number' différent du nom de fichier")
    return invoice


def list_invoices() -> tuple[list[dict], list[str]]:
    invoices, errors = _list("invoices", load_invoice)
    return sorted(invoices, key=lambda i: (i["issue_date"], i["number"])), errors


def save_invoice(invoice: dict) -> None:
    write_json(invoice_path(invoice["number"]), invoice)


def delete_invoice(number: str) -> None:
    """Retire une facture remplacée par une autre de même séquence, et son PDF."""
    invoice_path(number).unlink(missing_ok=True)
    pdf_path(number).unlink(missing_ok=True)
