"""Print the events table in a readable form
Usage, from the project folder:
  python scripts/show_events.py
  python scripts/shown_events.py 2 #show events from run 2"""

import json
import sqlite3
import sys

DB_URI = "file:data/fwatch.db?mode=ro"

def describe(changes_text):
  """Turn '{"status": ["", "SOLD"]}' into 'status: (blank) -> SOLD'."""
  if not changes_text:
      return ""
  changes = json.loads(changes_text)
  parts = []
  for field, (old, new) in changes.items():
      parts.append(f"{field}: {old or '(blank)'} -> {new or '(blank)'}")
  return "; ".join(parts)

def main():
    run_filter = int(sys.argv[1]) if len(sys.argv) > 1 else None

    conn = sqlite3.connect(DB_URI, uri=True)
    count = 0
    for event_id, run_id, source, sheriff_no, kind, changes in conn.execute(
        "SELECT * FROM events ORDER BY id"
    ):
        if run_filter is not None and run_id != run_filter:
            continue
        print(f"run {run_id}  {kind:<8} #{sheriff_no}  {describe(changes)}")
        count += 1
    conn.close()
    print(f"{count} event(s)")


if __name__ == "__main__":
    main()