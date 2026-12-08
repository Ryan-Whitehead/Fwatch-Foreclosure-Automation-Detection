"""Turn a run's events into a short report a person can read.

A digest is written only when a run found something. Quiet runs stay quiet:
an alert that fires every day with nothing in it soon gets ignored.
"""
from pathlib import Path

from fwatch.diff import CHANGED, NEW, REMOVED

SECTIONS = ((NEW, "NEW"), (CHANGED, "CHANGED"), (REMOVED, "REMOVED"))
BLANK = "(blank)"


def _show(value) -> str:
    # diff stores values as text, so a missing value arrives as "" or "None".
    if value is None or value in ("", "None"):
        return BLANK
    return str(value)


def describe_changes(changes: dict) -> str:
    """{"status": ["", "SOLD"]}  ->  'status: (blank) -> SOLD'"""
    return "; ".join(
        f"{name}: {_show(old)} -> {_show(new)}"
        for name, (old, new) in changes.items()
    )


def _line(event) -> str:
    _source, sheriff_no = event.key
    if event.kind == NEW:
        detail = "new listing"
    elif event.kind == REMOVED:
        detail = "no longer on the page"
    else:
        detail = describe_changes(event.changes)
    return f"  #{sheriff_no}  {detail}"


def format_digest(events, *, run_id: int, when) -> str:
    counts = {kind: 0 for kind, _title in SECTIONS}
    for event in events:
        counts[event.kind] += 1

    lines = [
        f"Fwatch digest - run {run_id} - {when:%Y-%m-%d %H:%M}",
        f"{counts[NEW]} new, {counts[CHANGED]} changed, {counts[REMOVED]} removed",
    ]
    for kind, title in SECTIONS:
        group = [e for e in events if e.kind == kind]
        if not group:
            continue
        lines.append("")
        lines.append(f"{title} ({len(group)})")
        lines.extend(_line(e) for e in group)
    return "\n".join(lines) + "\n"


def save_digest(out_dir, events, *, run_id: int, when) -> Path | None:
    """Write the digest to out_dir and return its path; None if nothing happened."""
    if not events:
        return None
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"digest_{when:%Y-%m-%dT%H%M%S}.txt"
    with open(path, "x", encoding="utf-8") as f:      # "x": never overwrite
        f.write(format_digest(events, run_id=run_id, when=when))
    return path