"""Sending to Slack: one channel, through its incoming webhook or chat.postMessage with the token of the environment.

Credentials in the .env (read from the current directory) or the environment, one of two options:
  SLACK_WEBHOOK_URL   incoming webhook of the app, or a Workflow Builder webhook
                      (the workflow needs a variable named "text"; it shows the text
                      literally, so the messages go as plain text with bare URLs. The
                      variables "header" and "body", the first line and the rest, let
                      the workflow's template format the header itself)
  SLACK_BOT_TOKEN (xoxb-...) or SLACK_USER_TOKEN (xoxp-..., posts as you) + SLACK_CHANNEL_ID
                      chat.postMessage
A topic can have its own channel or webhook (TOPIC_<NAME>_SLACK_CHANNEL_ID,
TOPIC_<NAME>_SLACK_WEBHOOK_URL, see topics.py); the token is the same. Stdlib only.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from buzzpulse.errors import SlackError
from buzzpulse.sinks.slack_messages import TRIGGER_WEBHOOK, format_for

__all__ = ["Slack"]


class Slack:
    """Send messages to one channel: through its incoming webhook, or chat.postMessage with the token of the environment.

    The token is SLACK_BOT_TOKEN, or SLACK_USER_TOKEN (a user token posts as the person).
    """

    def __init__(self, channel: str | None, webhook: str | None) -> None:
        """Bind to the channel (with the token of the environment) or the webhook; SlackError when neither is usable."""
        self.token = os.environ.get("SLACK_BOT_TOKEN") or os.environ.get("SLACK_USER_TOKEN")
        self.channel = channel
        self.webhook = webhook
        self.format = (
            "mrkdwn" if self.token else format_for(webhook)
        )  # what the destination renders
        if not (webhook or (self.token and channel)):
            raise SlackError(
                "set SLACK_WEBHOOK_URL, or SLACK_BOT_TOKEN (or SLACK_USER_TOKEN) and SLACK_CHANNEL_ID, "
                "in the .env (or the topic's own, see .env.example)"
            )

    def post(self, text: str, unfurl: bool) -> None:
        """Send one message; waits out Retry-After on 429."""
        if self.token:
            url = "https://slack.com/api/chat.postMessage"
            payload = {
                "channel": self.channel,
                "text": text,
                "unfurl_links": unfurl,
                "unfurl_media": unfurl,
            }
            headers = {
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json; charset=utf-8",
            }
        else:
            url = self.webhook
            payload = {"text": text, "unfurl_links": unfurl, "unfurl_media": unfurl}
            if TRIGGER_WEBHOOK in url:
                # Also the first line and the rest apart, for a workflow whose message template puts
                # its own formatting (bold) on a "header" variable; a workflow with only "text" ignores them.
                head, _, rest = text.partition("\n")
                payload.update(header=head, body=rest.lstrip("\n"))
            headers = {"Content-Type": "application/json; charset=utf-8"}
        body = json.dumps(payload).encode()
        for attempt in range(4):
            req = urllib.request.Request(url, data=body, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    out = resp.read().decode()
                if self.token:
                    data = json.loads(out)
                    if not data.get("ok"):
                        raise SlackError(f"Slack refused: {data.get('error')}")
                return
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    time.sleep(int(e.headers.get("Retry-After", "5")))
                    continue
                raise SlackError(f"HTTP {e.code} from Slack: {e.read()[:300]!r}") from e
        raise SlackError("gave up sending after 4 attempts")
