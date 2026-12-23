"""collectors/http.py: one GET of JSON, its retry on 429 and its one kind of error, with urlopen replaced."""

from __future__ import annotations

import contextlib
import io
import urllib.error
from unittest.mock import Mock

import pytest

from buzzpulse.collectors import http
from buzzpulse.collectors.http import TIMEOUT, USER_AGENT, get_json, request
from buzzpulse.errors import FetchError

URL = "https://api.example.com/search?q=acme"


def response(body: bytes):
    """Wrap `body` the way urlopen returns it: a context manager around the response's body."""
    return contextlib.nullcontext(io.BytesIO(body))


def http_error(code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(URL, code, "nope", {}, io.BytesIO(body))  # type: ignore[arg-type]


@pytest.fixture
def urlopen(monkeypatch) -> Mock:
    """Replace urlopen with a mock: the test sets its return_value or side_effect."""
    mock = Mock()
    monkeypatch.setattr(http.urllib.request, "urlopen", mock)
    return mock


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    """Record the waits between attempts instead of sleeping."""
    slept: list[float] = []
    monkeypatch.setattr(http.time, "sleep", slept.append)
    return slept


def test_request_sends_the_user_agent_and_the_headers():
    req = request(URL, {"Authorization": "Bearer t"})
    assert req.get_method() == "GET"
    assert req.get_header("User-agent") == USER_AGENT
    assert req.get_header("Authorization") == "Bearer t"


def test_get_json_returns_the_body_as_json_within_the_timeout(urlopen):
    urlopen.return_value = response(b'{"ok": true}')
    assert get_json(URL) == {"ok": True}
    urlopen.assert_called_once()
    (req,) = urlopen.call_args.args
    assert req.full_url == URL
    assert urlopen.call_args.kwargs == {"timeout": TIMEOUT}


def test_get_json_retries_a_429_and_waits_between_the_attempts(urlopen, sleeps):
    urlopen.side_effect = [http_error(429), http_error(429), response(b"[1]")]
    assert get_json(URL, attempts=3, wait=0.5) == [1]
    assert urlopen.call_count == 3
    assert sleeps == [0.5, 0.5]


def test_get_json_gives_up_on_429_after_the_attempts(urlopen, sleeps):
    urlopen.side_effect = http_error(429, b"slow down")
    with pytest.raises(FetchError, match=r"HTTP 429 at .*: b'slow down'"):
        get_json(URL, attempts=3, wait=0)
    assert urlopen.call_count == 3
    assert sleeps == [0, 0]


def test_get_json_does_not_retry_other_http_errors(urlopen, sleeps):
    urlopen.side_effect = http_error(503)
    with pytest.raises(FetchError, match="HTTP 503"):
        get_json(URL, attempts=3)
    assert urlopen.call_count == 1
    assert sleeps == []


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        pytest.param(
            urllib.error.URLError("connection refused"),
            "connection refused",
            id="no-route-or-refused",
        ),
        pytest.param(TimeoutError("timed out"), "timed out", id="timeout-mid-read"),
    ],
)
def test_get_json_turns_a_network_failure_into_a_fetch_error(urlopen, failure, message):
    urlopen.side_effect = failure
    with pytest.raises(FetchError, match=message):
        get_json(URL)


def test_get_json_rejects_a_body_that_is_not_json(urlopen):
    urlopen.return_value = response(b"<html>")
    with pytest.raises(FetchError, match="Expecting value"):
        get_json(URL)


def test_get_json_with_no_attempts_fails_without_a_request(urlopen):
    with pytest.raises(FetchError, match="failed after 0 attempts"):
        get_json(URL, attempts=0)
    urlopen.assert_not_called()
