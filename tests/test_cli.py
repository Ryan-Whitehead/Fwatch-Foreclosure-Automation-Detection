from datetime import datetime, timedelta
from pathlib import Path

import pytest

from fwatch.cli import main
from fwatch.fetch import FetchError, Fetched, sha256_hex
from fwatch.lock import single_instance

FIXTURE = Path(__file__).parent / "fixtures" / "warren_sample.html"


# Small helpers, copied from test_run.py on purpose (a shared conftest.py is a
# later tidy-up).
class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 24, 10, 0, 0)

    def __call__(self):
        self.now += timedelta(minutes=1)
        return self.now


def fetcher_for(html, calls=None):
    def fetcher(url, **kwargs):
        if calls is not None:
            calls.append(url)
        content = html.encode("utf-8")
        return Fetched(html=html, content=content, sha256=sha256_hex(content))
    return fetcher


@pytest.fixture
def html():
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture
def config(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        'url = "https://sheriff.example.test/listings"\n'
        'user_agent = "fwatch-test (me@university.test)"\n'
        f'db_path = "{tmp_path}/state/db/fwatch.db"\n'
        f'raw_dir = "{tmp_path}/state/snapshots"\n'
        f'lock_path = "{tmp_path}/state/fwatch.lock"\n'
        "min_bytes = 0\n",
        encoding="utf-8",
    )
    return path


def run_cli(config, fetcher):
    return main(["run", "--config", str(config)], fetcher=fetcher, clock=Clock())


def test_successful_run_exits_zero_and_reports_on_stdout(config, html, capsys):
    assert run_cli(config, fetcher_for(html)) == 0
    out = capsys.readouterr().out
    assert "baseline" in out
    assert "10 listings" in out


def test_creates_the_database_folder_by_itself(config, html, tmp_path):
    assert not (tmp_path / "state").exists()
    run_cli(config, fetcher_for(html))
    assert (tmp_path / "state" / "db" / "fwatch.db").exists()


def test_repeat_run_is_still_a_success(config, html, capsys):
    run_cli(config, fetcher_for(html))
    assert run_cli(config, fetcher_for(html)) == 0
    assert "unchanged" in capsys.readouterr().out


def test_failed_run_exits_one_and_reports_on_stderr(config, capsys):
    def broken(url, **kwargs):
        raise FetchError("HTTP 503 from the server")

    assert run_cli(config, broken) == 1
    err = capsys.readouterr().err
    assert "failed" in err and "503" in err


def test_bad_config_exits_two(tmp_path, capsys):
    code = main(["run", "--config", str(tmp_path / "missing.toml")])
    assert code == 2
    assert "config error" in capsys.readouterr().err


def test_skipped_when_another_run_holds_the_lock(config, html, tmp_path, capsys):
    calls = []
    with single_instance(tmp_path / "state" / "fwatch.lock"):
        code = run_cli(config, fetcher_for(html, calls))
    assert code == 3
    assert calls == []                      # we never even contacted the site
    assert "another run" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["bogus"]])
def test_usage_mistakes_exit_two(argv):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2


def test_a_crash_does_not_leave_the_lock_stuck(config, html):
    def buggy(url, **kwargs):
        raise ZeroDivisionError("bug")

    with pytest.raises(ZeroDivisionError):
        run_cli(config, buggy)
    assert run_cli(config, fetcher_for(html)) == 0     # next run is not blocked