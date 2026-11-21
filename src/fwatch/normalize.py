import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DOCKET_RE = re.compile(r"^F-\d{6}-\d{2}$")
ZERO_WIDTH_RE = re.compile("[\u200b\u200c\u200d\u2060\ufeff]")


class ValidationError(ValueError):
    """A value is unusable; the pipeline should quarantine that listing."""


def clean_ws(s: str) -> str:
    s = ZERO_WIDTH_RE.sub("", s or "")
    return re.sub(r"\s+", " ", s).strip()


def to_iso_date(s: str) -> str:
    s = clean_ws(s)
    try:
        return datetime.strptime(s, "%m/%d/%Y").date().isoformat()
    except ValueError as e:
        raise ValidationError(f"bad date: {s!r}") from e


def to_decimal(s: str) -> Decimal:
    s = clean_ws(s).replace("$", "").replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation as e:
        raise ValidationError(f"bad amount: {s!r}") from e


def split_block_lot(s: str) -> tuple[str, str]:
    parts = clean_ws(s).split(" ", 1)
    if len(parts) != 2:
        raise ValidationError(f"bad block/lot: {s!r}")
    return parts[0], parts[1]


def clean_docket(s: str) -> str:
    s = clean_ws(s).upper()
    if not s:
        raise ValidationError("empty docket")
    return s


def docket_is_standard(s: str) -> bool:
    return DOCKET_RE.match(clean_ws(s).upper()) is not None


def is_stale(iso_date: str, today: date | None = None, status: str = "") -> bool:
    today = today or date.today()
    if clean_ws(status):
        return False
    return date.fromisoformat(iso_date) < today