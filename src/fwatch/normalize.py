import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

class ValidationError(ValueError):
  pass

def clean_ws(s: str) -> str:
  return re.sub(r"\s+", " ", s or "").strip()

def to_iso_date(s: str) -> str:
  s = clean_ws(s)
  try: 
    return datetime.strptime(s, "%m/%d/%Y").date().isoformat()
  except ValueError as e:
    raise ValidationError(f"bad date: {s!r}") from e

def to_decimal(s: str) -> Decimal:
  s = clean_ws(s).replace("$", "").replace(",","")
  try: 
    return Decimal(s)
  except InvalidOperation as e:
    raise ValidationError(f"bad amount: {s!r}") from e
    
  