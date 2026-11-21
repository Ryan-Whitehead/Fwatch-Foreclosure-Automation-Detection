import pytest

from fwatch.normalize import ValidationError, to_iso_date, clean_ws, to_decimal 
from decimal import Decimal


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