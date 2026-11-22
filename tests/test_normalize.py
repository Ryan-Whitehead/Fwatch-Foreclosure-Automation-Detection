from datetime import date
from decimal import Decimal

import pytest

from fwatch.normalize import (
    ValidationError,
    clean_docket,
    clean_ws,
    docket_is_standard,
    is_stale,
    split_block_lot,
    to_decimal,
    to_iso_date,
)


# ---------- clean_ws ----------

def test_clean_ws_collapses_and_strips():
    assert clean_ws("  45.01 \n   2 ") == "45.01 2"


def test_clean_ws_handles_none():
    assert clean_ws(None) == ""


def test_clean_ws_removes_zero_width_characters():
    assert clean_ws("\u200b") == ""
    assert clean_ws("ab\u200bc") == "abc"


# ---------- to_iso_date ----------

def test_to_iso_date_with_and_without_zero_padding():
    assert to_iso_date("1/11/2027") == "2027-01-11"
    assert to_iso_date("02/08/2026") == "2026-02-08"


def test_to_iso_date_strips_whitespace():
    assert to_iso_date("  1/11/2027 ") == "2027-01-11"


@pytest.mark.parametrize("bad", ["13/45/2026", "2027-01-11", ""])
def test_to_iso_date_rejects_bad_input(bad):
    with pytest.raises(ValidationError):
        to_iso_date(bad)


# ---------- to_decimal ----------

@pytest.mark.parametrize(
    "text, expected",
    [
        ("345,200.00", "345200.00"),
        ("$250,000.00", "250000.00"),
        ("$ 68,000.00", "68000.00"),   # space after the dollar sign
        ("$231,000", "231000"),        # no cents
        ("$146955.89", "146955.89"),   # no comma
    ],
)
def test_to_decimal_handles_page_formats(text, expected):
    assert to_decimal(text) == Decimal(expected)


@pytest.mark.parametrize("bad", ["abc", ""])
def test_to_decimal_rejects_bad_input(bad):
    with pytest.raises(ValidationError):
        to_decimal(bad)


# ---------- split_block_lot ----------

@pytest.mark.parametrize(
    "text, expected",
    [
        ("45.01   2", ("45.01", "2")),
        ("38.02 1", ("38.02", "1")),
        ("12 7 A", ("12", "7 A")),     # lot keeps any extra text
    ],
)
def test_split_block_lot(text, expected):
    assert split_block_lot(text) == expected


@pytest.mark.parametrize("bad", ["45.01", "", "  45.01  "])
def test_split_block_lot_rejects_missing_lot(bad):
    with pytest.raises(ValidationError):
        split_block_lot(bad)


# ---------- dockets ----------

@pytest.mark.parametrize("docket", ["F-009999-26", "F-003527-24"])
def test_standard_dockets(docket):
    assert docket_is_standard(docket) is True


@pytest.mark.parametrize(
    "docket",
    [
        # real formats seen on the live page
        "F-6708-25", "SWC-F-005807-24", "F-3114.25", "F-25000629", "F-0007232-23",
        # cases that prove the start and end anchors work
        "F-9999-26", "XF-009999-26", "F-009999-26X", "F-009999-2026", "BADDOCKET",
    ],
)
def test_odd_dockets_are_flagged_not_rejected(docket):
    assert docket_is_standard(docket) is False
    assert clean_docket(docket) == docket


def test_docket_is_cleaned_and_uppercased():
    assert clean_docket(" f-009999-26 ") == "F-009999-26"


@pytest.mark.parametrize("bad", ["", "   ", "\u200b"])
def test_empty_docket_is_rejected(bad):
    with pytest.raises(ValidationError):
        clean_docket(bad)


# ---------- is_stale ----------

def test_is_stale_only_when_past_and_no_status():
    today = date(2026, 11, 17)
    assert is_stale("2026-11-16", today) is True
    assert is_stale("2026-11-16", today, status="SOLD $100") is False
    assert is_stale("2026-11-16", today, status="CANCELLED") is False
    assert is_stale("2026-11-16", today, status="\u200b") is True   # invisible char = no status
    assert is_stale("2026-11-17", today) is False                   # a sale today is not stale
    assert is_stale("2027-01-11", today) is False
