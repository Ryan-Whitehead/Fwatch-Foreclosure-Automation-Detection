import pytest

from fwatch.normalize import (
   ValidationError, check_docket, clean_ws, is_stale, 
   split_block_lot, to_decimal, to_iso_date
) 
from decimal import Decimal
from datetime import date 


   



def test_dates_with_and_without_zero_padding():
  assert to_iso_date("1/11/2027") == "2027-01-11"
  assert to_iso_date("02/08/2026") == "2026-02-08"

def test_bad_date_raises():
  with pytest.raises(ValidationError):
    to_iso_date("13/45/2026")

def test_clean_ws_collapses_and_strips():
  assert clean_ws("  45.01 \n   2 ") == "45.01 2"  

def test_clean_ws_handle_none():
  assert clean_ws(None) == ""  

def test_date_strips_whitespace():
  assert to_iso_date("  1/11/2027 ") == "2027-01-11" 

def test_money():
    assert to_decimal("345,200.00") == Decimal("345200.00")
    assert to_decimal("$250,000.00") == Decimal("250000.00")

def test_bad_money_raises():
    with pytest.raises(ValidationError):
        to_decimal("abc") 
         
def test_block_lot_split_with_messy_spaces():
    assert split_block_lot("45.01   2") == ("45.01", "2")
    assert split_block_lot("12 7 A") == ("12", "7 A")


def test_block_lot_missing_lot_raises():
    with pytest.raises(ValidationError):
        split_block_lot("45.01")


def test_docket_valid_and_normalized():
    assert check_docket("F-009999-26") == "F-009999-26"
    assert check_docket(" f-009999-26 ") == "F-009999-26"


@pytest.mark.parametrize("bad", ["BADDOCKET", "F-9999-26", "XF-009999-26", "F-009999-26X"])
def test_docket_rejects_bad(bad):
    with pytest.raises(ValidationError):
        check_docket(bad)


def test_is_stale():
    today = date(2026, 11, 17)
    assert is_stale("2026-11-16", today) is True
    assert is_stale("2026-11-17", today) is False   # a sale today is not stale
    assert is_stale("2027-01-11", today) is False
        