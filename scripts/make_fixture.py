"""Build a small, sanitized test fixture from a saved copy of the Warren page.

    PYTHONPATH=src python scripts/make_fixture.py RAW_HTML OUT_HTML

It picks one real card for each tricky case, replaces the defendant's name with
REDACTED and the street address with a made-up one, and writes only those cards
plus the page's count element.
"""
import sys
from datetime import date
from bs4 import BeautifulSoup

from fwatch.normalize import clean_ws, docket_is_standard, is_stale, to_iso_date
from fwatch.parsers.warren import (COUNT_LABEL_ID, COUNT_VALUE_ID, FIELD_STEMS,
                                   ID_RE)

TODAY = date(2026, 11, 22) # fixed for test choice, may change later

CASES = {
    "upcoming, plain": lambda f: (
        docket_is_standard(f["docket_no"]) and not f["status"]
        and to_iso_date(f["sale_date"]) >= TODAY.isoformat()
    ),
    "stale: past date, no status": lambda f: is_stale(
        to_iso_date(f["sale_date"]), TODAY, f["status"]
    ),
    "sold": lambda f: f["status"].upper().startswith("SOLD"),
    "cancelled": lambda f: f["status"].upper().startswith("CANCEL"),
    "bankruptcy": lambda f: f["status"].upper().startswith("BANKR"),
    "odd docket": lambda f: not docket_is_standard(f["docket_no"]),
    "date without zero padding": lambda f: len(f["sale_date"]) < 10,
    "amount with '$ '": lambda f: "$ " in f["upset_amount"],
    "amount without cents": lambda f: "." not in f["upset_amount"],
    "lot with letters": lambda f: any(c.isalpha() for c in f["lot"]),
}

def card_values(container):
    """Map field name -> cleaned text for one card container."""
    by_stem = {}
    for el in container.find_all(id=ID_RE):
        by_stem[ID_RE.match(el["id"]).group(1)] = clean_ws(el.get_text())
    return {name: by_stem.get(stem, "") for name, stem in FIELD_STEMS.items()}


def set_text(container, field, new_text):
    """Replace the visible text of one field's element."""
    stem = FIELD_STEMS[field]
    for el in container.find_all(id=ID_RE):
        if ID_RE.match(el["id"]).group(1) == stem:
            for i, node in enumerate(el.find_all(string=True)):
                node.replace_with(new_text if i == 0 else "")


def sanitize(container, number):
    set_text(container, "defendant", "REDACTED")
    set_text(container, "address", f"{100 + number} EXAMPLE STREET")


def main(raw_path, out_path):
    soup = BeautifulSoup(open(raw_path, encoding="utf-8").read(), "html.parser")

    containers = [e for e in soup.find_all(id=ID_RE) if e.find(id=ID_RE)]
    print(f"{len(containers)} cards found")

    chosen = []   # (case name, container)
    for name, test in CASES.items():
        for c in containers:
            if all(c is not other for _, other in chosen) and test(card_values(c)):
                chosen.append((name, c))
                break
        else:
            print(f"  no card found for: {name}")

    parts = ["<html><body>"]
    for tag_id in (COUNT_LABEL_ID, COUNT_VALUE_ID):
        parts.append(str(soup.find(id=tag_id)))
    print("\nWhat was chosen (compare these with the live page):")
    for number, (name, c) in enumerate(chosen, start=1):
        v = card_values(c)
        print(f"  {name:28} | {v['sheriff_no']} | {v['sale_date']:10} | "
              f"{v['docket_no']:16} | {v['upset_amount']:14} | {v['status'] or '-'} "
              f"| {v['address']}")
        sanitize(c, number)
        parts.append(f"<!-- case: {name} -->")
        parts.append(str(c))
    parts.append("</body></html>")
    open(out_path, "w", encoding="utf-8").write("\n".join(parts))
    print(f"\nwrote {out_path} with {len(chosen)} cards")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

