from datetime import datetime

import pytest

from fwatch.diff import CHANGED, NEW, REMOVED, Event
from fwatch.digest import describe_changes, format_digest, save_digest

WHEN = datetime(2026, 12, 7, 16, 49, 24)


def changed(sheriff_no, **changes):
    return Event(CHANGED, ("warren", sheriff_no), dict(changes))


# --- describe_changes: one listing's changes as one readable line ---------

def test_one_field_reads_old_to_new():
    assert (describe_changes({"sale_date": ["2026-12-07", "2027-01-11"]})
            == "sale_date: 2026-12-07 -> 2027-01-11")


@pytest.mark.parametrize("empty", ["", None, "None"])
def test_empty_values_show_as_blank(empty):
    assert (describe_changes({"status": [empty, "SOLD $165,000"]})
            == "status: (blank) -> SOLD $165,000")


def test_several_fields_are_joined_in_order():
    text = describe_changes({"sale_date": ["2026-12-07", "2027-01-11"],
                             "upset_amount": ["369500.00", "384000.00"]})
    assert text == ("sale_date: 2026-12-07 -> 2027-01-11; "
                    "upset_amount: 369500.00 -> 384000.00")


def test_no_changes_is_an_empty_string():
    assert describe_changes({}) == ""


# --- format_digest: the whole report for one run ---------------------------

def test_header_names_the_run_time_and_counts():
    events = [changed("25000325", sale_date=["2026-12-07", "2027-01-11"]),
              Event(REMOVED, ("warren", "26000999"))]
    lines = format_digest(events, run_id=2, when=WHEN).splitlines()
    assert lines[0] == "Fwatch digest - run 2 - 2026-12-07 16:49"
    assert lines[1] == "0 new, 1 changed, 1 removed"


def test_events_are_grouped_new_then_changed_then_removed():
    events = [Event(REMOVED, ("warren", "1")),
              changed("2", status=["", "BANKRUPTCY"]),
              Event(NEW, ("warren", "3"))]
    text = format_digest(events, run_id=5, when=WHEN)
    assert text.index("NEW (1)") < text.index("CHANGED (1)") < text.index("REMOVED (1)")
    assert "  #3  new listing" in text
    assert "  #2  status: (blank) -> BANKRUPTCY" in text
    assert "  #1  no longer on the page" in text


def test_empty_groups_are_left_out():
    text = format_digest([changed("2", status=["", "SOLD $100"])], run_id=5, when=WHEN)
    assert "NEW" not in text
    assert "REMOVED" not in text


# --- save_digest: write it to a file, only when there is news --------------

def test_no_events_writes_nothing(tmp_path):
    out = tmp_path / "digests"
    assert save_digest(out, [], run_id=3, when=WHEN) is None
    assert not out.exists()


def test_events_are_written_to_a_dated_file(tmp_path):
    out = tmp_path / "digests"
    events = [changed("26000001", status=["", "SOLD $165,000"])]
    path = save_digest(out, events, run_id=2, when=WHEN)
    assert path == out / "digest_2026-12-07T164924.txt"
    assert path.read_text(encoding="utf-8") == format_digest(events, run_id=2, when=WHEN)


def test_a_digest_is_never_overwritten(tmp_path):
    events = [changed("26000001", status=["", "SOLD $165,000"])]
    save_digest(tmp_path, events, run_id=2, when=WHEN)
    with pytest.raises(FileExistsError):
        save_digest(tmp_path, events, run_id=2, when=WHEN)