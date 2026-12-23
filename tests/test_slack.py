"""sinks/slack.py: the credentials, the two ways of posting, the Retry-After wait and the errors, with urlopen replaced."""

from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import Mock

import pytest

from buzzpulse.errors import SlackError
from buzzpulse.sinks import slack
from buzzpulse.sinks.slack import Slack

WEBHOOK = "https://hooks.slack.com/services/T/B/x"


@pytest.fixture
def urlopen(monkeypatch) -> Mock:
    mock = Mock()
    mock.return_value = io.BytesIO(b'{"ok": true}')
    monkeypatch.setattr(slack.urllib.request, "urlopen", mock)
    return mock


@pytest.fixture
def sleeps(monkeypatch) -> list[float]:
    slept: list[float] = []
    monkeypatch.setattr(slack.time, "sleep", slept.append)
    return slept


def http_error(code: int, body: bytes = b"", headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(WEBHOOK, code, "nope", headers or {}, io.BytesIO(body))  # type: ignore[arg-type]


def test_a_webhook_is_enough():
    s = Slack(None, WEBHOOK)
    assert (s.token, s.channel, s.webhook, s.format) == (None, None, WEBHOOK, "mrkdwn")


def test_a_workflow_webhook_posts_plain_text():
    assert Slack(None, "https://hooks.slack.com/triggers/T/x").format == "plain"


@pytest.mark.parametrize("variable", ["SLACK_BOT_TOKEN", "SLACK_USER_TOKEN"])
def test_a_token_of_the_environment_with_a_channel_is_enough(monkeypatch, variable):
    monkeypatch.setenv(variable, "xox-1")
    s = Slack("C1", None)
    assert (s.token, s.channel, s.format) == ("xox-1", "C1", "mrkdwn")


@pytest.mark.parametrize(
    ("variables", "channel"),
    [
        pytest.param({}, "C1", id="a-channel-without-a-token"),
        pytest.param({"SLACK_BOT_TOKEN": "xoxb-1"}, None, id="a-token-without-a-channel"),
        pytest.param({}, None, id="nothing"),
    ],
)
def test_neither_a_webhook_nor_a_token_with_a_channel_is_an_error(monkeypatch, variables, channel):
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(SlackError, match="set SLACK_WEBHOOK_URL, or SLACK_BOT_TOKEN"):
        Slack(channel, None)


def test_post_through_the_webhook_sends_the_text_and_the_unfurl_flags(urlopen):
    Slack(None, WEBHOOK).post("hello", unfurl=True)
    (req,) = urlopen.call_args.args
    assert req.full_url == WEBHOOK
    assert json.loads(req.data) == {"text": "hello", "unfurl_links": True, "unfurl_media": True}
    assert req.get_header("Authorization") is None
    assert urlopen.call_args.kwargs == {"timeout": 30}


def test_post_through_a_workflow_webhook_adds_the_header_and_the_body(urlopen):
    Slack(None, "https://hooks.slack.com/triggers/T/1/x").post(
        "head\nmetrics\n\ntext\nurl", unfurl=False
    )
    (req,) = urlopen.call_args.args
    assert json.loads(req.data) == {
        "text": "head\nmetrics\n\ntext\nurl",
        "header": "head",
        "body": "metrics\n\ntext\nurl",
        "unfurl_links": False,
        "unfurl_media": False,
    }


def test_post_with_a_token_calls_chat_post_message_for_the_channel(monkeypatch, urlopen):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-1")
    Slack("C1", None).post("hello", unfurl=False)
    (req,) = urlopen.call_args.args
    assert req.full_url == "https://slack.com/api/chat.postMessage"
    assert req.get_header("Authorization") == "Bearer xoxb-1"
    assert json.loads(req.data) == {
        "channel": "C1",
        "text": "hello",
        "unfurl_links": False,
        "unfurl_media": False,
    }


def test_post_with_a_token_reads_the_refusal_in_the_answer(monkeypatch, urlopen):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-1")
    urlopen.return_value = io.BytesIO(b'{"ok": false, "error": "channel_not_found"}')
    with pytest.raises(SlackError, match="Slack refused: channel_not_found"):
        Slack("C1", None).post("hello", unfurl=False)


def test_post_waits_retry_after_on_a_rate_limit(urlopen, sleeps):
    urlopen.side_effect = [http_error(429, headers={"Retry-After": "7"}), io.BytesIO(b"ok")]
    Slack(None, WEBHOOK).post("hello", unfurl=False)
    assert sleeps == [7]
    assert urlopen.call_count == 2


def test_post_gives_up_on_the_fourth_rate_limit(urlopen, sleeps):
    urlopen.side_effect = http_error(429, b"slow down")
    with pytest.raises(SlackError, match="HTTP 429 from Slack: b'slow down'"):
        Slack(None, WEBHOOK).post("hello", unfurl=False)
    assert sleeps == [5, 5, 5]  # no Retry-After: five seconds


def test_post_does_not_retry_another_http_error(urlopen, sleeps):
    urlopen.side_effect = http_error(404, b"no_service")
    with pytest.raises(SlackError, match="HTTP 404 from Slack: b'no_service'"):
        Slack(None, WEBHOOK).post("hello", unfurl=False)
    assert sleeps == []
    assert urlopen.call_count == 1
