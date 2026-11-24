from pathlib import Path

import pytest

from fwatch.config import Config, ConfigError, load_config

GOOD = '''
url = "https://sheriff.example.test/listings"
user_agent = "fwatch-practicum (ronin@university.test)"
'''


def write(tmp_path, text, name="config.toml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_minimal_config_gets_sensible_defaults(tmp_path):
    cfg = load_config(write(tmp_path, GOOD))
    assert cfg.url == "https://sheriff.example.test/listings"
    assert cfg.source == "warren"
    assert cfg.min_bytes == 500_000
    assert cfg.must_contain is None


def test_relative_paths_are_relative_to_the_config_file(tmp_path):
    cfg = load_config(write(tmp_path, GOOD))
    assert cfg.db_path == tmp_path / "data" / "fwatch.db"
    assert cfg.raw_dir == tmp_path / "data" / "snapshots"
    assert cfg.lock_path == tmp_path / "data" / "fwatch.lock"


def test_absolute_paths_stay_as_they_are(tmp_path):
    text = GOOD + 'db_path = "/var/lib/fwatch/db.sqlite"\n'
    assert load_config(write(tmp_path, text)).db_path == Path("/var/lib/fwatch/db.sqlite")


def test_explicit_values_override_defaults(tmp_path):
    text = GOOD + 'source = "morris"\nmin_bytes = 1000\nmust_contain = "comp-abc"\n'
    cfg = load_config(write(tmp_path, text))
    assert (cfg.source, cfg.min_bytes, cfg.must_contain) == ("morris", 1000, "comp-abc")


def test_to_settings_carries_what_a_run_needs(tmp_path):
    cfg = load_config(write(tmp_path, GOOD + 'must_contain = "comp-abc"\n'))
    s = cfg.to_settings()
    assert (s.source, s.url, s.user_agent) == (cfg.source, cfg.url, cfg.user_agent)
    assert s.raw_dir == cfg.raw_dir
    assert (s.min_bytes, s.must_contain) == (500_000, "comp-abc")


def test_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.toml")


def test_broken_toml_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError, match="TOML"):
        load_config(write(tmp_path, "url = = ="))


@pytest.mark.parametrize("text, message", [
    ('user_agent = "fwatch (me@university.test)"', "url"),
    ('url = "https://x.test/a"', "user_agent"),
    (GOOD + 'min_byte = 5', "min_byte"),                      # typo in a key
    (GOOD.replace("https://", "ftp://"), "http"),
    (GOOD.replace("ronin@university.test", "your-real-email@example.com"), "real"),
    (GOOD.replace("(ronin@university.test)", ""), "contact"),
])
def test_bad_settings_are_rejected_with_a_helpful_message(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write(tmp_path, text))