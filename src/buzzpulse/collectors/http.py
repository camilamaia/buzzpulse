"""One GET of JSON from a public API: the package's User-Agent, a timeout, and one kind of error."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from buzzpulse import __version__
from buzzpulse.errors import FetchError

__all__ = ["TIMEOUT", "USER_AGENT", "get_json", "request"]

USER_AGENT = f"buzzpulse/{__version__}"
TIMEOUT = 30  # seconds, on every call


def request(url: str, headers: dict[str, str] | None = None) -> urllib.request.Request:
    """Build a GET request with the package's User-Agent and `headers`."""
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})


def get_json(
    url: str, headers: dict[str, str] | None = None, attempts: int = 1, wait: float = 5.0
) -> Any:
    """GET `url` and return its JSON. A 429 is retried up to `attempts` times, `wait` seconds apart; any other failure is a FetchError."""
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request(url, headers), timeout=TIMEOUT) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < attempts - 1:
                time.sleep(wait)
                continue
            raise FetchError(f"HTTP {e.code} at {url}: {e.read()[:300]!r}") from e
        except urllib.error.URLError as e:  # no route, refused, TLS, or a timeout while connecting
            raise FetchError(f"{url}: {e.reason}") from e
        except (OSError, ValueError) as e:  # a timeout mid-read, or a body that is not JSON
            raise FetchError(f"{url}: {e}") from e
    raise FetchError(f"failed after {attempts} attempts: {url}")
