"""Google Sheets through a service account. The spreadsheet is the monitor's data, state and log.

Credentials: GOOGLE_SERVICE_ACCOUNT_JSON (the content of the key file, for a CI secret) or
GOOGLE_SERVICE_ACCOUNT_FILE (its path). SPREADSHEET_ID is the id in the spreadsheet's
URL. The spreadsheet must be shared with the service account's e-mail as editor.

Only what the monitor needs: list and create tabs, read and write ranges, grow a tab,
delete rows, hide columns. Values are written RAW, so external text is never a formula;
USER_ENTERED only for the formulas the monitor builds itself (`formulas=True`).
Stdlib plus cryptography, which signs the service account's JWT.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from buzzpulse.errors import SheetsError

__all__ = ["API", "SCOPE", "Sheets", "a1", "decimal_comma"]

API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/spreadsheets"


def a1(tab: str, cells: str | None = None) -> str:
    """A1 notation for a tab (quoted, so names with spaces work) and, when given, a cell range in it."""
    quoted = "'" + tab.replace("'", "''") + "'"
    return f"{quoted}!{cells}" if cells else quoted


def _b64(data: bytes) -> bytes:
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def _jwt(info: dict) -> str:
    """Sign a JWT with the service account's key, to exchange for an access token."""
    now = int(time.time())
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64(
        json.dumps(
            {
                "iss": info["client_email"],
                "scope": SCOPE,
                "aud": info["token_uri"],
                "iat": now,
                "exp": now + 3600,
            }
        ).encode()
    )
    signing_input = header + b"." + claims
    key = serialization.load_pem_private_key(info["private_key"].encode(), password=None)
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return (signing_input + b"." + _b64(signature)).decode()


# Languages whose number format writes the decimal with a comma (1,5), so formulas separate arguments with ";",
# and the regions of those languages that write it with a dot instead (Mexico, Switzerland, ...).
DECIMAL_COMMA_LANGUAGES = frozenset(
    "pt de es fr it nl ru pl tr sv da fi nb nn no cs sk hu ro el id vi uk bg hr sl sr lt lv et ca be is mk sq".split()
)
DECIMAL_DOT_REGIONS = frozenset(
    "es_MX es_US es_DO es_GT es_HN es_NI es_PA es_PR es_SV de_CH de_LI fr_CH it_CH".split()
)
DECIMAL_COMMA_REGIONS = frozenset("en_ZA".split())


def decimal_comma(locale: str) -> bool:
    """Whether a Google Sheets locale (pt_BR, en_US, ...) writes 1,5 for one and a half."""
    locale = (locale or "en_US").replace("-", "_")
    if locale in DECIMAL_COMMA_REGIONS:
        return True
    if locale in DECIMAL_DOT_REGIONS:
        return False
    return locale.split("_")[0].lower() in DECIMAL_COMMA_LANGUAGES


class Sheets:
    """One spreadsheet, written as a service account."""

    def __init__(self, spreadsheet_id: str, info: dict) -> None:
        """Bind to one spreadsheet with a parsed service account key; the token comes on the first call."""
        self.spreadsheet_id = spreadsheet_id
        self.info = info
        self._token: str | None = None
        self._expires = 0.0
        self._tabs: dict[str, dict] | None = None  # title -> {"id": sheetId, "rows": rowCount}
        # the spreadsheet's locale, read with the tabs; decides the formula separators
        self.locale = "en_US"

    @classmethod
    def from_env(cls) -> Sheets | None:
        """Open the spreadsheet of SPREADSHEET_ID with the credentials of the environment; None when either is missing."""
        spreadsheet_id = os.environ.get("SPREADSHEET_ID")
        raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
        path = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE")
        if not spreadsheet_id or not (raw or path):
            return None
        try:
            info = json.loads(raw) if raw else json.loads(Path(path).read_text())  # type: ignore[arg-type]
        except (OSError, ValueError) as e:
            raise SheetsError(f"service account key: {e}") from e
        for field in ("client_email", "private_key", "token_uri"):
            if field not in info:
                raise SheetsError(f"service account key without {field}")
        return cls(spreadsheet_id, info)

    @property
    def email(self) -> str:
        """The service account's e-mail, the one the spreadsheet is shared with."""
        return self.info["client_email"]

    # ---- transport

    def token(self) -> str:
        """Return a valid access token, exchanging a signed JWT when the previous one is about to expire."""
        if self._token and time.time() < self._expires - 60:
            return self._token
        body = urllib.parse.urlencode(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": _jwt(self.info),
            }
        ).encode()
        req = urllib.request.Request(
            self.info["token_uri"],
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            raise SheetsError(f"token: HTTP {e.code} {e.read()[:200]!r}") from e
        except (urllib.error.URLError, ValueError) as e:
            raise SheetsError(f"token: {e}") from e
        self._token = data["access_token"]
        self._expires = time.time() + int(data.get("expires_in", 3600))
        return self._token

    def call(
        self, method: str, path: str, params: dict | None = None, body: dict | None = None
    ) -> dict:
        """One API call on this spreadsheet; waits and retries on 429 and 5xx. The error shows the path, never the token."""
        url = f"{API}/{self.spreadsheet_id}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            headers = {
                "Authorization": f"Bearer {self.token()}",
                "Content-Type": "application/json; charset=utf-8",
            }
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as e:
                text = e.read().decode("utf-8", "replace")[:300]
                if e.code in (429, 500, 502, 503) and attempt < 3:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise SheetsError(f"HTTP {e.code} at {method} {path}: {text}") from e
            except urllib.error.URLError as e:
                if attempt < 3:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise SheetsError(f"{method} {path}: {e}") from e
        raise SheetsError(f"gave up on {method} {path}")

    # ---- tabs

    def tabs(self) -> dict[str, dict]:
        """Tab title to its sheetId and row count, cached until a tab is created."""
        if self._tabs is None:
            data = self.call(
                "GET",
                "",
                {
                    "fields": "properties.locale,sheets.properties(sheetId,title,gridProperties.rowCount)"
                },
            )
            self.locale = data.get("properties", {}).get("locale") or self.locale
            self._tabs = {
                s["properties"]["title"]: {
                    "id": s["properties"]["sheetId"],
                    "rows": s["properties"]["gridProperties"]["rowCount"],
                }
                for s in data.get("sheets", [])
            }
        return self._tabs

    def formula_separators(self) -> tuple[str, str]:
        """Return the (argument, decimal) separators a formula needs in this spreadsheet: (";", ",") where the locale writes 1,5, else (",", ".").

        Sheets parses a formula in the spreadsheet's locale, so =ROUND(1.5,0) is an
        error in a pt_BR spreadsheet, which wants =ROUND(1,5;0).
        """
        self.tabs()  # fetches the locale
        return (";", ",") if decimal_comma(self.locale) else (",", ".")

    def ensure_tab(self, title: str) -> bool:
        """Create the tab when it is missing. Return whether it was created."""
        if title in self.tabs():
            return False
        self.call(
            "POST",
            ":batchUpdate",
            body={"requests": [{"addSheet": {"properties": {"title": title}}}]},
        )
        self._tabs = None
        print(f"spreadsheet: created the tab {title!r}", file=sys.stderr)
        return True

    def ensure_rows(self, title: str, needed: int) -> None:
        """Grow the tab's grid when it has fewer than `needed` rows (writing past the grid is refused)."""
        props = self.tabs()[title]
        if needed <= props["rows"]:
            return
        add = needed - props["rows"] + 200
        self.call(
            "POST",
            ":batchUpdate",
            body={
                "requests": [
                    {
                        "appendDimension": {
                            "sheetId": props["id"],
                            "dimension": "ROWS",
                            "length": add,
                        }
                    }
                ]
            },
        )
        props["rows"] += add

    def delete_rows(self, title: str, start: int, end: int) -> None:
        """Delete the rows [start, end) of a tab, zero-based."""
        self.call(
            "POST",
            ":batchUpdate",
            body={
                "requests": [
                    {
                        "deleteDimension": {
                            "range": {
                                "sheetId": self.tabs()[title]["id"],
                                "dimension": "ROWS",
                                "startIndex": start,
                                "endIndex": end,
                            },
                        }
                    }
                ]
            },
        )
        self.tabs()[title]["rows"] -= end - start

    def hide_columns(self, title: str, start: int, end: int) -> None:
        """Hide the columns [start, end) of a tab, zero-based."""
        self.call(
            "POST",
            ":batchUpdate",
            body={
                "requests": [
                    {
                        "updateDimensionProperties": {
                            "range": {
                                "sheetId": self.tabs()[title]["id"],
                                "dimension": "COLUMNS",
                                "startIndex": start,
                                "endIndex": end,
                            },
                            "properties": {"hiddenByUser": True},
                            "fields": "hiddenByUser",
                        }
                    }
                ]
            },
        )

    def decorations(self, title: str) -> tuple[list[int], int]:
        """Return the ids of the banded ranges of a tab and how many conditional format rules it has: what a new look has to drop first."""
        sheet_id = self.tabs()[title]["id"]
        data = self.call(
            "GET",
            "",
            {
                "fields": "sheets(properties.sheetId,bandedRanges.bandedRangeId,conditionalFormats.ranges)"
            },
        )
        for s in data.get("sheets", []):
            if s["properties"]["sheetId"] == sheet_id:
                return [b["bandedRangeId"] for b in s.get("bandedRanges", [])], len(
                    s.get("conditionalFormats", [])
                )
        return [], 0

    def batch_update(self, requests: list[dict]) -> None:
        """Send spreadsheets.batchUpdate requests as they are (formatting, merges, column widths); nothing when there are none."""
        if requests:
            self.call("POST", ":batchUpdate", body={"requests": requests})

    # ---- values

    def read(self, rng: str) -> list[list]:
        """Read a range: numbers as numbers, text as text, dates typed by hand as serial numbers, formulas as their result.

        Rows after the last filled one are not returned, nor the cells after the last filled one of a row.
        """
        params = {"valueRenderOption": "UNFORMATTED_VALUE"}
        return self.call("GET", f"/values/{urllib.parse.quote(rng, safe='')}", params).get(
            "values", []
        )

    def write_many(self, data: list[tuple[str, list[list]]], formulas: bool = False) -> None:
        """Write several ranges in one call. RAW by default; `formulas` writes USER_ENTERED, for formulas the monitor builds."""
        if not data:
            return
        self.call(
            "POST",
            "/values:batchUpdate",
            body={
                "valueInputOption": "USER_ENTERED" if formulas else "RAW",
                "data": [
                    {"range": rng, "majorDimension": "ROWS", "values": values}
                    for rng, values in data
                ],
            },
        )

    def write(self, rng: str, values: list[list], formulas: bool = False) -> None:
        """Write one range."""
        self.write_many([(rng, values)], formulas)
