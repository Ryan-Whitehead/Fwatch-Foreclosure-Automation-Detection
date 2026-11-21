import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

DOCKET_RE = re.compile(r"^F-\d{6}-\d{2}$")
STRICT = re.compile(r"^F-\d{6}-\d{2}$")
LOOSE  = re.compile(r"^F-\d{6}-\d{2}")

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
    
def split_block_lot(s: str) -> tuple[str, str]:
  parts = clean_ws(s).split(" ", 1)
  if len(parts) != 2:
    raise ValidationError(f"bad block/lot: {s!r}")
  return parts[0], parts[1]  

def check_docket(s: str) -> str:
    s = clean_ws(s).upper()
    if not DOCKET_RE.match(s):
        raise ValidationError(f"bad docket: {s!r}")
    return s