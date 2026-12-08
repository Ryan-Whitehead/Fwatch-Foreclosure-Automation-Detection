"""Replay the saved sample page through Fwatch to show every outcome.

Nothing here touches the internet or your real database: each demo uses a
fresh, temporary folder that is deleted at the end.

Usage, from the project folder:
    python scripts/demo.py           # pause before each step (for presenting)
    python scripts/demo.py --fast    # run straight through (for checking)
"""
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

from fwatch.cli import main
from fwatch.fetch import Fetched, sha256_hex
from fwatch.parsers.warren import CARD_STEM

SAMPLE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "warren_sample.html"
DROPPED = "26000514"     # the listing we make disappear, then come back


def drop_card(html, sheriff_no):
    """The same page with one listing's card cut out."""
    soup = BeautifulSoup(html, "html.parser")
    for card in soup.find_all(id=re.compile(rf"^{CARD_STEM}__")):
        if sheriff_no in card.get_text():
            card.decompose()
    return str(soup)


class Clock:
    """Pretend time: each run happens 12 hours after the last, like the timer."""
    def __init__(self):
        self.now = datetime(2026, 12, 7, 6, 30)

    def __call__(self):
        return self.now

    def advance(self):
        self.now += timedelta(hours=12)


def serve(html):
    """A fake fetcher that hands Fwatch this HTML instead of the live page."""
    def fetcher(url, **kwargs):
        content = html.encode("utf-8")
        return Fetched(html=html, content=content, sha256=sha256_hex(content))
    return fetcher


def build_steps(page):
    # Each step starts from the page the county would be showing by then.
    edited = page.replace("1/11/2027", "2/8/2027").replace("$ 68,000.00", "$ 61,500.00")
    return [
        ("Baseline: the first run records every listing, silently", page),
        ("Nothing changed: same page, so Fwatch stops early", page),
        ("A sale is adjourned and an amount drops", edited),
        (f"Listing {DROPPED} disappears from the page", drop_card(edited, DROPPED)),
        (f"Listing {DROPPED} comes back", edited),
        ("The county redesigns the page: Fwatch refuses to guess",
         edited.replace("Upset Amount", "Upset Amt")),
    ]


def main_demo(pause: bool) -> None:
    page = SAMPLE.read_text(encoding="utf-8")
    clock = Clock()

    with tempfile.TemporaryDirectory(prefix="fwatch-demo-") as tmp:
        config = Path(tmp) / "config.toml"
        config.write_text(
            'url = "https://demo.invalid/foreclosures"\n'
            'user_agent = "fwatch-demo (demo@school.edu)"\n'
            "min_bytes = 0\n",
            encoding="utf-8",
        )
        digests = Path(tmp) / "data" / "digests"

        steps = build_steps(page)
        for number, (title, html) in enumerate(steps, start=1):
            print(f"\n=== Step {number} of {len(steps)}: {title} ===")
            if pause:
                input("    (press Enter to run) ")
            before = set(digests.glob("*.txt")) if digests.exists() else set()

            code = main(["run", "--config", str(config)],
                        fetcher=serve(html), clock=clock)
            print(f"    exit code {code}")

            after = set(digests.glob("*.txt")) if digests.exists() else set()
            for path in sorted(after - before):
                print()
                print(path.read_text(encoding="utf-8"), end="")
            sys.stdout.flush()
            clock.advance()

    print("\nDemo finished; the temporary folder has been deleted.")


if __name__ == "__main__":
    main_demo(pause="--fast" not in sys.argv[1:])