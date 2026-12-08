"""Print the digest for a run that is already in the database.

Usage, from the project folder:
    python scripts/show_events.py 2
"""
import sys
from datetime import datetime

from fwatch import store
from fwatch.digest import format_digest


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("usage: python scripts/show_events.py RUN_NUMBER", file=sys.stderr)
        return 2
    run_id = int(sys.argv[1])

    conn = store.connect("data/fwatch.db")
    row = conn.execute("SELECT started_at FROM runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        print(f"no run {run_id} in the database", file=sys.stderr)
        conn.close()
        return 1
    events = store.load_events(conn, run_id)
    conn.close()

    when = datetime.fromisoformat(row["started_at"])
    print(format_digest(events, run_id=run_id, when=when), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())