"""Factures transférées par mail, sur une fausse boîte Gmail, avec les questions dans le terminal."""

import imaplib
import json
from email.message import EmailMessage

import pytest

from invoice import inbox
from tests.fake_gmail import PASSWORD, FakeGmail
from tests.mails import AUGUST, OCTOBER, REFERENCES, SEPTEMBER

OWNER = "moi@gmail.com"
ALIAS = "moi+compta@gmail.com"
DEDICATED = "facturation@gmail.com"
GMAIL_FORWARD = "---------- Forwarded message ---------\nDe : X <x@client.example>\nSubject: Facture\n\n"
APPLE_FORWARD = "Début du message transféré :\n\nDe: X <x@client.example>\nObjet: Facture\n\n"
# Gmail place des espaces insécables dans cette ligne.
REPLY = "\n\nLe\u00a0lun. 5 oct. 2026 à\u00a010:00, X <x@client.example> a écrit\u00a0:\n\n"
PASS = "mx.google.com; dkim=pass header.i=@{0}; dmarc=pass (p=NONE sp=QUARANTINE) header.from={0}"
ACCEPT = ["", "", ""]  # date, numéro, émission : Entrée accepte ce qui est proposé


@pytest.fixture
def mailbox(root, monkeypatch):
    """Rend `open_box(adresse)`, qui configure l'outil et démarre la fausse boîte."""
    opened = []

    def open_box(address=ALIAS):
        box = FakeGmail(inbox._account(address))
        opened.append(box)
        (root / "config" / "inbox.json").write_text(json.dumps({"address": address, "owner": OWNER}))
        monkeypatch.setattr(inbox, "_password", lambda: PASSWORD)
        monkeypatch.setattr(imaplib, "IMAP4_SSL",
                            lambda *_a, timeout: imaplib.IMAP4(*box.imap.server_address, timeout))
        return box

    yield open_box
    for box in opened:
        box.close()


def mail(text, sender=OWNER, to=ALIAS, subject="Tr: Facture", auth=None, html=None):
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, to, subject
    if auth:
        message["Authentication-Results"] = auth
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    return message.as_bytes()


def forward(box, text=OCTOBER, **kwargs):
    """Transfert du propriétaire vers son propre alias : le mail est dans ses envoyés."""
    box.deliver(mail(text, **kwargs), ("\\Sent",))


def issued(root):
    return sorted(p.stem for p in (root / "invoices").glob("*.json"))


@pytest.mark.parametrize("header", [GMAIL_FORWARD, APPLE_FORWARD])
@pytest.mark.parametrize("text, _count, total, _date", REFERENCES)
def test_a_forwarded_mail_is_read(mailbox, header, text, _count, total, _date):
    box = mailbox()
    forward(box, header + text)
    [billing], _, refused = inbox.pending()
    assert inbox.parse_mail(billing.text).total_ttc == total and refused == 0


def test_every_pending_mail_is_invoiced_once(root, mailbox, invoice):
    box = mailbox()
    forward(box, OCTOBER, subject="Octobre")
    forward(box, SEPTEMBER, subject="Septembre")
    result = invoice("inbox", answers=ACCEPT * 2)
    assert result.exit_code == 0, result.output
    # Dans l'ordre des prestations, pas des transferts : les numéros se suivent dans le temps.
    assert result.output.index("1/2 : Septembre") < result.output.index("2/2 : Octobre")
    assert issued(root) == ["0001-20260930-DEMO-CLIENT", "0002-20261031-DEMO-CLIENT"]
    assert "2 facture(s) créée(s), 0 gardée(s)" in result.output
    # Un nouveau transfert du même mail ne la repropose pas.
    forward(box, OCTOBER)
    assert "Aucune facturation à traiter" in invoice("inbox", answers=[]).output
    # La boîte est lue sans être modifiée.
    assert not [c for c in box.commands if "STORE" in c or c.startswith("SELECT")]


def test_missing_information_is_asked_in_the_terminal(root, mailbox, invoice):
    box = mailbox()
    forward(box, "31/12/2026 Suivi (65€ /j) 6j\nTotal : 390 € TTC\nSiren : 987654321\n")
    result = invoice("inbox", answers=["6j", "", "12", "o"])
    assert "sans quantité" in result.output
    assert issued(root) == ["0012-20261231-DEMO-CLIENT"]


@pytest.mark.parametrize("keep, proposed_again", [("o", True), ("n", False)])
def test_a_refused_invoice_is_kept_or_dropped(root, mailbox, invoice, keep, proposed_again):
    forward(mailbox())
    result = invoice("inbox", answers=["", "", "n", keep])
    assert result.exit_code == 0 and issued(root) == []
    assert bool(inbox.pending()[0]) is proposed_again


def test_a_blocked_mail_does_not_block_the_next(root, mailbox, invoice):
    box = mailbox()
    forward(box, AUGUST.replace("615,00", "600,00"))
    forward(box, OCTOBER)
    result = invoice("inbox", answers=["", "", *ACCEPT])
    assert "écart 15,00 €" in result.output
    assert issued(root) == ["0001-20261031-DEMO-CLIENT"]
    assert "1 facture(s) créée(s), 1 gardée(s)" in result.output


def test_interrupting_one_mail_offers_the_next(root, mailbox, invoice, monkeypatch):
    from invoice import cli

    box = mailbox()
    forward(box, SEPTEMBER)
    forward(box, OCTOBER)
    create, calls = cli._create, []

    def interrupted_once(text):
        calls.append(text)
        if len(calls) == 1:
            raise cli.typer.Abort
        return create(text)

    monkeypatch.setattr(cli, "_create", interrupted_once)
    result = invoice("inbox", answers=["", *ACCEPT])
    assert "Interrompu" in result.output and issued(root) == ["0001-20261031-DEMO-CLIENT"]
    assert len(inbox.pending()[0]) == 1


def test_stopping_the_command_keeps_the_mail(root, mailbox, invoice):
    forward(mailbox())
    assert invoice("inbox", answers=[""]).exit_code == 1
    assert issued(root) == [] and len(inbox.pending()[0]) == 1


def test_each_billing_of_a_thread_is_offered(root, mailbox, invoice):
    box = mailbox()
    planning = "18/11/2026 Live Cours (3h)\n19/11/2026 Live Q&R (2h)\n"
    forward(box, f"{GMAIL_FORWARD}{OCTOBER}{REPLY}{SEPTEMBER}\n----------\nMerci{REPLY}{planning}")
    result = invoice("inbox", answers=ACCEPT * 2)
    assert "Facturation 2/2" in result.output
    assert issued(root) == ["0001-20260930-DEMO-CLIENT", "0002-20261031-DEMO-CLIENT"]
    # Le mois suivant cite les facturations déjà faites : elles ne reviennent pas.
    forward(box, f"{GMAIL_FORWARD}{AUGUST}{REPLY}{OCTOBER}{REPLY}{SEPTEMBER}")
    assert [inbox.parse_mail(b.text).total_ttc for b in inbox.pending()[0]] == [615]


def test_work_already_invoiced_elsewhere_is_flagged(root, mailbox, invoice):
    invoice("new", "--yes", mail=OCTOBER)
    # Un rectificatif : une ligne de plus, le reste est déjà facturé.
    forward(mailbox(), OCTOBER.replace("Total : 2 385€", "31/10/2026 Oubli (1h)\nTotal : 2 460€"))
    result = invoice("inbox", answers=["", "", "", "n"])
    assert "prestation(s) déjà sur la facture 0001-20261031-DEMO-CLIENT" in result.output
    assert len(issued(root)) == 1


def test_a_mail_without_billing_is_reported_once_and_never_offered(root, mailbox, invoice):
    box = mailbox()
    forward(box, "Bonjour", subject="Bonjour")
    forward(box, SEPTEMBER)
    result = invoice("inbox", answers=ACCEPT)
    assert "Mail sans facturation, ignoré : Bonjour" in result.output
    assert "Facturation 1/1" in result.output and len(issued(root)) == 1
    assert "Bonjour" not in invoice("inbox", answers=[]).output


def test_dedicated_mailbox_needs_gmails_own_verdict(mailbox):
    box = mailbox(DEDICATED)
    box.deliver(mail(OCTOBER, to=DEDICATED))
    assert inbox.pending() == ([], [], 1)
    box.deliver(mail(OCTOBER, to=DEDICATED, auth=PASS.format("gmail.com")))
    assert len(inbox.pending()[0]) == 1


@pytest.mark.parametrize("sender, auth", [
    ("pirate@evil.example", PASS.format("evil.example")),
    (OWNER, None),
    (OWNER, "mx.google.com; dmarc=fail header.from=gmail.com"),
    (OWNER, PASS.format("gmail.com.evil.example")),
    (OWNER, PASS.format("evil.example")),
    (OWNER, "evil.example; dmarc=pass header.from=gmail.com"),
    (f"{OWNER}, pirate@evil.example", PASS.format("gmail.com")),
])
def test_a_forged_sender_is_ignored(mailbox, invoice, sender, auth):
    box = mailbox()
    box.deliver(mail(OCTOBER, sender=sender, auth=auth))
    output = invoice("inbox", answers=[]).output
    assert "1 mail(s) ignoré(s)" in output and "Aucune facturation" in output


def test_a_labelled_mail_needs_no_forward(mailbox):
    box = mailbox()
    box.deliver(mail(SEPTEMBER, sender="compta@client.example", to=OWNER), ("compta",))
    assert len(inbox.pending()[0]) == 1


def test_html_and_wrapped_lines_are_read(mailbox):
    lines = "".join(f"<div>{line}</div>\r\n" for line in OCTOBER.splitlines())
    box = mailbox()
    forward(box, "voir la version HTML", html=f"<style>p {{}}</style>{lines}")
    wrapped = OCTOBER.replace("Dev IA Promo B Live Mentorat - 12h30 - 14h00 (1,5h)",
                              "Dev IA Promo B Live Mentorat avec les équipes et le jury\n> (1,5h)")
    forward(box, "\n".join(f"> {line}" for line in wrapped.splitlines()))
    billings, *_ = inbox.pending()
    assert [len(inbox.parse_mail(b.text).lines) for b in billings] == [13, 13]
    assert all(line.quantity for b in billings for line in inbox.parse_mail(b.text).lines)


def test_a_mail_cannot_drive_the_terminal(mailbox):
    box = mailbox()
    forward(box, OCTOBER.replace("Promo B", "Promo \x1b[2JB"), subject="Facture\x1b]0;x\x07")
    [billing], *_ = inbox.pending()
    assert not [c for c in billing.text + billing.subject if c != "\n" and not c.isprintable()]


def test_an_oversized_mail_is_not_downloaded(mailbox, monkeypatch):
    monkeypatch.setattr(inbox, "MAX_SIZE", 100)
    box = mailbox()
    forward(box)
    assert inbox.pending()[:2] == ([], ["Tr: Facture"])
    assert not [c for c in box.commands if "BODY.PEEK[]" in c]


def test_the_password_never_shows(mailbox, invoice, monkeypatch):
    mailbox()
    monkeypatch.setattr(inbox, "_password", lambda: "secret-faux")
    result = invoice("inbox", answers=[])
    assert result.exit_code == 1 and "boîte injoignable" in result.stderr
    assert "secret-faux" not in result.output


def test_a_terminal_is_required(root, invoice):
    result = invoice("inbox")
    assert result.exit_code == 1 and "terminal" in result.stderr


@pytest.mark.parametrize("changes, message", [
    ({"address": OWNER}, "doit être un alias"),
    ({"address": "x"}, "adresse invalide"),
    ({"label": "a b"}, "champ 'label'"),
    ({"password": "x"}, "champ 'password' inconnu"),
])
def test_invalid_configuration_is_named(root, invoice, changes, message):
    config = {"address": ALIAS, "owner": OWNER} | changes
    (root / "config" / "inbox.json").write_text(json.dumps(config))
    result = invoice("inbox", answers=[])
    assert result.exit_code == 1 and message in result.stderr
