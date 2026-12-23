"""sheets.py: the credentials, the signed JWT, the token, one API call with its retries, and the tab and value calls, with urlopen replaced."""

from __future__ import annotations

import base64
import io
import json
import urllib.error
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from buzzpulse import sheets
from buzzpulse.errors import SheetsError
from buzzpulse.sheets import Sheets, _jwt, a1, decimal_comma


@pytest.fixture(scope="module")
def key():
    """One RSA key for the module: generating it is the slow part."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def info(key) -> dict:
    """Build a service account key file, parsed."""
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return {
        "client_email": "bot@project.iam.gserviceaccount.com",
        "private_key": pem,
        "token_uri": "https://oauth2.googleapis.com/token",
    }


@pytest.fixture
def sheet(info) -> Sheets:
    """Open a spreadsheet whose token is already there."""
    s = Sheets("sheet-id", info)
    s._token, s._expires = "tok", 10**12
    return s


@pytest.fixture
def urlopen(monkeypatch) -> Mock:
    mock = Mock()
    monkeypatch.setattr(sheets.urllib.request, "urlopen", mock)
    return mock


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(sheets.time, "sleep", slept.append)
    return slept


def response(data: dict):
    return io.BytesIO(json.dumps(data).encode())


def http_error(code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://sheets.googleapis.com/x", code, "nope", {}, io.BytesIO(body)
    )  # type: ignore[arg-type]


def unpad(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


@pytest.mark.parametrize(
    ("tab", "cells", "notation"),
    [
        pytest.param("Mentions", "A1", "'Mentions'!A1", id="a-range"),
        pytest.param("All mentions", None, "'All mentions'", id="the-tab-alone-quoted"),
        pytest.param("Ann's", "A:A", "'Ann''s'!A:A", id="a-quote-in-the-name-doubled"),
    ],
)
def test_a1_quotes_the_tab(tab, cells, notation):
    assert a1(tab, cells) == notation


def test_jwt_is_signed_with_the_key_and_claims_the_scope(info, key, frozen_now):
    header, claims, signature = _jwt(info).split(".")
    assert json.loads(unpad(header)) == {"alg": "RS256", "typ": "JWT"}
    now = int(frozen_now.timestamp())
    assert json.loads(unpad(claims)) == {
        "iss": info["client_email"],
        "scope": sheets.SCOPE,
        "aud": info["token_uri"],
        "iat": now,
        "exp": now + 3600,
    }
    key.public_key().verify(
        unpad(signature), f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256()
    )  # raises when wrong


def test_from_env_is_none_without_the_id_or_the_credentials(monkeypatch, info):
    assert Sheets.from_env() is None
    monkeypatch.setenv("SPREADSHEET_ID", "sheet-id")
    assert Sheets.from_env() is None
    monkeypatch.delenv("SPREADSHEET_ID")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", json.dumps(info))
    assert Sheets.from_env() is None


def test_from_env_reads_the_key_from_the_variable(monkeypatch, info):
    monkeypatch.setenv("SPREADSHEET_ID", "sheet-id")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", json.dumps(info))
    s = Sheets.from_env()
    assert (s.spreadsheet_id, s.email) == ("sheet-id", info["client_email"])


def test_from_env_reads_the_key_from_the_file(monkeypatch, tmp_path, info):
    (tmp_path / "key.json").write_text(json.dumps(info))
    monkeypatch.setenv("SPREADSHEET_ID", "sheet-id")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", str(tmp_path / "key.json"))
    assert Sheets.from_env().email == info["client_email"]


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        pytest.param("not json", "service account key: ", id="not-json"),
        pytest.param(
            '{"client_email": "x"}', "service account key without private_key", id="a-field-missing"
        ),
    ],
)
def test_from_env_rejects_a_bad_key(monkeypatch, raw, message):
    monkeypatch.setenv("SPREADSHEET_ID", "sheet-id")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_JSON", raw)
    with pytest.raises(SheetsError, match=message):
        Sheets.from_env()


def test_from_env_rejects_a_missing_file(monkeypatch, tmp_path):
    monkeypatch.setenv("SPREADSHEET_ID", "sheet-id")
    monkeypatch.setenv("GOOGLE_SERVICE_ACCOUNT_FILE", str(tmp_path / "missing.json"))
    with pytest.raises(SheetsError, match="service account key: "):
        Sheets.from_env()


def test_token_exchanges_the_jwt_once_and_keeps_it_until_it_expires(info, urlopen, frozen_now):
    urlopen.side_effect = [
        response({"access_token": "tok", "expires_in": 3600}),
        response({"access_token": "tok2"}),
    ]
    s = Sheets("sheet-id", info)
    assert s.token() == "tok"
    assert s.token() == "tok"
    urlopen.assert_called_once()
    (req,) = urlopen.call_args.args
    assert req.full_url == info["token_uri"]
    assert (
        b"grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer&assertion=" in req.data
    )
    s._expires = frozen_now.timestamp() + 30  # about to expire
    assert s.token() == "tok2"
    assert urlopen.call_count == 2


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        pytest.param(
            http_error(401, b"invalid_grant"), "token: HTTP 401 b'invalid_grant'", id="refused"
        ),
        pytest.param(
            urllib.error.URLError("no route"), "token: <urlopen error no route>", id="no-route"
        ),
    ],
)
def test_token_failures_are_sheets_errors(info, urlopen, failure, message):
    urlopen.side_effect = failure
    with pytest.raises(SheetsError, match=message):
        Sheets("sheet-id", info).token()


def test_call_sends_the_token_the_method_and_the_body(sheet, urlopen):
    urlopen.return_value = response({"values": [[1]]})
    assert sheet.call("POST", "/values:batchUpdate", {"fields": "x"}, {"data": []}) == {
        "values": [[1]]
    }
    (req,) = urlopen.call_args.args
    assert (req.get_method(), req.full_url) == (
        "POST",
        "https://sheets.googleapis.com/v4/spreadsheets/sheet-id/values:batchUpdate?fields=x",
    )
    assert req.get_header("Authorization") == "Bearer tok"
    assert json.loads(req.data) == {"data": []}
    assert urlopen.call_args.kwargs == {"timeout": 60}


@pytest.mark.parametrize("code", [429, 500, 502, 503])
def test_call_retries_a_rate_limit_or_a_server_error_with_growing_waits(
    sheet, urlopen, sleeps, code
):
    urlopen.side_effect = [http_error(code), http_error(code), response({"ok": 1})]
    assert sheet.call("GET", "") == {"ok": 1}
    assert sleeps == [5, 10]


def test_call_gives_up_after_four_attempts(sheet, urlopen, sleeps):
    urlopen.side_effect = lambda req, timeout: (_ for _ in ()).throw(
        http_error(503, b"backend")
    )  # a fresh body each attempt
    with pytest.raises(SheetsError, match="HTTP 503 at GET /x: backend"):
        sheet.call("GET", "/x")
    assert urlopen.call_count == 4
    assert sleeps == [5, 10, 15]


def test_call_does_not_retry_a_client_error_and_never_shows_the_token(sheet, urlopen, sleeps):
    urlopen.side_effect = http_error(403, b"The caller does not have permission")
    with pytest.raises(SheetsError) as exc_info:
        sheet.call("GET", "/values/A1")
    assert str(exc_info.value) == "HTTP 403 at GET /values/A1: The caller does not have permission"
    assert "tok" not in str(exc_info.value)
    assert sleeps == []


def test_call_retries_a_network_failure_then_gives_up(sheet, urlopen, sleeps):
    urlopen.side_effect = urllib.error.URLError("no route")
    with pytest.raises(SheetsError, match="GET /x: <urlopen error no route>"):
        sheet.call("GET", "/x")
    assert sleeps == [5, 10, 15]


@pytest.fixture
def api(sheet) -> Mock:
    """Replace the call method on the spreadsheet: the tab and value methods are tested through what they ask of it."""
    sheet.call = Mock()
    return sheet.call


PROPERTIES = {
    "sheets": [
        {"properties": {"sheetId": 7, "title": "Mentions", "gridProperties": {"rowCount": 1000}}}
    ]
}


def test_tabs_are_read_once(sheet, api):
    api.return_value = PROPERTIES
    assert sheet.tabs() == {"Mentions": {"id": 7, "rows": 1000}}
    assert sheet.tabs() == {"Mentions": {"id": 7, "rows": 1000}}
    api.assert_called_once_with(
        "GET",
        "",
        {"fields": "properties.locale,sheets.properties(sheetId,title,gridProperties.rowCount)"},
    )


def test_formula_separators_follow_the_locale_of_the_spreadsheet(sheet, api):
    api.return_value = {"properties": {"locale": "pt_BR"}, **PROPERTIES}
    assert sheet.formula_separators() == (";", ",")
    assert sheet.locale == "pt_BR"
    api.assert_called_once()  # read with the tabs, once


def test_formula_separators_default_to_en_us_when_the_locale_is_missing(sheet, api):
    api.return_value = PROPERTIES
    assert sheet.formula_separators() == (",", ".")


@pytest.mark.parametrize(
    ("locale", "comma"),
    [
        pytest.param("pt_BR", True, id="portuguese"),
        pytest.param("de_DE", True, id="german"),
        pytest.param("en_ZA", True, id="south-african-english-is-the-exception"),
        pytest.param("en_US", False, id="us-english"),
        pytest.param("es_MX", False, id="mexican-spanish-is-the-exception"),
        pytest.param("de_CH", False, id="swiss-german-is-the-exception"),
        pytest.param("ja_JP", False, id="japanese"),
        pytest.param("", False, id="unset"),
    ],
)
def test_decimal_comma(locale, comma):
    assert decimal_comma(locale) is comma


def test_ensure_tab_creates_a_missing_tab_and_forgets_the_cached_list(sheet, api, capsys):
    api.return_value = PROPERTIES
    assert sheet.ensure_tab("Mentions") is False
    assert sheet.ensure_tab("Log") is True
    assert api.call_args_list[-1].args == ("POST", ":batchUpdate")
    assert api.call_args_list[-1].kwargs == {
        "body": {"requests": [{"addSheet": {"properties": {"title": "Log"}}}]}
    }
    assert sheet._tabs is None
    assert "spreadsheet: created the tab 'Log'" in capsys.readouterr().err


def test_ensure_rows_grows_the_grid_with_a_margin_only_when_needed(sheet, api):
    api.return_value = PROPERTIES
    sheet.ensure_rows("Mentions", 1000)
    assert api.call_count == 1  # the properties only
    sheet.ensure_rows("Mentions", 1001)
    assert api.call_args.kwargs == {
        "body": {
            "requests": [{"appendDimension": {"sheetId": 7, "dimension": "ROWS", "length": 201}}]
        }
    }
    assert sheet.tabs()["Mentions"]["rows"] == 1201


def test_delete_rows_and_hide_columns_address_the_tab_by_its_id(sheet, api):
    api.return_value = PROPERTIES
    sheet.delete_rows("Mentions", 1, 4)
    assert api.call_args.kwargs["body"] == {
        "requests": [
            {
                "deleteDimension": {
                    "range": {"sheetId": 7, "dimension": "ROWS", "startIndex": 1, "endIndex": 4}
                }
            }
        ]
    }
    assert sheet.tabs()["Mentions"]["rows"] == 997
    sheet.hide_columns("Mentions", 13, 15)
    assert api.call_args.kwargs["body"] == {
        "requests": [
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": 7,
                        "dimension": "COLUMNS",
                        "startIndex": 13,
                        "endIndex": 15,
                    },
                    "properties": {"hiddenByUser": True},
                    "fields": "hiddenByUser",
                }
            }
        ]
    }


def test_decorations_are_the_banding_ids_and_the_rule_count_of_the_tab(sheet, api):
    api.side_effect = [
        PROPERTIES,
        {
            "sheets": [
                {
                    "properties": {"sheetId": 7},
                    "bandedRanges": [{"bandedRangeId": 11}, {"bandedRangeId": 12}],
                    "conditionalFormats": [{"ranges": []}],
                },
                {"properties": {"sheetId": 8}, "bandedRanges": [{"bandedRangeId": 13}]},
            ]
        },
    ]
    assert sheet.decorations("Mentions") == ([11, 12], 1)
    assert (
        api.call_args.args[:2] == ("GET", "")
        and "bandedRanges.bandedRangeId" in api.call_args.args[2]["fields"]
    )
    api.side_effect = [{"sheets": [{"properties": {"sheetId": 8}}]}]
    assert sheet.decorations("Mentions") == ([], 0)  # a tab the answer leaves out has nothing


def test_batch_update_sends_the_requests_as_they_are_and_nothing_for_none(sheet, api):
    sheet.batch_update([{"mergeCells": {}}])
    api.assert_called_once_with("POST", ":batchUpdate", body={"requests": [{"mergeCells": {}}]})
    sheet.batch_update([])
    api.assert_called_once()


def test_read_asks_for_the_unformatted_values_of_the_quoted_range(sheet, api):
    api.return_value = {"values": [["a", 1.0]]}
    assert sheet.read("'All mentions'!A2:O") == [["a", 1.0]]
    api.assert_called_once_with(
        "GET", "/values/%27All%20mentions%27%21A2%3AO", {"valueRenderOption": "UNFORMATTED_VALUE"}
    )


def test_read_of_an_empty_range_is_empty(sheet, api):
    api.return_value = {}
    assert sheet.read("'Mentions'!A2:O") == []


def test_write_many_writes_raw_by_default_and_as_entered_for_formulas(sheet, api):
    sheet.write_many([("'M'!A1", [["cap"]]), ("'M'!F3:L3", [[1, 2]])])
    assert api.call_args.args == ("POST", "/values:batchUpdate")
    assert api.call_args.kwargs["body"] == {
        "valueInputOption": "RAW",
        "data": [
            {"range": "'M'!A1", "majorDimension": "ROWS", "values": [["cap"]]},
            {"range": "'M'!F3:L3", "majorDimension": "ROWS", "values": [[1, 2]]},
        ],
    }
    sheet.write("'M'!K3", [["=SUM(A1)"]], formulas=True)
    assert api.call_args.kwargs["body"]["valueInputOption"] == "USER_ENTERED"


def test_write_many_of_nothing_makes_no_call(sheet, api):
    sheet.write_many([])
    api.assert_not_called()
