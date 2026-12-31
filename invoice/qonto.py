"""Import des factures dans Qonto : le PDF local part tel quel.

La CLI officielle `qonto` tient la session, liste et relit. Elle ne sait pas joindre un fichier
(0.2.2) : on envoie le PDF nous-mêmes avec son jeton. Rien n'est envoyé au client ni supprimé. L'avancement est tenu dans `qonto/state.json` : la facture locale ne change pas.
"""

import hashlib
import http.client
import json
import re
import secrets
import subprocess
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from invoice import core, data
from invoice.data import InvoiceError

HOST = "thirdparty.qonto.com"
LOGIN = "qonto auth login --scopes client_invoice.write,client_invoices.read,offline_access"
RELOGIN = f"Session expirée ou droits manquants : {LOGIN}"
MAX_SIZE = 5_000_000
TIMEOUT = 60
READ_TRIES, READ_DELAY = 5, 3  # Qonto lit le PDF après l'import : on lui laisse 12 secondes

# États d'une facture ; « en cours » est écrit avant l'envoi et reste si la réponse se perd.
STARTED, DONE, CHECK, SKIPPED = "en cours", "importée", "à vérifier", "écartée"


class Refused(InvoiceError):
    """Qonto a répondu et rejeté la demande : rien n'a été créé."""


def _printable(text: str) -> str:
    return "".join(c for c in text if c.isprintable())[:200]


def _qonto(*args: str) -> str:
    """Lance la CLI et rend sa sortie."""
    try:
        result = subprocess.run(["qonto", *args], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, encoding="utf-8", timeout=TIMEOUT, check=False)
    except FileNotFoundError:
        raise InvoiceError("programme `qonto` introuvable : voir « Import dans Qonto » du README") from None
    except subprocess.TimeoutExpired:
        raise InvoiceError("Qonto ne répond pas : nouvel essai plus tard") from None
    if result.returncode == 3:
        raise InvoiceError("version de `qonto` périmée : réinstallez-la (voir le README)")
    if result.returncode:
        reason = _printable(result.stderr.strip().split("\n")[0])
        code = re.search(r"\bHTTP (\d{3})\b", reason)
        hint = "" if code and code.group(1) not in ("401", "403") else f"\n{RELOGIN}"
        raise InvoiceError(f"Qonto a refusé : {reason}{hint}")
    return result.stdout


def _call(*args: str) -> dict:
    """Lance `qonto client-invoices ...` et rend sa réponse JSON."""
    try:
        return json.loads(_qonto("client-invoices", *args, "--output", "json"))
    except ValueError:
        raise InvoiceError("réponse de Qonto illisible") from None


def _upload(pdf: Path) -> dict:
    """Envoie le PDF. Lève `Refused` si Qonto l'a rejeté ; toute autre erreur laisse un doute."""
    token = _qonto("auth", "token").strip()
    if not re.fullmatch(r"[\x21-\x7e]+", token):  # une erreur de http.client citerait le jeton
        raise Refused(f"jeton de session illisible\n{RELOGIN}")
    boundary = secrets.token_hex(16)
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="client_invoices"; filename="{pdf.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + pdf.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    # http.client ne suit pas les redirections : le jeton ne part que vers Qonto.
    connection = http.client.HTTPSConnection(HOST, timeout=TIMEOUT)
    try:
        connection.request("POST", "/v2/client_invoices/bulk", body, {
            "Authorization": f"Bearer {token}", "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        })
        response = connection.getresponse()
        status, raw = response.status, response.read()
    except (OSError, http.client.HTTPException) as exc:
        raise InvoiceError(f"envoi interrompu ({type(exc).__name__}) : vérifiez dans Qonto") from None
    finally:
        connection.close()
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = {}
    if 400 <= status < 500:
        error = (answer.get("errors") or [{}])[0]
        reason = _printable(f"HTTP {status} {error.get('code', '')} {error.get('detail', '')}".strip())
        raise Refused(f"Qonto a refusé : {reason}" + (f"\n{RELOGIN}" if status in (401, 403) else ""))
    if status != 200:
        raise InvoiceError(f"réponse de Qonto inattendue (HTTP {status}) : vérifiez dans Qonto")
    return answer


def remote_invoices() -> list[dict]:
    """Factures présentes dans Qonto, y compris importées (exclues par défaut)."""
    answer = _call("list", "--all", "--per-page", "100", "--exclude-imported=false")
    if not isinstance(answer.get("client_invoices"), list):
        # La prendre pour une liste vide ferait importer des doublons.
        raise InvoiceError("liste des factures de Qonto illisible")
    return answer["client_invoices"]


# ---------------------------------------------------------------- suivi


def _path() -> Path:
    return data.root() / "qonto" / "state.json"


def load_state() -> dict:
    return data.read_json(_path()) if _path().exists() else {}


def _save(number: str, **entry) -> None:
    data.write_json(_path(), load_state() | {number: entry})


def _fingerprint(record: dict) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()[:16]


def _forget(number: str) -> None:
    data.write_json(_path(), {key: entry for key, entry in load_state().items() if key != number})


def skip(record: dict) -> None:
    """Ne plus proposer cette facture."""
    _save(record["number"], status=SKIPPED)


def link(record: dict, remote: dict) -> list[str]:
    """Retient la facture Qonto correspondante et rend les écarts constatés."""
    gaps = compare(record, remote)
    _save(record["number"], status=CHECK if gaps else DONE, qonto_id=remote["id"],
          fingerprint=_fingerprint(record))
    return gaps


def is_modified(record: dict, entry: dict) -> bool:
    return "fingerprint" in entry and entry["fingerprint"] != _fingerprint(record)


# ---------------------------------------------------------------- comparaison


def _total(remote: dict) -> Decimal | None:
    try:
        return Decimal(str((remote.get("total_amount") or {}).get("value")))
    except InvalidOperation:
        return None


def _same_number(record: dict, remote: dict) -> bool:
    return (remote.get("number") or "").strip().upper() == record["number"]


def compare(record: dict, remote: dict) -> list[str]:
    """Écarts entre la facture locale, qui fait foi, et ce que Qonto a lu dans le PDF."""
    total = core.totals(record["items"], record["vat_rate"])["ttc"]
    gaps = []
    for label, same, mine, theirs in (
        ("numéro", _same_number(record, remote), record["number"], remote.get("number")),
        ("total TTC", _total(remote) == total, total, _total(remote)),
        ("date", remote.get("issue_date") == record["issue_date"], record["issue_date"], remote.get("issue_date")),
        ("échéance", remote.get("due_date") == record["due_date"], record["due_date"], remote.get("due_date")),
    ):
        if not same:
            gaps.append(f"{label} : {mine} ici, {'non lu' if theirs in (None, '') else theirs} dans Qonto")
    return gaps


def find(record: dict, remotes: list[dict]) -> dict | None:
    """Facture de Qonto portant ce numéro."""
    return next((remote for remote in remotes if _same_number(record, remote)), None)


def looks_like(record: dict, remotes: list[dict]) -> bool:
    """Vrai si Qonto a une facture de même total et même date : déposée à la main, numéro mal lu ?"""
    total = core.totals(record["items"], record["vat_rate"])["ttc"]
    return any(_total(r) == total and r.get("issue_date") == record["issue_date"] for r in remotes)


# ---------------------------------------------------------------- import


def send(record: dict, pdf: Path) -> list[str]:
    """Importe le PDF, relit la facture et rend les écarts."""
    if pdf.stat().st_size > MAX_SIZE:
        raise InvoiceError(f"{pdf.name} dépasse 5 Mo, la limite de Qonto")
    # L'import n'est pas garanti sans doublon : cette trace empêche tout renvoi automatique.
    _save(record["number"], status=STARTED)
    try:
        imported = _upload(pdf).get("client_invoices") or []
    except Refused:
        _forget(record["number"])
        raise
    if len(imported) != 1 or not imported[0].get("invoice_id"):
        raise InvoiceError("réponse d'import inattendue : vérifiez dans Qonto")
    remote = {"id": imported[0]["invoice_id"]}
    link(record, remote)
    for attempt in range(READ_TRIES):
        time.sleep(READ_DELAY if attempt else 0)
        try:
            remote = _call("get", remote["id"]).get("client_invoice") or remote
        except InvoiceError:
            break  # importée, mais pas relue : elle reste « à vérifier » jusqu'au prochain lancement
        if not link(record, remote):
            break
    return compare(record, remote)
