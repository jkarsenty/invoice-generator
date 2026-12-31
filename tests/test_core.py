from decimal import Decimal

import pytest

from invoice import core


def item(quantity, price, unit="hour"):
    return {"date": "2026-10-01", "description": "x", "quantity": quantity, "unit": unit,
            "unit_price_ht": price}


def issued(number, client_id="demo"):
    day = number.split("-")[1]
    return {"number": number, "issue_date": f"{day[:4]}-{day[4:6]}-{day[6:]}",
            "client": {"id": client_id}}


def test_lines_are_rounded_then_vat_is_computed_once():
    amounts = core.totals([item(1, 0.125), item(1, 0.125), item(1, 10)], 20)
    assert amounts["lines"] == [Decimal("0.13"), Decimal("0.13"), Decimal("10.00")]
    assert (amounts["ht"], amounts["vat"], amounts["ttc"]) == (
        Decimal("10.26"), Decimal("2.05"), Decimal("12.31"))


def test_a_third_of_an_hour_is_billed_exactly():
    assert core.totals([item(1 + 20 / 60, 75)], 0)["ttc"] == 100


def test_check_total_names_the_gap():
    core.check_total(None, Decimal(10))
    core.check_total(10.0, Decimal("10.00"))
    with pytest.raises(ValueError, match="écart -5,00"):
        core.check_total(15, Decimal("10.00"))


def test_client_vat_rate_wins_even_at_zero():
    assert core.vat_rate({"vat_rate": 0}, {"default_vat_rate": 20}) == 0
    assert core.vat_rate({}, {"default_vat_rate": 10}) == 10
    assert core.vat_rate({}, {}) == 20


@pytest.mark.parametrize("raw", ["2026-10-31", "31/10/2026"])
def test_parse_date(raw):
    assert core.parse_date(raw) == "2026-10-31"


@pytest.mark.parametrize("raw", ["31/13/2026", "2026-02-30", "abc", "3"])
def test_parse_date_refuses(raw):
    with pytest.raises(ValueError, match="date invalide"):
        core.parse_date(raw)


def test_default_issue_date_is_the_end_of_the_last_month():
    assert core.default_issue_date(["2026-10-07", "2028-02-03"]) == "2028-02-29"


def test_parse_number():
    assert core.parse_number("9") == core.parse_number("0009-20261031-DEMO") == 9
    for raw in ("0", "abc", "9-x"):
        with pytest.raises(ValueError):
            core.parse_number(raw)


def test_sequence_is_per_client_in_2026_and_global_from_2027():
    invoices = [issued("0014-20261130-DEMO"), issued("0030-20261130-AUTRE", "autre"),
                issued("0002-20270131-AUTRE", "autre")]
    assert core.suggest_sequence(invoices, "2026-12-31", "demo", {}) == 15
    assert core.suggest_sequence(invoices, "2027-02-28", "demo", {}) == 3
    assert core.find_sequence(invoices, "2026-12-31", "demo", 30) is None
    assert core.find_sequence(invoices, "2027-02-28", "demo", 2) is invoices[2]


def test_first_invoice_number_starts_an_empty_series():
    assert core.suggest_sequence([], "2026-09-30", "demo", {"2026": 9}) == 9
    assert core.suggest_sequence([], "2027-01-31", "demo", {"2026": 9}) == 1


def test_record_freezes_parties_and_computes_the_due_date(issuer, client):
    record = core.build_record(issuer, client, [item(1, 75)], "2026-10-31", "0001-20261031-DEMO-CLIENT")
    assert record["due_date"] == "2026-11-30"
    assert "rates" not in record["client"]
    assert "expected_total_ttc" not in record
    client["name"] = "Autre"
    assert record["client"]["name"] == "Demo Client"


def test_pdf_name_supports_dashes_in_the_client_id():
    assert core.pdf_name("0001-20261031-DEMO-CLIENT") == "Facture DEMO-CLIENT 0001-20261031.pdf"


def test_quantity_display():
    assert core.fmt_quantity(1.5, "hour") == "1,5 h"
    assert core.fmt_quantity(1 + 20 / 60, "hour") == "1h20"
    assert core.fmt_quantity(10, "day") == "10 j"
    assert core.fmt_quantity(1, "fixed") == "1"
    assert core.fmt_money(2385) == "2 385,00"
