"""The command line: python -m fwatch run --config config.toml

Exit codes (what a scheduler or script can rely on):
    0  success (including "nothing changed")
    1  the run failed
    2  usage or config mistake
    3  skipped because another run is in progress
"""
import argparse
import sys
from datetime import datetime

from fwatch import store
from fwatch.config import ConfigError, load_config
from fwatch.fetch import fetch
from fwatch.lock import AlreadyRunning, single_instance
from fwatch.run import run_once
from fwatch.digest import save_digest

EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3


def build_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(prog="fwatch")
  commands = parser.add_subparsers(dest="command", required=True)
  run = commands.add_parser("run", help="fetch the page once and record changes")
  run.add_argument("--config", default="config.toml",
                     help="path to the config file (default: config.toml)")
  return parser

def main(argv=None, *, fetcher=fetch, clock=datetime.now) -> int:
    args = build_parser().parse_args(argv)          # bad usage exits with 2 by itself

    try:
        config = load_config(args.config)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return EXIT_USAGE

    try:
        with single_instance(config.lock_path):
            config.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = store.connect(config.db_path)
            try:
                outcome = run_once(conn, config.to_settings(),
                                   fetcher=fetcher, clock=clock)
            finally:
                conn.close()
    except AlreadyRunning:
        print("another run is in progress; skipping this one", file=sys.stderr)
        return EXIT_SKIPPED

    stream = sys.stderr if outcome.exit_code else sys.stdout
    print(outcome.summary(), file=stream)

    digest = save_digest(config.digest_dir, outcome.events,
                         run_id=outcome.run_id, when=clock())
    if digest:
        print(f"digest written: {digest}")
    return outcome.exit_code