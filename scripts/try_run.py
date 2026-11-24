import sys
from fwatch import store
from fwatch.run import RunSettings, run_once
from fwatch.parsers.warren import CARD_STEM

conn = store.connect("data/try_run.db")
settings = RunSettings(
    source="warren",
    url=f"http://localhost:8765/{sys.argv[1]}",
    user_agent="fwatch-practicum Ryan.Whitehead.work@gmail.com",
    raw_dir="data/snapshots",
    min_bytes=500_000,
    must_contain=CARD_STEM,
)
print(run_once(conn, settings).summary())