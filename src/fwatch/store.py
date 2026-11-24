"""SQLite storage: the schema, and small functions that read and write it.

Design rules:
  * These functions never commit. The caller wraps a whole run in
    `with conn:` so it is ONE transaction: all of it is saved, or none of it.
  * Money is stored as TEXT ("345200.00"). SQLite has no exact decimal type,
    and a REAL (binary float) would turn 0.1 into 0.1000000000000000055...
  * Rows are never deleted. A vanished listing gets `removed_run` set, so the
    history stays and the listing can come back later.
"""
import json
import sqlite3
from decimal import Decimal

from fwatch.diff import Event
from fwatch.models import Listing

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id             INTEGER PRIMARY KEY,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL DEFAULT 'running',
    page_sha256    TEXT,
    card_count     INTEGER,
    reported_count INTEGER,
    note           TEXT
);

CREATE TABLE IF NOT EXISTS listings (
    source         TEXT NOT NULL,
    sheriff_no     TEXT NOT NULL,
    docket_no      TEXT NOT NULL,
    block          TEXT NOT NULL,
    lot            TEXT NOT NULL,
    address        TEXT NOT NULL,
    municipality   TEXT NOT NULL,
    sale_date      TEXT NOT NULL,
    upset_amount   TEXT NOT NULL,
    plaintiff      TEXT NOT NULL,
    attorney_name  TEXT NOT NULL,
    attorney_phone TEXT NOT NULL,
    status         TEXT NOT NULL,
    flags          TEXT NOT NULL DEFAULT '[]',
    first_seen_run INTEGER NOT NULL REFERENCES runs(id),
    last_seen_run  INTEGER NOT NULL REFERENCES runs(id),
    removed_run    INTEGER REFERENCES runs(id),
    PRIMARY KEY (source, sheriff_no)
);

CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    source     TEXT NOT NULL,
    sheriff_no TEXT NOT NULL,
    kind       TEXT NOT NULL,      -- new | changed | removed
    detail     TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS quarantine (
    id         INTEGER PRIMARY KEY,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    source     TEXT NOT NULL,
    sheriff_no TEXT NOT NULL,
    reason     TEXT NOT NULL
);
"""

# Columns copied between a Listing and a row, in one place.
_FIELDS = ("docket_no", "block", "lot", "address", "municipality", "sale_date",
           "upset_amount", "plaintiff", "attorney_name", "attorney_phone",
           "status", "flags")


def connect(path) -> sqlite3.Connection:
    """Open (and if needed create) the database. Use ':memory:' in tests."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row           
    conn.execute("PRAGMA foreign_keys = ON")  
    conn.executescript(SCHEMA)
    return conn


# ---------- runs ----------

def start_run(conn, started_at: str) -> int:
    cur = conn.execute("INSERT INTO runs (started_at) VALUES (?)", (started_at,))
    return cur.lastrowid


def finish_run(conn, run_id, status, finished_at, *, page_sha256=None,
               card_count=None, reported_count=None, note=None) -> None:
    conn.execute(
        """UPDATE runs SET status = ?, finished_at = ?, page_sha256 = ?,
                           card_count = ?, reported_count = ?, note = ?
           WHERE id = ?""",
        (status, finished_at, page_sha256, card_count, reported_count, note, run_id),
    )

SUCCESS_STATUSES = ("ok", "baseline", "unchanged")
_MARKS = ", ".join("?" * len(SUCCESS_STATUSES)) 

def has_successful_run(conn) -> bool:
    row = conn.execute(
        f"SELECT 1 FROM runs WHERE status IN ({_MARKS}) LIMIT 1", SUCCESS_STATUSES
    ).fetchone()
    return row is not None

def last_page_hash(conn) -> str | None:
    """Fingerprint of the page from the most recent successful run."""
    row = conn.execute(
        f"""SELECT page_sha256 FROM runs
            WHERE status IN ({_MARKS}) AND page_sha256 IS NOT NULL
            ORDER BY id DESC LIMIT 1""",
        SUCCESS_STATUSES,
    ).fetchone()
    return row[0] if row else None

# ---------- listings ----------

def _to_params(listing: Listing) -> dict:
    d = listing.as_dict()                     
    d["flags"] = json.dumps(d["flags"])       
    return d


def _from_row(row: sqlite3.Row) -> Listing:
    data = {name: row[name] for name in _FIELDS}
    data["upset_amount"] = Decimal(data["upset_amount"])
    data["flags"] = json.loads(data["flags"])
    return Listing(source=row["source"], sheriff_no=row["sheriff_no"], **data)


def save_listings(conn, run_id: int, listings) -> None:
    """Insert new listings; update ones we already know; stamp last_seen_run."""
    columns = ("source", "sheriff_no") + _FIELDS
    placeholders = ", ".join(f":{c}" for c in columns)
    updates = ", ".join(f"{c} = excluded.{c}" for c in _FIELDS)
    sql = f"""
        INSERT INTO listings ({", ".join(columns)},
                              first_seen_run, last_seen_run)
        VALUES ({placeholders}, :run_id, :run_id)
        ON CONFLICT (source, sheriff_no) DO UPDATE SET
            {updates},
            last_seen_run = excluded.last_seen_run,
            removed_run = NULL
    """
    for listing in listings:
        conn.execute(sql, {**_to_params(listing), "run_id": run_id})


def mark_removed(conn, run_id: int, source: str) -> list[tuple[str, str]]:
    """Mark active listings of `source` that this run did not see.

    Call it only after a COMPLETE, successful parse of that source, or a bad
    fetch would "remove" everything.
    """
    rows = conn.execute(
        """SELECT source, sheriff_no FROM listings
           WHERE source = ? AND removed_run IS NULL AND last_seen_run < ?""",
        (source, run_id),
    ).fetchall()
    conn.execute(
        """UPDATE listings SET removed_run = ?
           WHERE source = ? AND removed_run IS NULL AND last_seen_run < ?""",
        (run_id, source, run_id),
    )
    return [(r["source"], r["sheriff_no"]) for r in rows]


def load_active(conn, source: str) -> dict[tuple[str, str], Listing]:
    """Every listing of `source` that is not marked removed, keyed by listing.key."""
    rows = conn.execute(
        "SELECT * FROM listings WHERE source = ? AND removed_run IS NULL",
        (source,),
    ).fetchall()
    listings = [_from_row(r) for r in rows]
    return {listing.key: listing for listing in listings}


# ---------- quarantine ----------

def save_quarantine(conn, run_id: int, source: str, items) -> None:
    conn.executemany(
        "INSERT INTO quarantine (run_id, source, sheriff_no, reason) VALUES (?, ?, ?, ?)",
        [(run_id, source, it["sheriff_no"], it["reason"]) for it in items],
    )

# ---------- events ----------

def save_events(conn, run_id: int, events) -> None:
    conn.executemany(
        """INSERT INTO events (run_id, source, sheriff_no, kind, detail)
           VALUES (?, ?, ?, ?, ?)""",
        [(run_id, e.key[0], e.key[1], e.kind, json.dumps(e.changes))
         for e in events],
    )


def load_events(conn, run_id: int) -> list[Event]:
    rows = conn.execute(
        "SELECT * FROM events WHERE run_id = ? ORDER BY id", (run_id,)
    ).fetchall()
    return [Event(r["kind"], (r["source"], r["sheriff_no"]), json.loads(r["detail"]))
            for r in rows]