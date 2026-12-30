"""Lit un mail de facturation collé et en tire des lignes de facture.

Texte seulement, aucune question ni fichier : ce que le mail ne dit pas reste à None pour que la
CLI le demande. Tolérant exprès, car un copier-coller apporte puces, espaces insécables, fins de
ligne Windows et dates courtes. Aucune règle propre à un client : les prix viennent de sa fiche.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

NUMBER = r"\d+(?:[.,]\d+)?"
# "07/10/2026 ...", "• 7/10/26 ...", "- 07.10.2026 ..." (préfixe non alphanumérique quelconque)
LINE = re.compile(r"^\W*?(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\s+(.+?)\s*$")
GROUP = re.compile(r"\(([^()]*)\)")
# Un total annoncé HT n'est pas comparable au TTC calculé : il est ignoré.
TOTAL = re.compile(
    r"Total(?:\s+TTC)?\s*:\s*(\d[\d .,]*)(?:€|euros?)(?!s?\s*HT)", re.IGNORECASE
)
SIREN = re.compile(r"Siren\s*:\s*((?:\d ?){9})", re.IGNORECASE)
VAT_NUMBER = re.compile(r"TVA\s*:\s*([A-Z]{2}[A-Z0-9 ]+)")
# "adressée à :" puis, sur la ligne suivante, "NOM - ADRESSE - CP VILLE"
RECIPIENT = re.compile(r"adressée à\s*:?\s*\n\s*(.+?) - (.+) - (\d{5}) (.+)", re.IGNORECASE)

HOURS = re.compile(rf"({NUMBER})\s*h(?:eures?)?")
HOURS_MINUTES = re.compile(r"(\d+)\s*h\s*([0-5]\d)")
DAYS = re.compile(rf"({NUMBER})\s*j(?:ours?)?(?:\s*x\s*[\d.,]+\s*€?)?")
FIXED = re.compile(rf"({NUMBER})\s*(?:f|forfaits?)")
# "(3 unité)" : un nombre dont l'unité est donnée par l'indication de tarif "(65€ /j)"
COUNT = re.compile(rf"({NUMBER})\s*unit[ée]s?")
# "12h30 - 14h00" : sert de durée quand la ligne ne donne pas de quantité
TIME_RANGE = re.compile(r"(\d{1,2})h(\d{2})?\s*-\s*(\d{1,2})h(\d{2})?")


@dataclass
class Line:
    date: str | None  # ISO ; None si la date écrite n'existe pas
    description: str
    unit: str | None  # "hour", "day", "fixed" ; None si non reconnue
    quantity: float | None


@dataclass
class Mail:
    lines: list[Line]
    siren: str | None
    total_ttc: float | None
    client_hint: dict  # champs lus pour préremplir la fiche d'un client inconnu


def _number(raw: str) -> float:
    return float(raw.replace(",", "."))


def _amount(raw: str) -> float:
    """'2 385', '112.50', '1.570,00' : seul un séparateur suivi de 1 ou 2 chiffres est décimal."""
    raw = raw.replace(" ", "")
    match = re.fullmatch(r"(.*?)(?:[.,](\d{1,2}))?", raw)
    return float(f"{re.sub('[.,]', '', match.group(1))}.{match.group(2) or 0}")


def _normalize(text: str) -> str:
    """Ramène les espaces exotiques et les accents décomposés de macOS à leur forme simple."""
    text = unicodedata.normalize("NFC", text).replace("\r", "")
    return re.sub("[\u00a0\u2007\u2009\u202f\t]", " ", text)


def parse_quantity(text: str) -> tuple[str | None, float] | None:
    """'1,5h' -> ('hour', 1.5) ; '3 unité' -> (None, 3.0) ; None si ce n'est pas une quantité.

    Le texte entier doit être la quantité : '18h30 - 20h30' est un horaire, pas une durée.
    """
    text = _normalize(text).strip().lower()
    found = None
    if match := HOURS_MINUTES.fullmatch(text):
        found = "hour", int(match.group(1)) + int(match.group(2)) / 60
    for unit, pattern in (("hour", HOURS), ("day", DAYS), ("fixed", FIXED), (None, COUNT)):
        if not found and (match := pattern.fullmatch(text)):
            found = unit, _number(match.group(1))
    return found if found and found[1] > 0 else None


def parse_line(raw: str) -> Line | None:
    """Lit une ligne datée ; None si elle ne commence pas par une date."""
    match = LINE.match(_normalize(raw))
    if not match:
        return None
    day, month, year, rest = match.groups()
    try:
        when = date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day)).isoformat()
    except ValueError:
        when = None

    unit = quantity = None
    # La quantité est la dernière parenthèse qui se lit comme telle : "(1,5h)", "(9jx65€)"...
    for group in reversed(list(GROUP.finditer(rest))):
        if found := parse_quantity(group.group(1)):
            unit, quantity = found
            rest = rest[: group.start()] + rest[group.end() :]
            break
    if quantity is not None and unit is None:
        hint = re.search(r"\([^()]*€[^()]*/\s*([hj])", rest.lower())
        if hint:
            unit = {"h": "hour", "j": "day"}[hint.group(1)]
        else:
            quantity = None  # un nombre sans unité ne se facture pas
    if quantity is None and (span := TIME_RANGE.search(rest)):
        start, end = (
            int(span.group(i)) * 60 + int(span.group(i + 1) or 0) for i in (1, 3)
        )
        if end > start:
            unit, quantity = "hour", (end - start) / 60

    # Les indications de tarif "(65€ /j)" ne font pas partie de la prestation.
    description = GROUP.sub(lambda g: "" if "€" in g.group(1) else g.group(0), rest)
    description = re.sub(r"\s+", " ", description).strip(" -")
    return Line(when, description, unit, quantity)


def parse_mail(text: str) -> Mail:
    """Lit tout ce que le mail dit : lignes, total TTC, SIREN et coordonnées du client."""
    text = _normalize(text)
    total = TOTAL.search(text)
    siren = SIREN.search(text)
    vat_number = VAT_NUMBER.search(text)
    hint = {}
    if recipient := RECIPIENT.search(text):
        hint = dict(zip(("name", "address", "postal_code", "city"), recipient.groups()))
    if siren:
        hint["siren"] = siren.group(1).replace(" ", "")
    if vat_number:
        hint["vat_number"] = vat_number.group(1).replace(" ", "")
    return Mail(
        lines=[line for raw in text.splitlines() if (line := parse_line(raw))],
        siren=hint.get("siren"),
        total_ttc=_amount(total.group(1)) if total else None,
        client_hint={key: value.strip() for key, value in hint.items()},
    )
