"""Rendu réel ; ignoré si les bibliothèques système de WeasyPrint sont absentes."""

import pytest

from invoice import core, pdf
from invoice.mail import parse_mail
from tests.mails import OCTOBER

try:
    from weasyprint import HTML
except (ImportError, OSError):
    pytest.skip("bibliothèques de WeasyPrint absentes", allow_module_level=True)


@pytest.fixture
def build(issuer, client):
    items = [
        {"date": line.date, "description": line.description, "quantity": line.quantity,
         "unit": line.unit, "unit_price_ht": client["rates"][line.unit]}
        for line in parse_mail(OCTOBER).lines
    ]

    def run(count=13, **changes):
        issuer.update(changes)
        return core.build_record(issuer, client, (items * 3)[:count], "2026-10-31", "0001-20261031-DEMO-CLIENT")

    return run


@pytest.fixture
def html(monkeypatch):
    """Garde le HTML envoyé à WeasyPrint pour vérifier ce qui est affiché."""
    seen = []

    def capture(string, base_url):
        seen.append(string)
        return HTML(string=string, base_url=base_url)

    monkeypatch.setattr("weasyprint.HTML", capture)
    return seen


@pytest.mark.parametrize("count", [1, 13, 39])
def test_invoice_fits_on_one_a4_page(tmp_path, build, count):
    output = tmp_path / "facture.pdf"
    assert pdf.render(build(count), output, tmp_path / "absent.png") == 1
    assert output.read_bytes().startswith(b"%PDF")
    assert [p.name for p in tmp_path.iterdir()] == ["facture.pdf"]


def test_contact_and_legal_texts_are_shown_only_when_asked(tmp_path, build, html):
    record = build(show_contact=True)
    pdf.render(record, tmp_path / "a.pdf", tmp_path)
    for text in ("issuer@example.com", "M. Issuer", "Mentions légales", "exonération"):
        assert text in html[-1]
    del record["issuer"]["show_contact"], record["issuer"]["footer"]
    record["vat_rate"] = 20
    pdf.render(record, tmp_path / "b.pdf", tmp_path)
    for text in ("issuer@example.com", "M. Issuer", "Mentions légales", "exonération"):
        assert text not in html[-1]


def test_text_from_a_mail_is_escaped(tmp_path, build, html):
    record = build()
    record["items"][0]["description"] = "<img src='file:///etc/passwd'>"
    pdf.render(record, tmp_path / "a.pdf", tmp_path)
    assert "<img src='file" not in html[-1]
