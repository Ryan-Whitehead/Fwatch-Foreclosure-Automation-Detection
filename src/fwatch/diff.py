"""Compare what we stored last time with what the page shows now.

`diff` is a pure function: two inputs in, a list of events out. It touches no
database, no network and no clock, so it is easy to test exhaustively.
"""
from dataclasses import dataclass, field, fields

from fwatch.models import Listing

NEW = "new"
CHANGED = "changed"
REMOVED = "removed"

# Fields that identify a listing (source, sheriff_no) and fields we derive 
# (flags) are not "content". 
_NOT_CONTENT = {"source", "sheriff_no", "flags"}
CONTENT_FIELDS = tuple(
  f.name for f in fields(Listing) if f.name not in _NOT_CONTENT
)

@dataclass
class Event:
  kind: str
  key: tuple[str, str]
  changes: dict = field(default_factory=dict)

def _changes(old: Listing, new: Listing) -> dict:
  return {
    name: [str(getattr(old,name)), str(getattr(new, name))]
    for name in CONTENT_FIELDS
    if getattr(old,name) != getattr(new, name)
  }  

def diff(previous: dict, current: list[Listing]) -> list[Event]:
    """previous: {key: Listing} from the store; current: Listings parsed now."""
    current_by_key = {listing.key: listing for listing in current}
    events = []

    for key, listing in current_by_key.items():
        old = previous.get(key)
        if old is None:
            events.append(Event(NEW, key))
            continue
        changes = _changes(old, listing)
        if changes:
            events.append(Event(CHANGED, key, changes))

    for key in previous:
        if key not in current_by_key:
            events.append(Event(REMOVED, key))

    return sorted(events, key=lambda e: e.key)


def is_suspicious_removal(previous_count: int, removed_count: int,
                          max_fraction: float = 0.5, min_size: int = 10) -> bool:
    """True when so many listings vanished that the page is probably the problem.

    Sheriff sales do not end by the dozen. A half-loaded or changed page does.
    """
    if previous_count < min_size:
        return False
    return removed_count > previous_count * max_fraction
