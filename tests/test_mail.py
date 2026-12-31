import unicodedata

import pytest

from invoice.mail import parse_line, parse_mail, parse_quantity
from tests.mails import AUGUST, REFERENCES, SEPTEMBER


@pytest.mark.parametrize("mail, count, total, _date", REFERENCES)
def test_reference_mails(mail, count, total, _date):
    data = parse_mail(mail)
    assert len(data.lines) == count
    prices = {"hour": 75, "day": 65}
    assert sum(line.quantity * prices[line.unit] for line in data.lines) == total == data.total_ttc
    assert data.siren == "987654321"


def test_description_keeps_times_and_drops_quantity_and_rate_hint():
    first, _, last = parse_mail(AUGUST).lines
    assert first.description == "Dev IA Promo A Live Mentorat - 12h30 - 14h00"
    assert last.description == "Dev IA Promo A Suivi Q&R Discord"
    assert (last.unit, last.quantity) == ("day", 6)


def test_copy_paste_noise_is_tolerated():
    mail = (
        "• 07/10/2026 Live Mentorat - 12h30 - 14h00 (1,5\u00a0h)\r\n"
        "- 7/10/26 Live Cours (1h30)\r\n"
        "\t13/10/2026 Live RNCP (2 heures)\r\n"
        "31/10/2026 Suivi Discord (9 jours x 65\u202f€)\r\n"
        "Total : 2\u202f385,00\u00a0€ TTC\r\n"
        "SIREN : 987 654 321\r\n"
    )
    data = parse_mail(mail)
    assert [(line.date, line.unit, line.quantity) for line in data.lines] == [
        ("2026-10-07", "hour", 1.5),
        ("2026-10-07", "hour", 1.5),
        ("2026-10-13", "hour", 2),
        ("2026-10-31", "day", 9),
    ]
    assert (data.total_ttc, data.siren) == (2385, "987654321")


def test_decomposed_accents_from_macos_are_read():
    data = parse_mail(unicodedata.normalize("NFD", SEPTEMBER))
    assert data.client_hint["name"] == "DEMO CLIENT"
    line = parse_line(unicodedata.normalize("NFD", "30/09/2026 Discord (65€ /j) (3 unité)"))
    assert (line.unit, line.quantity) == ("day", 3)


@pytest.mark.parametrize("text, total", [
    ("Total : 1.570,00 € TTC", 1570),
    ("Total TTC : 1 570 €", 1570),
    ("Total : 1570,5 euros", 1570.5),
    ("Total : 500 € HT", None),
    ("Total : 500 euros HT", None),
    ("rien", None),
])
def test_announced_total(text, total):
    assert parse_mail(text).total_ttc == total


def test_client_hint_prefills_an_unknown_client():
    assert parse_mail(SEPTEMBER).client_hint == {
        "name": "DEMO CLIENT",
        "address": "25 AVENUE EXEMPLE",
        "postal_code": "69000",
        "city": "LYON",
        "siren": "987654321",
        "vat_number": "FR11987654321",
    }
    assert parse_mail("Bonjour").client_hint == {}


def test_time_range_gives_the_duration_unless_a_quantity_is_written():
    line = parse_line("09/09/2026 Live Mentorat - 12h30 - 14h00")
    assert (line.unit, line.quantity) == ("hour", 1.5)
    explicit = parse_line("22/09/2026 Live Cours - 18h30 - 21h30 (4h)")
    assert explicit.quantity == 4
    assert parse_line("22/09/2026 Live - 20h00 - 18h00").quantity is None


def test_what_cannot_be_read_is_left_for_the_caller_to_ask():
    assert parse_line("30/09/2026 Suivi Discord (3 unités)").quantity is None
    assert parse_line("10/06/2026 Live Cours").unit is None
    assert parse_line("31/13/2026 Live Cours (2h)").date is None
    assert parse_line("Bonjour, voici le détail") is None


@pytest.mark.parametrize("text, expected", [
    ("1,5h", ("hour", 1.5)),
    ("1.5 h", ("hour", 1.5)),
    ("1h30", ("hour", 1.5)),
    ("2 heures", ("hour", 2)),
    ("6j", ("day", 6)),
    ("9jx65€", ("day", 9)),
    ("1 forfait", ("fixed", 1)),
    ("3 unité", (None, 3)),
    ("3", None),
    ("0h", None),
    ("hour", None),
    ("18h30 - 20h30", None),
])
def test_parse_quantity(text, expected):
    assert parse_quantity(text) == expected
