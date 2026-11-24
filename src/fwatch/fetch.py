"""Fetch the page, check that it is the real thing, keep a snapshot

Nothing here knows about listings or the database. Bytes in, Bytes out"""

import gzip
import hashlib
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

class FetchError(RuntimeError):
  """We could not get a trustworthy copy of the page this run. oh no"""

@dataclass
class Fetched:
  html: str
  content:bytes
  sha256: str

def sha256_hex(data: bytes) -> str:
  return hashlib.sha256(data).hexdigest()


def _check(response: httpx.Response, min_bytes: int, must_contain: str | None) -> Fetched:
    body = response.content
    if len(body) < min_bytes:
        raise FetchError(f"response too small: {len(body)} bytes (expected at least {min_bytes})")
    html = response.text
    if must_contain and must_contain not in html:
        raise FetchError(f"response does not contain {must_contain!r}; not the expected page")
    return Fetched(html=html, content=body, sha256=sha256_hex(body))


def _attempts(client, url, user_agent, timeout, retries, backoff, sleep, min_bytes, must_contain) -> Fetched:
   last_problem = "no attempt made"
   for attempt in range(retries + 1):
        if attempt:
            sleep(backoff * 2 ** (attempt - 1))      # backoff, 2*backoff, 4*backoff...
        try:
            response = client.get(url, headers={"User-Agent": user_agent}, timeout=timeout)
        except httpx.TransportError as e:            # DNS, refused, timeout, ...
            last_problem = f"network error: {e!r}"
            continue

        status = response.status_code
        if status == 200:
            return _check(response, min_bytes, must_contain)
        if status == 429 or status >= 500:           # their side, or "slow down"
            last_problem = f"HTTP {status}"
            continue
        raise FetchError(f"HTTP {status} from {url}")  # our side: retrying cannot help
    
   raise FetchError(f"gave up after {retries + 1} attempts: {last_problem}")

def fetch(url: str, *, user_agent: str, client: httpx.Client | None = None,
          timeout: float = 30.0, retries: int = 3, backoff: float = 2.0,
          sleep=time.sleep, min_bytes: int = 0,
          must_contain: str | None = None) -> Fetched:
    owns_client = client is None
    if owns_client:
        client = httpx.Client(follow_redirects=True)
    try:
        return _attempts(client, url, user_agent, timeout, retries, backoff,
                         sleep, min_bytes, must_contain)
    finally:
        if owns_client:
            client.close()


# ---------- snapshots ----------

def save_snapshot(raw_dir, source: str, content: bytes, when: datetime) -> Path:
    """Write the exact bytes, gzip-compressed, under a timestamped name."""
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = raw_dir / f"{source}_{when:%Y-%m-%dT%H%M%S}.html.gz"
    with open(path, "xb") as f:                      # "x": fail if it already exists
        f.write(gzip.compress(content))
    return path


def read_snapshot(path) -> bytes:
    return gzip.decompress(Path(path).read_bytes())