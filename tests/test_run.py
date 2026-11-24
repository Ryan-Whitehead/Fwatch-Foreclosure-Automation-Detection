import re
from datetime import datetime, timedelta    
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from fwatch import store
from fwatch.diff import CHANGED, NEW, REMOVED
from fwatch.fetch import FetchError, Fetched, sha256_hex
from fwatch.parsers.warren import CARD_STEM
from fwatch.run import BASELINE, FAILED, OK,UNCHANGED, RunSettings, run_once

FIXTURE = Path(__file__).parent / "fixtures"/ "warren_sample.html"

class Clock:
    """A fake clock: every call moves one minute forward."""
    def __init__(self):
        self.now = datetime(2026, 11, 24, 10, 0, 0)

    def __call__(self):
        self.now += timedelta(minutes=1)
        return self.now

def fetcher_for(html):
    def fetcher(url, **kwargs):
        content = html.encode("utf-8")
        return Fetched(html=html, content=content, sha256=sha256_hex(content))
    return fetcher


def drop_cards(html, *sheriff_nos):
    """Return the page with the cards for these sheriff numbers removed."""
    soup = BeautifulSoup(html, "html.parser")
    for card in soup.find_all(id=re.compile(rf"^{CARD_STEM}__")):
        if any(n in card.get_text() for n in sheriff_nos):
            card.decompose()
    return str(soup)


@pytest.fixture
def html():
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture
def conn():
    c = store.connect(":memory:")
    yield c
    c.close()


@pytest.fixture
def settings(tmp_path):
    return RunSettings(source="warren", url="https://example.test/page",
                       user_agent="fwatch-test (me@university.test)",
                       raw_dir=tmp_path / "raw")


@pytest.fixture
def clock():
    return Clock()


def do_run(conn, settings, clock, html):
    return run_once(conn, settings, fetcher=fetcher_for(html), clock=clock)


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def snapshots(settings):
    return sorted(Path(settings.raw_dir).glob("*.html.gz"))


# ---------- the first run ----------

def test_first_run_is_a_silent_baseline(conn, settings, clock, html):
    outcome = do_run(conn, settings, clock, html)
    assert outcome.status == BASELINE
    assert outcome.exit_code == 0
    assert outcome.events == []
    assert len(store.load_active(conn, "warren")) == 10
    assert count(conn, "events") == 0                # 10 "new" events would be noise


def test_run_row_records_the_evidence(conn, settings, clock, html):
    outcome = do_run(conn, settings, clock, html)
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (outcome.run_id,)).fetchone()
    assert row["status"] == BASELINE
    assert row["page_sha256"] == sha256_hex(html.encode("utf-8"))
    assert (row["card_count"], row["reported_count"]) == (10, 64)
    assert "64" in row["note"]                       # the count-mismatch warning
    assert row["finished_at"] > row["started_at"]
    assert len(snapshots(settings)) == 1


def test_quarantined_cards_are_saved_not_lost(conn, settings, clock, html):
    outcome = do_run(conn, settings, clock, html.replace("1/11/2027", "not a date"))
    assert outcome.status == BASELINE
    assert len(store.load_active(conn, "warren")) == 9
    assert count(conn, "quarantine") == 1


# ---------- later runs ----------

def test_identical_page_is_unchanged_and_not_saved_twice(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    outcome = do_run(conn, settings, clock, html)
    assert outcome.status == UNCHANGED
    assert outcome.exit_code == 0
    assert len(snapshots(settings)) == 1             # no duplicate snapshot


def test_changed_amount_produces_a_changed_event(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    outcome = do_run(conn, settings, clock, html.replace("$ 68,000.00", "$ 70,000.00"))
    assert outcome.status == OK
    assert [(e.kind, e.key) for e in outcome.events] == [(CHANGED, ("warren", "24000060"))]
    assert outcome.events[0].changes == {"upset_amount": ["68000.00", "70000.00"]}
    assert store.load_events(conn, outcome.run_id) == outcome.events
    assert len(snapshots(settings)) == 2


def test_vanished_listing_is_a_removed_event(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    outcome = do_run(conn, settings, clock, drop_cards(html, "26000514"))
    assert outcome.status == OK
    assert [(e.kind, e.key) for e in outcome.events] == [(REMOVED, ("warren", "26000514"))]
    assert len(store.load_active(conn, "warren")) == 9


def test_listing_that_returns_is_new_again(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    do_run(conn, settings, clock, drop_cards(html, "26000514"))
    outcome = do_run(conn, settings, clock, html)
    assert [(e.kind, e.key) for e in outcome.events] == [(NEW, ("warren", "26000514"))]
    assert len(store.load_active(conn, "warren")) == 10


# ---------- failures leave the data alone ----------

def test_fetch_failure_is_recorded_and_changes_nothing(conn, settings, clock, html):
    do_run(conn, settings, clock, html)

    def broken(url, **kwargs):
        raise FetchError("HTTP 503 from the server")

    outcome = run_once(conn, settings, fetcher=broken, clock=clock)
    assert outcome.status == FAILED
    assert outcome.exit_code == 1
    assert "503" in outcome.message
    assert len(store.load_active(conn, "warren")) == 10
    row = conn.execute("SELECT * FROM runs WHERE id = ?", (outcome.run_id,)).fetchone()
    assert (row["status"], row["finished_at"] is not None) == (FAILED, True)


def test_layout_change_fails_but_keeps_the_evidence(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    outcome = do_run(conn, settings, clock, html.replace("Upset Amount", "Upset Amt"))
    assert outcome.status == FAILED
    assert "Upset Amount" in outcome.message
    assert len(snapshots(settings)) == 2             # we kept the page that broke us
    assert len(store.load_active(conn, "warren")) == 10


def test_mass_removal_is_not_trusted(conn, settings, clock, html):
    do_run(conn, settings, clock, html)
    six = ["26000514", "26000576", "26000463", "25000791", "26000501", "26000127"]
    outcome = do_run(conn, settings, clock, drop_cards(html, *six))
    assert outcome.status == FAILED
    assert "vanished" in outcome.message
    assert len(store.load_active(conn, "warren")) == 10     # nothing was removed
    assert count(conn, "events") == 0


def test_unexpected_error_is_recorded_then_raised(conn, settings, clock):
    def buggy(url, **kwargs):
        raise ZeroDivisionError("bug in my code")

    with pytest.raises(ZeroDivisionError):
        run_once(conn, settings, fetcher=buggy, clock=clock)
    row = conn.execute("SELECT * FROM runs").fetchone()
    assert row["status"] == FAILED
    assert row["note"].startswith("unexpected ZeroDivisionError")


def test_failed_run_does_not_count_as_a_baseline(conn, settings, clock, html):
    def broken(url, **kwargs):
        raise FetchError("down")

    run_once(conn, settings, fetcher=broken, clock=clock)
    outcome = do_run(conn, settings, clock, html)     # still the first success
    assert outcome.status == BASELINE    