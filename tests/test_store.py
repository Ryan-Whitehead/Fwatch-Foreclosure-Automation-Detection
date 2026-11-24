import sqlite3
from decimal import Decimal

import pytest

from fwatch import store
from fwatch.models import Listing

def make(sheriff_no="26000514", **overrides) -> Listing:
    """Build a valid Listing; tests override only the fields they care about."""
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
        attorney_phone="973-575-0707",
    )
    data.update(overrides)
    return Listing(**data)

@pytest.fixture
def conn():
    c = store.connect(":memory:")
    yield c 
    c.close()

def new_run(conn, when="2026-11-22T10:00:00"):
    return store.start_run(conn,when)

def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---------- schema ----------

def test_connect_creates_all_tables(conn):
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"runs", "listings", "events", "quarantine"} <= names


def test_connect_twice_on_same_file_is_safe(tmp_path):
    path = tmp_path / "fwatch.db"
    store.connect(path).close()
    store.connect(path).close()      # CREATE TABLE IF NOT EXISTS: no error


# ---------- runs ----------

def test_run_lifecycle(conn):
    run_id = new_run(conn)
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    assert row["status"] == "running"
    assert row["finished_at"] is None

    store.finish_run(conn, run_id, "ok", "2026-11-22T10:00:05",
                     page_sha256="abc", card_count=100, reported_count=64,
                     note="page says 64 listings, found 100 cards")
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    assert row["status"] == "ok"
    assert row["finished_at"] == "2026-11-22T10:00:05"
    assert (row["card_count"], row["reported_count"]) == (100, 64)


def test_run_ids_increase(conn):
    assert new_run(conn) < new_run(conn)


# ---------- saving and loading ----------

def test_round_trip_preserves_every_field(conn):
    original = make(flags=["nonstandard_docket"], status="SOLD $269,750")
    store.save_listings(conn, new_run(conn), [original])
    loaded = store.load_active(conn, "warren")
    assert loaded[original.key] == original          # dataclass equality
    assert isinstance(loaded[original.key].upset_amount, Decimal)


def test_amount_is_stored_as_exact_text(conn):
    store.save_listings(conn, new_run(conn), [make(upset_amount=Decimal("1686000.00"))])
    raw = conn.execute("SELECT upset_amount FROM listings").fetchone()[0]
    assert raw == "1686000.00"


def test_saving_same_listing_twice_updates_instead_of_duplicating(conn):
    run1 = new_run(conn)
    store.save_listings(conn, run1, [make()])
    run2 = new_run(conn, "2026-11-22T22:00:00")
    store.save_listings(conn, run2, [make(status="CANCELLED")])

    assert count(conn, "listings") == 1
    row = conn.execute("SELECT * FROM listings").fetchone()
    assert row["status"] == "CANCELLED"              # new value wins
    assert row["first_seen_run"] == run1             # history is kept
    assert row["last_seen_run"] == run2


# ---------- removal ----------

def test_mark_removed_returns_and_hides_unseen_listings(conn):
    run1 = new_run(conn)
    store.save_listings(conn, run1, [make("1"), make("2")])
    run2 = new_run(conn)
    store.save_listings(conn, run2, [make("1")])            # "2" has vanished

    removed = store.mark_removed(conn, run2, "warren")
    assert removed == [("warren", "2")]
    assert set(store.load_active(conn, "warren")) == {("warren", "1")}
    assert count(conn, "listings") == 2                     # row kept, just marked


def test_mark_removed_ignores_other_sources_and_already_removed(conn):
    run1 = new_run(conn)
    store.save_listings(conn, run1, [make("1"), make("9", source="other")])
    run2 = new_run(conn)
    assert store.mark_removed(conn, run2, "warren") == [("warren", "1")]
    run3 = new_run(conn)
    assert store.mark_removed(conn, run3, "warren") == []   # nothing new to remove
    assert ("other", "9") in store.load_active(conn, "other")


def test_listing_that_comes_back_is_active_again(conn):
    run1 = new_run(conn)
    store.save_listings(conn, run1, [make()])
    run2 = new_run(conn)
    store.mark_removed(conn, run2, "warren")
    assert store.load_active(conn, "warren") == {}

    run3 = new_run(conn)
    store.save_listings(conn, run3, [make()])
    assert make().key in store.load_active(conn, "warren")


# ---------- quarantine ----------

def test_quarantine_is_recorded_per_run(conn):
    run_id = new_run(conn)
    store.save_quarantine(conn, run_id, "warren",
                          [{"sheriff_no": "26000514", "reason": "bad date: 'x'"}])
    row = conn.execute("SELECT * FROM quarantine").fetchone()
    assert (row["run_id"], row["source"]) == (run_id, "warren")
    assert row["sheriff_no"] == "26000514"
    assert "bad date" in row["reason"]


# ---------- transactions ----------

def test_exception_inside_with_block_rolls_everything_back(tmp_path):
    conn = store.connect(tmp_path / "fwatch.db")
    with pytest.raises(RuntimeError):
        with conn:                                   # one transaction
            run_id = store.start_run(conn, "2026-11-22T10:00:00")
            store.save_listings(conn, run_id, [make()])
            raise RuntimeError("crash halfway through a run")
    assert count(conn, "runs") == 0
    assert count(conn, "listings") == 0
    conn.close()


def test_foreign_keys_are_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        store.save_listings(conn, 999, [make()])

# ---------- events ----------

def test_events_round_trip(conn):
    from fwatch.diff import CHANGED, NEW, Event
    run_id = new_run(conn)
    events = [Event(NEW, ("warren", "1")),
              Event(CHANGED, ("warren", "2"), {"status": ["", "CANCELLED"]})]
    store.save_events(conn, run_id, events)
    assert store.load_events(conn, run_id) == events


def test_events_are_kept_per_run(conn):
    from fwatch.diff import NEW, Event
    run1, run2 = new_run(conn), new_run(conn)
    store.save_events(conn, run1, [Event(NEW, ("warren", "1"))])
    assert store.load_events(conn, run2) == []        

# ---------- run history helpers ----------

def test_no_successful_run_yet(conn):
    assert store.has_successful_run(conn) is False
    assert store.last_page_hash(conn) is None
    failed = new_run(conn)
    store.finish_run(conn, failed, "failed", "2026-11-22T10:00:01", note="boom")
    assert store.has_successful_run(conn) is False     # a failure does not count


def test_last_page_hash_is_from_the_latest_successful_run(conn):
    first = new_run(conn)
    store.finish_run(conn, first, "baseline", "t1", page_sha256="aaa")
    second = new_run(conn)
    store.finish_run(conn, second, "failed", "t2", page_sha256="bbb")   # ignored
    third = new_run(conn)
    store.finish_run(conn, third, "ok", "t3", page_sha256="ccc")
    assert store.has_successful_run(conn) is True
    assert store.last_page_hash(conn) == "ccc"    