"""One scheduled run, start to finish.

    fetch -> snapshot -> (unchanged?) -> parse -> diff -> save -> record the run

Every step is a function we already built and tested. This file only decides
the ORDER, and what counts as success, failure, or "do nothing".
Do you read these?
    """

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from fwatch import store 
from fwatch.diff import REMOVED, Event, diff, is_suspicious_removal
from fwatch.fetch import FetchError, fetch, save_snapshot
from fwatch.parsers.warren import SchemaDriftError, parse_warren

OK = "ok"
BASELINE = "baseline"
UNCHANGED = 'unchanged'
FAILED = "failed"

class RunAborted(RuntimeError):
  """We fetched and parsed, but the result is too strange to trust."""

@dataclass
class RunSettings:
  source: str
  url: str
  user_agent: str
  raw_dir: Path | str
  min_bytes: int = 0
  must_contain: str | None = None

@dataclass
class RunOutcome:
    run_id: int
    status: str
    message: str = ""
    events: list[Event] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 1 if self.status == FAILED else 0

    def summary(self) -> str:
        return f"run {self.run_id} {self.status}: {self.message}"


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")

def _fail(conn, run_id, when, message) -> RunOutcome:
   with conn:
      store.finish_run(conn, run_id, FAILED, _iso(when), note=message)
   return RunOutcome(run_id, FAILED, message)

def _execute(conn, settings, run_id, started, fetcher, clock) -> RunOutcome:
    fetched = fetcher(settings.url, user_agent=settings.user_agent,
                      min_bytes=settings.min_bytes, must_contain=settings.must_contain)

    # Same bytes as last time: nothing can have changed, so do nothing.
    if fetched.sha256 == store.last_page_hash(conn):
        message = "page identical to the last successful run"
        with conn:
            store.finish_run(conn, run_id, UNCHANGED, _iso(clock()),
                             page_sha256=fetched.sha256, note=message)
        return RunOutcome(run_id, UNCHANGED, message)

    # Keep the evidence BEFORE parsing, so a page that breaks us is still saved.
    save_snapshot(settings.raw_dir, settings.source, fetched.content, started)

    result = parse_warren(fetched.html, today=started.date())     # may raise drift
    previous = store.load_active(conn, settings.source)
    is_baseline = not store.has_successful_run(conn)
    events = diff(previous, result.listings)

    removed = [e for e in events if e.kind == REMOVED]
    if not is_baseline and is_suspicious_removal(len(previous), len(removed)):
        raise RunAborted(f"{len(removed)} of {len(previous)} listings vanished "
                         f"at once; not trusting this page")

    status = BASELINE if is_baseline else OK
    counts = Counter(e.kind for e in events)
    if is_baseline:
        message = f"first run: {len(result.listings)} listings recorded, no events"
        events = []
    else:
        message = (f"{counts['new']} new, {counts['changed']} changed, "
                   f"{counts['removed']} removed")
    if result.quarantined:
        message += f", {len(result.quarantined)} quarantined"

    # All the writes happen together: all saved, or none of it.
    with conn:
        store.save_listings(conn, run_id, result.listings)
        store.mark_removed(conn, run_id, settings.source)
        store.save_quarantine(conn, run_id, settings.source, result.quarantined)
        store.save_events(conn, run_id, events)
        store.finish_run(conn, run_id, status, _iso(clock()),
                         page_sha256=fetched.sha256, card_count=result.card_count,
                         reported_count=result.reported_count,
                         note="; ".join(result.warnings) or None)
    return RunOutcome(run_id, status, message, events)


def run_once(conn, settings: RunSettings, *, fetcher=fetch,
             clock=datetime.now) -> RunOutcome:
    started = clock()
    with conn:                                        # record "a run began" right away
        run_id = store.start_run(conn, _iso(started))
    try:
        return _execute(conn, settings, run_id, started, fetcher, clock)
    except (FetchError, SchemaDriftError, RunAborted) as e:
        return _fail(conn, run_id, clock(), str(e))   # expected kinds of failure
    except Exception as e:                            # a bug: record it, then re-raise
        _fail(conn, run_id, clock(), f"unexpected {type(e).__name__}: {e}")
        raise   