import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from fwatch.parsers.warren import SchemaDriftError, parse_warren

FIXTURE = Path(__file__).parent / "fixtures" / "warren_sample.html"
TODAY = date(2026, 11, 21)


@pytest.fixture
def html():
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture
def result(html):
    return parse_warren(html, today=TODAY)


@pytest.fixture
def by_no(result):
    return {listing.sheriff_no: listing for listing in result.listings}


def test_parses_every_card(result):
    assert result.card_count == 10
    assert len(result.listings) == 10
    assert result.quarantined == []


def test_plain_listing_fields(by_no):
    listing = by_no["26000514"]
    assert listing.source == "warren"
    assert listing.docket_no == "F-004347-26"
    assert (listing.block, listing.lot) == ("123", "5")
    assert listing.municipality == "HACKETTSTOWN"
    assert listing.sale_date == "2027-01-11"
    assert listing.upset_amount == Decimal("345200.00")
    assert listing.plaintiff == "Nations Lending Corp"
    assert listing.attorney_phone == "973-575-0707"
    assert listing.status == ""
    assert listing.flags == []


def test_sold_listing_keeps_its_status(by_no):
    listing = by_no["26000463"]
    assert listing.status == "SOLD $269,750"
    assert listing.flags == []          # past date, but it has an outcome


def test_odd_amount_formats(by_no):
    assert by_no["24000060"].upset_amount == Decimal("68000.00")     # "$ 68,000.00"
    assert by_no["25000325"].upset_amount == Decimal("231000")       # "$231,000"
    assert by_no["26000127"].upset_amount == Decimal("1686000.00")   # "$1,686,000.00"


def test_date_without_zero_padding(by_no):
    assert by_no["25000682"].sale_date == "2026-01-05"               # "1/05/2026"


def test_stale_flag_only_when_past_and_no_status(by_no):
    assert by_no["26000576"].flags == ["stale_date"]
    assert by_no["25000682"].flags == []        # past date, but CANCELLED


def test_odd_docket_is_flagged_not_quarantined(by_no):
    listing = by_no["26000127"]
    assert listing.docket_no == "F-6708-25"
    assert listing.flags == ["nonstandard_docket"]
    assert listing.lot == "20.01 and 20.01 QFarm"


def test_defendant_never_reaches_the_output(result):
    dumped = json.dumps([listing.as_dict() for listing in result.listings])
    assert "REDACTED" not in dumped
    assert "REDACTED" not in repr(result)


def test_count_mismatch_is_only_a_warning(result):
    assert result.reported_count == 64
    assert result.card_count == 10
    assert len(result.warnings) == 1
    assert "64" in result.warnings[0]


def test_keys_are_unique(result):
    assert len({listing.key for listing in result.listings}) == 10


def test_changed_label_is_schema_drift(html):
    broken = html.replace("Upset Amount", "Upset Amt")
    with pytest.raises(SchemaDriftError, match="Upset Amount"):
        parse_warren(broken, today=TODAY)


def test_page_without_cards_is_schema_drift():
    with pytest.raises(SchemaDriftError):
        parse_warren("<html><body></body></html>", today=TODAY)


def test_bad_card_is_quarantined_and_the_rest_still_parse(html):
    assert html.count("1/11/2027") == 1
    broken = html.replace("1/11/2027", "not a date")
    result = parse_warren(broken, today=TODAY)
    assert len(result.listings) == 9
    assert len(result.quarantined) == 1
    assert result.quarantined[0]["sheriff_no"] == "26000514"
    assert "bad date" in result.quarantined[0]["reason"]