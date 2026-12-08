"""A small window to browse what Fwatch has recorded (read-only).

Run it with:   python scripts/viewer.py
Needs tkinter; on Ubuntu:   sudo apt install python3-tk
"""
import json
import sqlite3
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))          # so `import fwatch` works from anywhere

from fwatch.digest import describe_changes     # noqa: E402  (after the path tweak)

DB_URI = (ROOT / "data" / "fwatch.db").as_uri() + "?mode=ro"

LISTING_COLUMNS = (("sheriff_no", 90), ("sale_date", 100), ("municipality", 190),
                   ("address", 230), ("upset_amount", 110), ("plaintiff", 280),
                   ("status", 150))
EVENT_COLUMNS = (("run", 50), ("kind", 80), ("sheriff_no", 90), ("what changed", 640))
RUN_COLUMNS = (("id", 40), ("started", 150), ("status", 90), ("cards", 60),
               ("page says", 80), ("note", 480))


def query(sql, params=()):
    conn = sqlite3.connect(DB_URI, uri=True)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def make_table(parent, columns):
    """A table with scrollbar whose headers sort when clicked."""
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[c for c, _ in columns], show="headings")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    for name, width in columns:
        tree.heading(name, text=name, command=lambda n=name: sort_by(tree, n, False))
        tree.column(name, width=width, anchor="w")
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, tree


def sort_by(tree, column, descending):
    rows = [(tree.set(item, column), item) for item in tree.get_children("")]
    try:
        rows.sort(key=lambda r: float(r[0].replace(",", "")), reverse=descending)
    except ValueError:
        rows.sort(key=lambda r: r[0].lower(), reverse=descending)
    for position, (_value, item) in enumerate(rows):
        tree.move(item, "", position)
    tree.heading(column, command=lambda: sort_by(tree, column, not descending))


class Viewer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Fwatch - Warren County foreclosure listings")
        self.geometry("1180x560")

        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Search:").pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.fill_listings())
        ttk.Entry(top, textvariable=self.search, width=30).pack(side="left", padx=6)
        self.show_removed = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Include removed", variable=self.show_removed,
                        command=self.fill_listings).pack(side="left", padx=12)
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side="right")
        self.status = ttk.Label(top, text="")
        self.status.pack(side="right", padx=12)

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        listings_frame, self.listings = make_table(notebook, LISTING_COLUMNS)
        events_frame, self.events = make_table(notebook, EVENT_COLUMNS)
        runs_frame, self.runs = make_table(notebook, RUN_COLUMNS)
        notebook.add(listings_frame, text="Listings")
        notebook.add(events_frame, text="Changes")
        notebook.add(runs_frame, text="Runs")

        self.refresh()

    def refresh(self):
        try:
            self.fill_listings()
            self.fill_events()
            self.fill_runs()
        except sqlite3.OperationalError as e:
            self.status.config(text=f"cannot open database: {e}")

    def fill_listings(self):
        where = "" if self.show_removed.get() else "WHERE removed_run IS NULL"
        rows = query(
            "SELECT sheriff_no, sale_date, municipality, address, upset_amount, "
            f"plaintiff, status FROM listings {where} "
            "ORDER BY sale_date, municipality, sheriff_no")
        needle = self.search.get().strip().lower()
        if needle:
            rows = [r for r in rows if needle in " ".join(map(str, r)).lower()]
        self.listings.delete(*self.listings.get_children())
        for row in rows:
            self.listings.insert("", "end", values=row)
        self.status.config(text=f"{len(rows)} listing(s)")

    def fill_events(self):
        rows = query("SELECT run_id, kind, sheriff_no, detail FROM events "
                     "ORDER BY id DESC")
        self.events.delete(*self.events.get_children())
        for run_id, kind, sheriff_no, detail in rows:
            text = describe_changes(json.loads(detail)) if kind == "changed" else ""
            self.events.insert("", "end", values=(run_id, kind, sheriff_no, text))

    def fill_runs(self):
        rows = query("SELECT id, started_at, status, card_count, reported_count, "
                     "note FROM runs ORDER BY id DESC")
        self.runs.delete(*self.runs.get_children())
        for row in rows:
            self.runs.insert("", "end",
                             values=["" if v is None else v for v in row])


if __name__ == "__main__":
    Viewer().mainloop()
