"""Read config.toml into a checked Config object.

Mistakes are caught here, with a plain message, instead of surfacing later as
a confusing error in the middle of a run.
"""
import tomllib
from dataclasses import dataclass
from pathlib import Path

from fwatch.run import RunSettings


class ConfigError(ValueError):
    """The config file is missing, unreadable, or has a bad setting."""


@dataclass
class Config:
    url: str
    user_agent: str
    source: str = "warren"
    db_path: Path = Path("data/fwatch.db")
    raw_dir: Path = Path("data/snapshots")
    lock_path: Path = Path("data/fwatch.lock")
    digest_dir: Path = Path("data/digests")
    min_bytes: int = 500_000
    must_contain: str | None = None

    def to_settings(self) -> RunSettings:
        return RunSettings(source=self.source, url=self.url,
                           user_agent=self.user_agent, raw_dir=self.raw_dir,
                           min_bytes=self.min_bytes, must_contain=self.must_contain)


_KNOWN = {"url", "user_agent", "source", "db_path", "raw_dir", "lock_path",
          "min_bytes", "must_contain", "digest_dir"}


def load_config(path) -> Config:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"config file is not valid TOML: {e}") from e

    unknown = set(raw) - _KNOWN
    if unknown:
        raise ConfigError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    for key in ("url", "user_agent"):
        if not raw.get(key):
            raise ConfigError(f"missing required setting: {key}")
    if not raw["url"].startswith(("http://", "https://")):
        raise ConfigError(f"url must start with http:// or https://, got {raw['url']!r}")
    if "@" not in raw["user_agent"]:
        raise ConfigError("user_agent must include a contact email, "
                          "e.g. 'fwatch-practicum (you@school.edu)'")
    if "@example." in raw["user_agent"]:
        raise ConfigError("user_agent still has the placeholder email; "
                          "put in a real one")

    base = path.resolve().parent            # relative paths mean "next to the config"

    def resolve(value) -> Path:
        p = Path(value)
        return p if p.is_absolute() else base / p

    fields = dict(raw)
    for key in ("db_path", "raw_dir", "lock_path", "digest_dir"):
        fields[key] = resolve(raw.get(key, getattr(Config, key)))
    return Config(**fields)