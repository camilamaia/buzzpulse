"""judge.py: the context check reads the new mentions in batches, drops what is not about the topic, and fails open."""

from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from buzzpulse import judge
from buzzpulse.judge import BATCH, SCHEMA, Verdicts, ask, enabled, item, model, system_prompt


class FakeClient:
    """An API client whose beta.messages.create answers what the test queued, and records every request."""

    def __init__(self, answers: list) -> None:
        self.answers = list(answers)
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request: object) -> object:
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def reply(verdicts: list[dict], stop_reason: str = "end_turn") -> SimpleNamespace:
    """Build the response of one call: the verdicts as the JSON text block after a thinking block."""
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=json.dumps({"verdicts": verdicts})),
        ],
    )


def status_error(
    code: int, message: str = "nope", cls: type = anthropic.APIStatusError
) -> anthropic.APIStatusError:
    """Build the SDK error of an HTTP status, of the class the SDK raises for it."""
    response = httpx.Response(code, request=httpx.Request("POST", "https://api.anthropic.com"))
    return cls(message, response=response, body=None)


@pytest.fixture
def about(make_topic):
    """Configure the topic of TERMS=acme with what it is, so the judge reads it."""
    return make_topic(ABOUT="Acme, the cloud provider. Not the Acme Corporation of the cartoons")


@pytest.fixture
def fake(monkeypatch):
    """Replace the API client with a fake; the test queues the answers in fake.answers."""
    client = FakeClient([])
    monkeypatch.setattr(judge, "client", lambda: client)
    return client


@pytest.mark.parametrize(
    "name", ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_FEDERATION_RULE_ID"]
)
def test_enabled_by_a_credential_the_sdk_reads(monkeypatch, name):
    assert not enabled()
    monkeypatch.setenv(name, "x")
    assert enabled()


def test_model_defaults_and_is_overridden(monkeypatch):
    assert model() == "claude-opus-5-6"
    monkeypatch.setenv("JUDGE_MODEL", "claude-sonnet-5-6")
    assert model() == "claude-sonnet-5-6"


def test_system_prompt_names_the_topic_and_the_terms(about):
    text = system_prompt(about)
    assert "The topic: Acme, the cloud provider. Not the Acme Corporation of the cartoons" in text
    assert "The search terms: acme" in text
    assert "the post it answers follows it" in text


def test_item_shows_number_source_author_and_text(mention):
    m = mention(source="x", handle="@ann", author="Ann Lee", text="  hello\nworld  ")
    assert item(3, m) == "#3 · x · @ann (Ann Lee)\nhello\nworld"


def test_item_marks_a_reply_and_skips_a_repeated_author(mention):
    m = mention(source="x", handle="@ann", author="ann", extra={"reply": True})
    assert item(1, m).startswith("#1 · x · @ann · a reply\n")
    assert (
        item(1, mention(handle="", author="Outlet", text="")) == "#1 · bluesky · Outlet\n(no text)"
    )


def test_item_shows_the_post_a_reply_or_a_quote_answers(mention):
    m = mention(
        source="x",
        handle="@ann",
        author="ann",
        text="acme",
        extra={
            "reply": True,
            "reply_to": {"handle": "bob", "text": " which  host\ndo you use? "},
            "quote_of": {"handle": None, "text": ""},
        },
    )
    assert item(1, m) == (
        "#1 · x · @ann · a reply\nacme\nin reply to @bob: which host do you use?\nquoting a post: (no text)"
    )


def test_item_cuts_a_long_text(mention):
    assert len(item(1, mention(text="x" * 5000)).splitlines()[1]) == judge.TEXT_LIMIT
    answered = mention(extra={"reply_to": {"handle": "bob", "text": "y" * 5000}})
    assert len(item(1, answered).splitlines()[2]) == len("in reply to @bob: ") + judge.TEXT_LIMIT


def test_ask_sends_the_batch_and_reads_the_verdicts(about, mention, monkeypatch):
    monkeypatch.setenv("JUDGE_MODEL", "claude-sonnet-5-6")
    client = FakeClient(
        [reply([{"n": 1, "about": True, "why": "it"}, {"n": 2, "about": False, "why": "cartoon"}])]
    )
    verdicts = ask(client, about, [mention(text="acme cloud"), mention(text="acme anvil")])  # type: ignore[arg-type]
    assert verdicts == {1: (True, "it"), 2: (False, "cartoon")}
    (request,) = client.requests
    assert request["model"] == "claude-sonnet-5-6"
    assert request["fallbacks"] == "default"
    assert request["betas"] == ["server-side-fallback-2026-07-01"]
    assert request["output_config"] == {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": SCHEMA},
    }
    assert request["system"] == system_prompt(about)
    assert request["messages"] == [
        {
            "role": "user",
            "content": "#1 · bluesky · @ann.bsky.social (Ann)\nacme cloud\n\n#2 · bluesky · @ann.bsky.social (Ann)\nacme anvil",
        }
    ]


def test_ask_ignores_verdicts_outside_the_batch(about, mention):
    client = FakeClient(
        [reply([{"n": 0, "about": False, "why": ""}, {"n": 5, "about": False, "why": ""}])]
    )
    assert ask(client, about, [mention()]) == {}  # type: ignore[arg-type]


def test_ask_refuses_an_answer_that_stopped_early(about, mention):
    client = FakeClient([reply([], stop_reason="max_tokens")])
    with pytest.raises(ValueError, match="no usable answer: max_tokens"):
        ask(client, about, [mention()])  # type: ignore[arg-type]


def test_judge_sorts_the_mentions_and_keeps_the_ones_without_a_verdict(about, mention, fake):
    fake.answers = [reply([{"n": 2, "about": False, "why": "the cartoon company"}])]
    ms = [mention(url="u1"), mention(url="u2"), mention(url="u3")]
    assert judge.judge(about, ms) == Verdicts(
        kept=[ms[0], ms[2]], dropped=[(ms[1], "the cartoon company")], errors=[]
    )


def test_judge_reads_in_batches(about, mention, fake):
    fake.answers = [reply([]), reply([{"n": 1, "about": False, "why": "no"}])]
    ms = [mention(url=f"u{i}") for i in range(BATCH + 1)]
    out = judge.judge(about, ms)
    assert [len(r["messages"][0]["content"].split("\n\n")) for r in fake.requests] == [BATCH, 1]
    assert out.dropped == [(ms[BATCH], "no")] and len(out.kept) == BATCH


def test_judge_does_nothing_without_mentions(about, fake):
    assert judge.judge(about, []) == Verdicts()
    assert fake.requests == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            status_error(401, cls=anthropic.AuthenticationError),
            "judge: ANTHROPIC_API_KEY was refused",
        ),
        (
            status_error(429, cls=anthropic.RateLimitError),
            "judge: rate limited, the batch was kept",
        ),
        (status_error(500, "down"), "judge: HTTP 500: down"),
        (
            anthropic.APIConnectionError(
                request=httpx.Request("POST", "https://api.anthropic.com")
            ),
            "judge: Connection error.",
        ),
        (reply([], stop_reason="refusal"), "judge: no usable answer: refusal"),
        (
            SimpleNamespace(
                stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{}")]
            ),
            "judge: 'verdicts'",
        ),
    ],
)
def test_judge_keeps_the_batch_when_a_call_fails(about, mention, fake, error, message):
    fake.answers = [error, reply([{"n": 1, "about": False, "why": "no"}])]
    ms = [mention(url=f"u{i}") for i in range(BATCH + 1)]
    out = judge.judge(about, ms)
    assert out.errors == [message]
    assert out.kept == ms[:BATCH] and out.dropped == [(ms[BATCH], "no")]


def test_client_reads_the_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    assert isinstance(judge.client(), anthropic.Anthropic)
