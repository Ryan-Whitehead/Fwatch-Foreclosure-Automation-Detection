import json
from decimal import Decimal

import pytest

from fwatch.diff import CHANGED, NEW, REMOVED, Event, diff, is_suspicious_removal
from fwatch.models import Listing


def make(sheriff_no="1", **overrides) -> Listing:
    data = dict(
        source="warren",
        sheriff_no=sheriff_no,
        docket_no="F-004347-26",
        block="123",
        lot="5",
        address="100 EXAMPLE STREET",
        municipality="HACKETTSTOWN",
        sale_date="2027-01-11",
        upset_amount=Decimal("345200.00"),
        plaintiff="Nations Lending Corp",
    )
    data.update(overrides)
    return Listing(**data)


def as_state(*listings):
    """What the store's load_active() returns: {key: Listing}."""
    return {listing.key: listing for listing in listings}


def test_identical_pages_produce_no_events():
    assert diff(as_state(make("1"), make("2")), [make("1"), make("2")]) == []


def test_new_listing():
    events = diff(as_state(make("1")), [make("1"), make("2")])
    assert events == [Event(NEW, ("warren", "2"))]


def test_removed_listing():
    events = diff(as_state(make("1"), make("2")), [make("1")])
    assert events == [Event(REMOVED, ("warren", "2"))]


def test_changed_status_records_old_and_new_value():
    events = diff(as_state(make()), [make(status="CANCELLED")])
    assert events == [Event(CHANGED, ("warren", "1"), {"status": ["", "CANCELLED"]})]


def test_several_changed_fields_are_all_reported():
    before = make(sale_date="2027-01-11", upset_amount=Decimal("345200.00"))
    after = make(sale_date="2027-02-08", upset_amount=Decimal("300000.00"))
    (event,) = diff(as_state(before), [after])
    assert event.kind == CHANGED
    assert event.changes == {
        "sale_date": ["2027-01-11", "2027-02-08"],
        "upset_amount": ["345200.00", "300000.00"],
    }


def test_same_amount_written_differently_is_not_a_change():
    before = make(upset_amount=Decimal("231000"))
    after = make(upset_amount=Decimal("231000.00"))
    assert diff(as_state(before), [after]) == []


def test_flags_alone_never_cause_an_event():
    # A listing turns "stale" just because time passes; the page did not change.
    before = make(flags=[])
    after = make(flags=["stale_date"])
    assert diff(as_state(before), [after]) == []


def test_first_run_reports_everything_as_new():
    events = diff({}, [make("1"), make("2")])
    assert [e.kind for e in events] == [NEW, NEW]


def test_events_come_out_in_a_stable_order():
    previous = as_state(make("5"), make("7"))
    current = [make("9"), make("5", status="SOLD $1")]     # 7 removed, 9 new
    events = diff(previous, current)
    assert [e.key[1] for e in events] == ["5", "7", "9"]
    assert [e.kind for e in events] == [CHANGED, REMOVED, NEW]


def test_event_detail_is_json_friendly():
    (event,) = diff(as_state(make()), [make(status="CANCELLED")])
    assert json.loads(json.dumps(event.changes)) == event.changes


@pytest.mark.parametrize("previous, removed, expected", [
    (100, 0, False),
    (100, 10, False),
    (100, 50, False),      # exactly half is still allowed
    (100, 51, True),       # more than half vanished: probably a bad page
    (100, 100, True),
    (4, 4, False),         # too few listings to judge
])
def test_suspicious_removal(previous, removed, expected):
    assert is_suspicious_removal(previous, removed) is expected