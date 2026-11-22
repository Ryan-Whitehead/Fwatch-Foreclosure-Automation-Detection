"""Warren County page layout (a Wix site).

Each listing is a container element whose id looks like  comp-<stem>__<uuid>.
Inside it, every label and every value is its own element with the same id
shape. The <stem> is the same for a given field on every card; the <uuid> is
the card. We map stems to fields instead of reading labels and values in order.
"""
import re
from dataclasses import dataclass, field
from datetime import date

from bs4 import BeautifulSoup

from fwatch.models import Listing
from fwatch.normalize import (ValidationError, clean_docket, clean_ws,
                              docket_is_standard, is_stale, to_decimal,
                              to_iso_date)

SOURCE = "warren"

# comp-<stem>__uuid
ID_RE = re.compile(r"^(comp-[a-z0-9]+)__([0-9a-f-]{36})$")
# the elem that wraps one whole listing card
CARD_STEM = "comp-md3kyui6"

#val elems ->field names
FIELD_STEMS = {
  "sheriff_no": "comp-md3kyui75",
    "block": "comp-md3l5xrm",
    "lot": "comp-md3l6a3m",
    "address": "comp-md3l6udz",
    "municipality": "comp-md3mi6co",
    "sale_date": "comp-md3l8sas",
    "docket_no": "comp-md3mmjjs",
    "upset_amount": "comp-md3mminc",
    "plaintiff": "comp-md3me9el",
    "attorney_name": "comp-md3mmk02",
    "attorney_phone": "comp-md3mqfih",
    "status": "comp-md3l7m5p",     
    "defendant": "comp-md3metuv", 
}

# drift check for label elements to the text each must contain
LABEL_STEMS = {
    "comp-md3lidr6": "Sheriff's No",
    "comp-md3ljqu0": "Block/Lot",
    "comp-md3lkjjz": "Address",
    "comp-md3mh6ay": "Municipality",
    "comp-md3ljfgy": "Sales Date",
    "comp-md3mmi7c": "Upset Amount",
    "comp-md3mdpvw": "Plaintiff",
    "comp-md3mmj3l": "Docket No.",
    "comp-md3mf3p2": "Defendant",
    "comp-md3mmkfr": "Attorney Name",
    "comp-md3mqg3i": "Attorney Phone",
}

# Soft Warning: the page's Number of listings found 
COUNT_LABEL_ID = "comp-md3kyui25"
COUNT_VALUE_ID = "comp-md3kyui36"

class SchemaDriftError(RuntimeError):
  """The page layout cannot be trusted, trust no one lol"""

@dataclass
class ParseResult:
    listings: list[Listing] = field(default_factory=list)
    quarantined: list[dict] = field(default_factory=list)   
    warnings: list[str] = field(default_factory=list)
    card_count: int = 0
    reported_count: int | None = None

def _texts_by_stem(card) -> dict[str, str]:
    """Cleaned visible text of every element in one card, keyed by stem."""
    texts = {}
    for el in card.find_all(id=ID_RE):
        texts[ID_RE.match(el["id"]).group(1)] = clean_ws(el.get_text())
    return texts
  
def _reported_count(soup) -> int | None:
    el = soup.find(id=COUNT_VALUE_ID)
    text = clean_ws(el.get_text()) if el else ""
    return int(text) if text.isdigit() else None


def _label_problems(texts: dict[str, str]) -> list[str]:
    """Describe every label that is missing or has changed."""
    problems = []
    for stem, expected in LABEL_STEMS.items():
        actual = texts.get(stem)
        if actual != expected:
            problems.append(f"{stem}: expected {expected!r}, found {actual!r}")
    return problems


def _build_listing(texts: dict[str, str], today: date | None) -> Listing:
    v = {name: texts.get(stem, "") for name, stem in FIELD_STEMS.items()}

    sheriff_no = clean_ws(v["sheriff_no"])
    if not sheriff_no:
        raise ValidationError("empty sheriff_no")
    sale_date = to_iso_date(v["sale_date"])
    docket = clean_docket(v["docket_no"])
    status = clean_ws(v["status"])

    flags = []
    if not docket_is_standard(docket):
        flags.append("nonstandard_docket")
    if is_stale(sale_date, today, status):
        flags.append("stale_date")

    # v["defendant"] is never read, so it cannot reach a Listing.
    return Listing(
        source=SOURCE,
        sheriff_no=sheriff_no,
        docket_no=docket,
        block=clean_ws(v["block"]),
        lot=clean_ws(v["lot"]),
        address=clean_ws(v["address"]).upper(),
        municipality=clean_ws(v["municipality"]).upper(),
        sale_date=sale_date,
        upset_amount=to_decimal(v["upset_amount"]),
        plaintiff=clean_ws(v["plaintiff"]),
        attorney_name=clean_ws(v["attorney_name"]),
        attorney_phone=clean_ws(v["attorney_phone"]),
        status=status,
        flags=flags,
    )


def parse_warren(html: str, today: date | None = None) -> ParseResult:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.find_all(id=re.compile(rf"^{CARD_STEM}__"))
    if not cards:
        raise SchemaDriftError("no listing cards found on the page")

    result = ParseResult(card_count=len(cards), reported_count=_reported_count(soup))

    for card in cards:
        texts = _texts_by_stem(card)
        problems = _label_problems(texts)
        if problems:
            raise SchemaDriftError("; ".join(problems))
        try:
            listing = _build_listing(texts, today)
        except ValidationError as e:
            sheriff_no = texts.get(FIELD_STEMS["sheriff_no"], "")
            result.quarantined.append({"sheriff_no": sheriff_no, "reason": str(e)})
        else:
            result.listings.append(listing)

    if result.reported_count is not None and result.reported_count != result.card_count:
        result.warnings.append(
            f"page says {result.reported_count} listings, found {result.card_count} cards"
        )
    return result