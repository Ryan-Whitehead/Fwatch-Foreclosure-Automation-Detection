import gzip
import hashlib
from datetime import datetime

import httpx
import pytest

from fwatch.fetch import FetchError, fetch, read_snapshot, save_snapshot, sha256_hex

URL = "https://example.test/listings"
UA = "fwatch-test (me@example.test)"
PAGE = "<html><body>" + "listing card " * 50 + "MARKER</body></html>"


def client_for(handler) -> httpx.Client:
    """A real httpx client wired to a fake server: no network is touched."""
    return httpx.Client(transport=httpx.MockTransport(handler))


def run(handler, **kwargs):
    """Call fetch() with a fake server and a fake sleep; return (result, sleeps)."""
    sleeps = []
    result = fetch(URL, user_agent=UA, client=client_for(handler),
                   sleep=sleeps.append, **kwargs)
    return result, sleeps


# ---------- hashing ----------

def test_sha256_known_value():
    assert sha256_hex(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


# ---------- the happy path ----------

def test_success_returns_text_bytes_and_hash():
    result, sleeps = run(lambda request: httpx.Response(200, text=PAGE))
    assert result.html == PAGE
    assert result.content == PAGE.encode("utf-8")
    assert result.sha256 == hashlib.sha256(PAGE.encode("utf-8")).hexdigest()
    assert sleeps == []                         # no waiting when all goes well


def test_request_identifies_itself_with_the_user_agent():
    seen = []

    def handler(request):
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, text=PAGE)

    run(handler)
    assert seen == [UA]


# ---------- retries ----------

@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_server_side_trouble_is_retried_then_succeeds(status):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(status if len(calls) < 3 else 200, text=PAGE)

    result, sleeps = run(handler, backoff=1.0)
    assert result.html == PAGE
    assert len(calls) == 3
    assert sleeps == [1.0, 2.0]                 # waits get longer


def test_network_error_is_retried():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, text=PAGE)

    result, _ = run(handler)
    assert result.html == PAGE
    assert len(calls) == 2


def test_gives_up_after_the_retry_budget():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(FetchError, match="gave up after 4 attempts.*503"):
        run(handler, retries=3)
    assert len(calls) == 4                      # first try + 3 retries


def test_client_error_is_not_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(FetchError, match="404"):
        run(handler)
    assert len(calls) == 1                      # asking again cannot help


# ---------- sanity checks on a 200 response ----------

def test_too_small_response_is_rejected_without_retry():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, text="<html>maintenance</html>")

    with pytest.raises(FetchError, match="too small"):
        run(handler, min_bytes=500)
    assert len(calls) == 1


def test_response_without_the_marker_is_rejected():
    with pytest.raises(FetchError, match="MARKER"):
        run(lambda request: httpx.Response(200, text="<html>" + "x" * 500 + "</html>"),
            must_contain="MARKER")


def test_marker_present_is_accepted():
    result, _ = run(lambda request: httpx.Response(200, text=PAGE),
                    min_bytes=100, must_contain="MARKER")
    assert "MARKER" in result.html


# ---------- snapshots ----------

WHEN = datetime(2026, 11, 24, 9, 30, 5)


def test_snapshot_is_compressed_and_round_trips(tmp_path):
    data = PAGE.encode("utf-8")
    path = save_snapshot(tmp_path / "raw", "warren", data, WHEN)
    assert path.name == "warren_2026-11-24T093005.html.gz"
    assert path.stat().st_size < len(data)       # gzip made it smaller
    assert gzip.decompress(path.read_bytes()) == data
    assert read_snapshot(path) == data


def test_snapshot_never_overwrites(tmp_path):
    save_snapshot(tmp_path, "warren", b"one", WHEN)
    with pytest.raises(FileExistsError):
        save_snapshot(tmp_path, "warren", b"two", WHEN)