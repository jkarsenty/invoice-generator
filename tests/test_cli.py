import json

import pytest

from invoice import cli
from tests.mails import AUGUST, OCTOBER, REFERENCES, SEPTEMBER

NUMBER = "0001-20260930-DEMO-CLIENT"


def files(root, folder):
    path = root / folder
    return sorted(p.name for p in path.iterdir()) if path.exists() else []


def written(root):
    return files(root, "invoices") + files(root, "output")


def record(root, number=NUMBER):
    return json.loads((root / "invoices" / f"{number}.json").read_text(encoding="utf-8"))


def edit(path, **changes):
    value = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(value | changes), encoding="utf-8")


@pytest.mark.parametrize("mail, count, total, issue_date", REFERENCES)
def test_reference_mails_need_only_enter(invoice, fake_pdf, mail, count, total, issue_date):
    result = invoice("new", mail=mail, answers=["", "", ""])
    assert result.exit_code == 0, result.output
    assert len(fake_pdf[0]["items"]) == count
    assert fake_pdf[0]["issue_date"] == issue_date
    assert fake_pdf[0]["expected_total_ttc"] == total


def test_without_terminal_a_complete_mail_is_issued(invoice, root):
    result = invoice("new", "--client", "demo-client", "--yes", mail=SEPTEMBER)
    assert result.exit_code == 0, result.output
    pdf = root / "output" / "Facture DEMO-CLIENT 0001-20260930.pdf"
    assert result.stdout.splitlines()[-1] == f"PDF : {pdf}"
    assert written(root) == [f"{NUMBER}.json", pdf.name]


@pytest.mark.parametrize("mail, args, message", [
    ("02/09/2026 Live\nSiren : 987654321", ["--yes"], 'ligne 1 sans quantité : "02/09/2026 Live"'),
    ("32/09/2026 Live (2h)\nSiren : 987654321", ["--yes"], "ligne 1 sans date valide"),
    ("02/09/2026 Live (1 forfait)\nSiren : 987654321", ["--yes"], "pas de tarif 'fixed'"),
    ("02/09/2026 Live (2h)\nSiren : 111111111", ["--yes"], "client inconnu (SIREN 111111111)"),
    ("Bonjour", ["--yes"], "aucune ligne datée"),
    (SEPTEMBER, ["--client", "autre", "--yes"], "client 'autre' inconnu"),
    (SEPTEMBER, ["--date", "31/13/2026", "--yes"], "date invalide"),
    (SEPTEMBER, ["--number", "x", "--yes"], "numéro invalide"),
    (SEPTEMBER.replace("112.50", "150"), ["--yes"], "écart -37,50 €"),
    (SEPTEMBER, [], "relancez avec --yes"),
])
def test_without_terminal_the_missing_information_is_named(invoice, root, mail, args, message):
    result = invoice("new", *args, mail=mail)
    assert result.exit_code == 1
    assert result.stderr.startswith("Erreur: ")
    assert message in result.stderr
    assert written(root) == []


def test_invalid_answers_are_asked_again_at_once(invoice, root):
    mail = "02/09/2026 Live Cours\n"
    answers = ["inconnu", "demo-client", "3", "hour", "3h", "31/13/2026", "", "abc", "", "peut-être", "o"]
    result = invoice("new", mail=mail, answers=answers)
    assert result.exit_code == 0, result.output
    for message in ("client 'inconnu' inconnu", "quantité invalide '3'", "quantité invalide 'hour'",
                    "date invalide", "numéro invalide 'abc'", "répondez o ou n"):
        assert message in result.output
    assert record(root)["items"][0]["quantity"] == 3


def test_manual_entry(invoice, root):
    answers = ["demo-client", "Live", "05/10/2026", "3h", "Discord", "", "6j", "", "", "", ""]
    result = invoice("new", mail="", answers=answers)
    assert result.exit_code == 0, result.output
    assert "615,00 €" in result.output
    items = record(root, "0001-20261031-DEMO-CLIENT")["items"]
    assert [i["date"] for i in items] == ["2026-10-05", "2026-10-05"]


def test_unknown_client_is_created_only_at_confirmation(invoice, root):
    (root / "clients" / "demo-client.json").unlink()
    fields = ["", "", "", "", "", "", "", "0", "75", "65"]
    refused = invoice("new", mail=AUGUST, answers=[*fields, "", "", "n"])
    assert refused.exit_code == 1
    assert files(root, "clients") == [] and written(root) == []

    accepted = invoice("new", mail=AUGUST, answers=[*fields, "", "", ""])
    assert accepted.exit_code == 0, accepted.output
    created = json.loads((root / "clients" / "demo-client.json").read_text(encoding="utf-8"))
    assert created["address"] == "25 AVENUE EXEMPLE"
    assert created["rates"] == {"hour": 75, "day": 65}


def test_unknown_siren_never_defaults_to_the_only_known_client(invoice, root):
    mail = OCTOBER.replace("987654321", "111111111")
    result = invoice("new", mail=mail, answers=[""])
    assert "[nouveau]" in result.output
    assert written(root) == []


def test_overwrite_must_be_confirmed(invoice, root):
    invoice("new", "--yes", mail=SEPTEMBER)
    # Refus : le numéro est redemandé, la première facture reste.
    result = invoice("new", mail=AUGUST, answers=["", "1", "n", "2", ""])
    assert result.exit_code == 0, result.output
    assert "faites plutôt un avoir" in result.output
    assert len(files(root, "invoices")) == 2
    # Accord : l'ancienne facture et son PDF disparaissent, même si la date a changé.
    result = invoice("new", mail=OCTOBER, answers=["", "1", "o", ""])
    assert result.exit_code == 0, result.output
    assert files(root, "invoices") == ["0001-20261031-DEMO-CLIENT.json", "0002-20260831-DEMO-CLIENT.json"]
    assert files(root, "output") == [
        "Facture DEMO-CLIENT 0001-20261031.pdf", "Facture DEMO-CLIENT 0002-20260831.pdf"]


@pytest.mark.parametrize("answers", [None, ["", ""]])
def test_yes_never_overwrites(invoice, root, answers):
    invoice("new", "--yes", mail=SEPTEMBER)
    result = invoice("new", "--yes", "--number", "1", mail=AUGUST, answers=answers)
    assert result.exit_code == 1
    assert f"numéro {NUMBER} déjà utilisé" in result.stderr
    assert len(record(root)["items"]) == 1


def test_an_orphan_pdf_is_not_overwritten_silently(invoice, root):
    (root / "output").mkdir()
    pdf = root / "output" / "Facture DEMO-CLIENT 0001-20260930.pdf"
    pdf.write_text("ancien")
    result = invoice("new", "--yes", mail=SEPTEMBER)
    assert result.exit_code == 1
    assert pdf.read_text() == "ancien"


def test_from_2027_another_clients_invoice_cannot_be_replaced(invoice, root, client):
    other = client | {"id": "autre", "siren": "111111111"}
    (root / "clients" / "autre.json").write_text(json.dumps(other), encoding="utf-8")
    invoice("new", "--yes", "--date", "2027-01-31", "--client", "autre", mail=SEPTEMBER)
    result = invoice("new", "--date", "2027-02-28", mail=AUGUST, answers=["1", "", ""])
    assert "pour un autre client" in result.output
    assert files(root, "invoices") == ["0001-20270131-AUTRE.json", "0002-20270228-DEMO-CLIENT.json"]


def test_a_failed_rendering_writes_nothing(invoice, root, monkeypatch):
    def fail(*_args):
        raise RuntimeError("échec du rendu PDF")

    monkeypatch.setattr(cli.pdf, "render", fail)
    result = invoice("new", "--yes", mail=SEPTEMBER)
    assert result.exit_code == 1
    assert "échec du rendu PDF" in result.stderr
    assert written(root) == []


def test_numbering_refuses_an_unreadable_invoice_but_list_goes_on(invoice, root):
    invoice("new", "--yes", mail=SEPTEMBER)
    invoice("new", "--yes", mail=AUGUST)
    (root / "invoices" / "0009-20260930-DEMO-CLIENT.json").write_text("{", encoding="utf-8")
    refused = invoice("new", "--yes", mail=OCTOBER)
    assert refused.exit_code == 1
    assert "numérotation impossible" in refused.stderr

    listed = invoice("list")
    assert listed.exit_code == 0
    assert listed.stdout.splitlines() == [
        "0002-20260831-DEMO-CLIENT | Demo Client | 31/08/2026 | 615,00 € TTC",
        "0001-20260930-DEMO-CLIENT | Demo Client | 30/09/2026 | 112,50 € TTC",
    ]
    assert "0009-20260930-DEMO-CLIENT.json illisible" in listed.stderr


def test_pdf_is_rendered_from_the_frozen_copies(invoice, root, fake_pdf):
    invoice("new", "--yes", mail=SEPTEMBER)
    edit(root / "clients" / "demo-client.json", name="Renommé", rates={"hour": 1})
    edit(root / "config" / "issuer.json", company_name="Autre")
    result = invoice("pdf", NUMBER)
    assert result.exit_code == 0, result.output
    assert fake_pdf[1] == fake_pdf[0]
    assert invoice("pdf", "../config/issuer").exit_code == 1


@pytest.mark.parametrize("path, changes, message", [
    ("config/issuer.json", {"siren": ""}, "champ 'siren' manquant"),
    ("config/issuer.json", {"default_vat_rate": 200}, "champ 'default_vat_rate' invalide"),
    ("clients/demo-client.json", {"vat_rat": 0}, "champ 'vat_rat' inconnu"),
    ("clients/demo-client.json", {"rates": {"live": 75}}, "champ 'rates' invalide ('live')"),
])
def test_invalid_files_name_the_field(invoice, root, path, changes, message):
    edit(root / path, **changes)
    result = invoice("new", "--client", "demo-client", "--yes", mail=SEPTEMBER)
    assert result.exit_code == 1
    assert message in result.stderr


def test_open_runs_after_the_invoice_is_saved(invoice, root, monkeypatch):
    opened = []
    monkeypatch.setattr(cli.subprocess, "run", lambda args, check: opened.append((args[1], written(root))))
    invoice("new", "--yes", "--open", mail=SEPTEMBER)
    assert opened[0][0].exists() and f"{NUMBER}.json" in opened[0][1]
