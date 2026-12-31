"""Relève des mails de facturation transférés à l'alias : lecture seule, rien n'est envoyé.

Ce module rend des textes ; `invoice inbox` pose les questions et émet, comme `invoice new`.
La boîte n'est jamais modifiée : les facturations déjà traitées sont notées dans `inbox/state.json`.
"""

import getpass
import hashlib
import imaplib
import re
import subprocess
from dataclasses import dataclass
from datetime import date
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import getaddresses
from html.parser import HTMLParser

from invoice import data
from invoice.data import InvoiceError
from invoice.mail import parse_line, parse_mail

SECRET = "mac-dev-kit.perso.INVOICE_INBOX_PASSWORD"
MAX_SIZE = 10_000_000
SEARCH_DAYS = 60
# Début d'un message transféré ou cité : sépare les mails d'une même conversation.
QUOTED = re.compile(
    r"^(?:-{5,}\s*\w.*|Début du message.*|Begin forwarded.*"
    r"|(?:Le|On) [^\n]*\n?[^\n]*(?:a écrit|wrote)\s*:)\s*$",
    re.MULTILINE,
)


# ---------------------------------------------------------------- boîte Gmail


def _account(address: str) -> str:
    """'moi+compta@gmail.com' -> 'moi@gmail.com' : l'alias arrive dans la boîte principale."""
    return re.sub(r"\+[^@]*", "", address)


class Gmail:
    """Accès réseau à la boîte ; le reste du module n'en connaît que `fetch`."""

    def __init__(self, address: str, label: str, password: str):
        self.address, self.label, self.password = address, label, password

    def fetch(self) -> list[tuple[str, set[str], EmailMessage]]:
        """Rend (identifiant, libellés, message) des mails récents adressés à l'alias."""
        found = []
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as box:
            box.login(_account(self.address), self.password)
            # « Tous les messages » : son nom dépend de la langue du compte, pas son attribut.
            folder = next((f.decode() for f in box.list()[1] if b"\\All" in f), None)
            if not folder:
                raise InvoiceError("dossier « Tous les messages » masqué : l'afficher en IMAP dans Gmail")
            box.select(re.search(r'("[^"]*"|\S+)$', folder).group(1), readonly=True)
            query = f"{{to:{self.address} label:{self.label}}} newer_than:{SEARCH_DAYS}d"
            uids = box.uid("SEARCH", "X-GM-RAW", f'"{query}"')[1][0].split()
            for uid in uids:
                info = self._get(box, uid, "(X-GM-MSGID X-GM-LABELS RFC822.SIZE)")
                key = re.search(rb"X-GM-MSGID (\d+)", info).group(1).decode()
                size = int(re.search(rb"RFC822.SIZE (\d+)", info).group(1))
                raw = self._get(box, uid, "(BODY.PEEK[])" if size <= MAX_SIZE else "(BODY.PEEK[HEADER])")
                labels = {
                    name
                    for name, pattern in (
                        ("envoyé", rb'\\\\?Sent\b'),
                        ("libellé", rb'[ ("]' + re.escape(self.label.encode()) + rb'[ )"]'),
                    )
                    if re.search(pattern, info, re.IGNORECASE)
                }
                found.append((key, labels, message_from_bytes(raw, policy=policy.default)))
        return found

    @staticmethod
    def _get(box, uid: bytes, what: str) -> bytes:
        part = box.uid("FETCH", uid, what)[1][0]
        return part[1] if what.startswith("(BODY") else b"".join(part) if isinstance(part, tuple) else part


def _password() -> str:
    """Lit le mot de passe d'application dans le Trousseau macOS."""
    command = ["security", "find-generic-password", "-a", getpass.getuser(), "-s", SECRET, "-w"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode or not result.stdout.strip():
        raise InvoiceError(f"mot de passe de la boîte absent du Trousseau ({SECRET})")
    return result.stdout.strip().replace(" ", "")


# ---------------------------------------------------------------- lecture d'un mail


_BLOCKS = {"br", "p", "div", "tr", "li", "table", "blockquote", "h1", "h2", "h3"}


class _Text(HTMLParser):
    """Texte d'un mail HTML, avec un retour à la ligne là où le lecteur en voit un."""

    def __init__(self):
        super().__init__()
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in ("style", "script")
        self.parts.append("\n" if tag in _BLOCKS else " " if tag == "td" else "")

    def handle_endtag(self, tag):
        self.hidden -= tag in ("style", "script")
        self.parts.append("\n" if tag in _BLOCKS - {"br"} else "")

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(re.sub(r"[ \r\n\t]+", " ", text))


def _text(message: EmailMessage) -> str:
    """Texte du mail ; le HTML d'abord, car il ne coupe pas les longues lignes."""
    body = message.get_body(("html", "plain"))
    if body is None:
        return ""
    content = body.get_content()
    if body.get_content_subtype() == "html":
        parser = _Text()
        parser.feed(content)
        return "\n".join(line.strip() for line in "".join(parser.parts).splitlines())
    lines = [""]
    for line in content.splitlines():
        line = re.sub(r"^(?:> ?)+", "", line).rstrip()
        # Une ligne datée coupée vers 76 caractères continue sur la suivante.
        if line and len(lines[-1]) >= 60 and parse_line(lines[-1]) and not parse_line(line):
            lines[-1] += f" {line.strip()}"
        else:
            lines.append(line)
    return "\n".join(lines)


def _billings(text: str) -> list[str]:
    """Facturations d'une conversation : la plus récente, et les citées qui annoncent un total.

    Sans total, un mail cité qui contient des dates est plutôt un planning.
    """
    blocks = [(block, parse_mail(block)) for block in QUOTED.split(text)]
    billed = [(block, mail) for block, mail in blocks if mail.lines]
    return [block for n, (block, mail) in enumerate(billed) if n == 0 or mail.total_ttc is not None]


def _is_owner(message: EmailMessage, labels: set[str], config: dict) -> bool:
    """Vrai si le propriétaire a bien écrit ce mail ; un expéditeur se falsifie.

    Preuve : le mail est dans ses « Messages envoyés », ou Gmail a validé DMARC à la réception.
    """
    senders = [a.lower() for _, a in getaddresses(message.get_all("From", []))]
    if senders != [config["owner"]]:
        return False
    if "envoyé" in labels and _account(config["address"]) == config["owner"]:
        return True
    # Gmail ajoute son verdict en tête ; les suivants ont pu être écrits par l'expéditeur.
    verdict = str(message.get("Authentication-Results", "")).lower()
    domain = re.escape(config["owner"].split("@")[1])
    return verdict.startswith("mx.google.com;") and bool(
        re.search(rf"\bdmarc=pass\b[^;]*\bheader\.from={domain}(?![\w.-])", verdict)
    )


def _is_allowed(message: EmailMessage, labels: set[str], config: dict) -> bool:
    """Le libellé suffit : il est posé par le propriétaire ou par son filtre."""
    if "libellé" in labels:
        return True
    fields = [str(v) for name in ("To", "Cc", "Delivered-To") for v in message.get_all(name, [])]
    addressed = config["address"] in [a.lower() for _, a in getaddresses(fields)]
    return addressed and _is_owner(message, labels, config)


# ---------------------------------------------------------------- relève


@dataclass
class Billing:
    """Une facturation à traiter ; `text` contient au moins une ligne datée."""

    key: str
    subject: str
    text: str


def _printable(text: str) -> str:
    """Espaces simples et aucun caractère de contrôle : un mail ne doit pas piloter le terminal."""
    return "".join(c if c == "\n" or c.isprintable() else " " if c.isspace() else "" for c in text)


def _key(text: str) -> str:
    """Empreinte des prestations : la même facturation, citée ou transférée deux fois, n'en fait qu'une."""
    mail = parse_mail(text)
    return hashlib.sha256(repr((mail.lines, mail.total_ttc)).encode()).hexdigest()[:16]


def load_config() -> dict:
    """Lit `config/inbox.json` : adresse relevée, propriétaire, libellé Gmail."""
    path = data.root() / "config" / "inbox.json"
    if not path.exists():
        raise InvoiceError(f"{path} introuvable : copiez config/inbox.example.json")
    fields = data.fields("texte", "address", "owner", required=True) | data.fields("texte", "label")
    config = {"label": "compta"} | data.check(data.read_json(path), fields, str(path))
    for key in ("address", "owner"):
        config[key] = config[key].lower()
        if not re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", config[key], re.ASCII):
            raise InvoiceError(f"{path} : champ '{key}' : adresse invalide")
    if not re.fullmatch(r"[\w-]+", config["label"], re.ASCII):
        raise InvoiceError(f"{path} : champ 'label' : lettres sans accent, chiffres et '-'")
    if config["address"] == config["owner"]:
        raise InvoiceError(f"{path} : 'address' doit être un alias (moi+compta@...) ou une autre boîte")
    return config


def _seen() -> dict:
    path = data.root() / "inbox" / "state.json"
    return data.read_json(path) if path.exists() else {}


def mark_done(billing: Billing) -> None:
    """Cette facturation ne sera plus proposée."""
    _mark(billing.key)


def _mark(key: str) -> None:
    state = _seen() | {key: date.today().isoformat()}
    data.write_json(data.root() / "inbox" / "state.json", state)


def pending() -> tuple[list[Billing], list[str], int]:
    """Rend les facturations par date de prestation, les objets des mails qui n'en ont pas, les refus.

    Un mail sans facturation n'est signalé qu'une fois.
    """
    config, seen = load_config(), _seen()
    box = Gmail(config["address"], config["label"], _password())
    try:
        found = box.fetch()
    except (OSError, imaplib.IMAP4.error) as exc:
        raise InvoiceError(f"boîte injoignable ({type(exc).__name__}) : vérifiez la connexion, "
                           "l'adresse et le mot de passe d'application") from None
    billings, empty, refused = {}, [], 0
    for uid, labels, message in found:
        if not _is_allowed(message, labels, config):
            refused += 1
            continue
        try:
            texts = _billings(_printable(_text(message)))
        except (ValueError, LookupError):  # encodage inconnu ou invalide
            texts = []
        subject = " ".join(_printable(str(message.get("Subject", ""))).split()) or "(sans objet)"
        if not texts and uid not in seen:
            empty.append(subject)
            _mark(uid)
        for text in texts:
            if (key := _key(text)) not in seen:
                billings.setdefault(key, Billing(key, subject, text))

    def last_day(billing: Billing) -> str:
        return max(line.date or "" for line in parse_mail(billing.text).lines)

    return sorted(billings.values(), key=last_day), empty, refused
