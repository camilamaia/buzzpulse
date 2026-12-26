"""The context check: a model reads each new mention and says whether it is about the topic.

A keyword search brings everything with the words in it: the lender with the same
name, the laptop, the geographic coordinate, the PC brand. The exclusion patterns
catch the cases known in advance; the judge reads the rest. It runs when
ANTHROPIC_API_KEY is set, for the topics that have an ABOUT (what the topic is, in a
sentence or two, with what it is not), on the new mentions only, before they go to the
tab and to Slack. ANTHROPIC_AUTH_TOKEN or the workload identity federation variables
(ANTHROPIC_FEDERATION_RULE_ID and the rest) turn it on too: the SDK reads them itself. What it drops goes to the topic's dropped tab with the reason, and
is not read again.

The judge fails open: when a call fails or an answer cannot be read, its mentions are
kept and the error goes to the run's log row. A reader loses seconds on a wrong keep
and a mention on a wrong drop.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

import anthropic

from buzzpulse.topics import Topic

__all__ = [
    "BATCH",
    "CREDENTIALS",
    "MAX_TOKENS",
    "MODEL",
    "SCHEMA",
    "Verdicts",
    "ask",
    "client",
    "enabled",
    "excerpt",
    "item",
    "judge",
    "model",
    "names",
    "system_prompt",
]

MODEL = "claude-opus-5-6"  # JUDGE_MODEL overrides it
BATCH = 20  # mentions per call
MAX_TOKENS = 8000  # thinking and the verdicts of one batch
TEXT_LIMIT = 1500  # characters of a mention shown to the judge
AROUND = 200  # characters kept on each side of the topic's name in a long Article
SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "about": {"type": "boolean"},
                    "why": {"type": "string"},
                },
                "required": ["n", "about", "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}


@dataclass
class Verdicts:
    """What the judge decided: the mentions kept, the ones dropped with the reason, and the errors of the calls that failed."""

    kept: list[dict] = field(default_factory=list)
    dropped: list[tuple[dict, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


CREDENTIALS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_FEDERATION_RULE_ID",  # workload identity federation: the SDK exchanges a JWT itself
)


def enabled() -> bool:
    """Whether the judge runs: a credential the SDK reads is in the environment (an API key, a token or a federation rule)."""
    return any(os.environ.get(name) for name in CREDENTIALS)


def model() -> str:
    """Name the model the judge uses: JUDGE_MODEL, or the default."""
    return os.environ.get("JUDGE_MODEL") or MODEL


def client() -> anthropic.Anthropic:
    """Open the API client, which reads its credential from the environment."""
    return anthropic.Anthropic()


def system_prompt(topic: Topic) -> str:
    """Tell the judge the task and the topic."""
    terms = ", ".join(topic.terms)
    return (
        "You check the results of a keyword search for mentions of a topic, collected from "
        "social networks, forums and the press. For each item, say whether it is about the topic.\n\n"
        f"The topic: {topic.about}\n"
        f"The search terms: {terms}\n\n"
        "An item is about the topic when it refers to it, however briefly and in any language: "
        "the thing itself, its products, prices, outages or incidents, its people, its parent "
        "company or subsidiaries in connection with it, a reply to its account, a link to its site. "
        "An item is not about the topic when the words mean something else: another company, "
        "product or brand with the same name, the ordinary meaning of the word, a place, a person, "
        "a model number. When an item is a reply or a quote, the post it answers follows it: "
        "judge the item by what it means in that conversation.\n\n"
        "When the text alone cannot tell and nothing in it points elsewhere, say it is about the "
        "topic: a wrong drop hides a real mention from the readers, a wrong keep costs them a few "
        "seconds. Give every item a verdict, with a reason of at most twelve words."
    )


def names(topic: Topic) -> re.Pattern[str]:
    """Build the regex of the words the topic's terms are made of (`acme.io`, `acmeio`: acme, acmeio), to find where a long text names the topic."""
    found = {w.lower() for t in topic.terms for w in re.findall(r"[^\W\d_]{3,}", t)}
    words = sorted(found, key=lambda w: (-len(w), w))  # the longest first, so acmeio wins over acme
    return re.compile(r"\b(?:" + "|".join(map(re.escape, words)) + r")", re.I)


def excerpt(text: str, pattern: re.Pattern[str] | None, limit: int | None = None) -> str:
    """Cut a long text to about `limit` characters (TEXT_LIMIT): half of it the opening, then the passages around each place `pattern` matches, joined by an ellipsis, until the limit is reached.

    An Article matched the search on its body, so the judge must see where the body
    names the topic, which the opening alone may not reach. Without a pattern, or
    when it matches nowhere past the opening, the opening is all there is.
    """
    limit = TEXT_LIMIT if limit is None else limit
    text = " ".join(text.split())
    if len(text) <= limit or pattern is None:
        return text[:limit]
    head = text[: limit // 2]
    parts, end = [head], len(head)
    for m in pattern.finditer(text, end):
        if sum(map(len, parts)) >= limit:
            break
        start = max(end, m.start() - AROUND)
        parts.append(text[start : m.end() + AROUND])
        end = m.end() + AROUND
    return " … ".join(parts) if len(parts) > 1 else text[:limit]


def item(n: int, m: dict, pattern: re.Pattern[str] | None = None) -> str:
    """One mention as the judge reads it: its number, source, author and text, then the Article it is (cut around where it names the topic, by `pattern`), and the post it replies to or quotes, when known."""
    extra = m.get("extra") or {}
    head = [f"#{n}", m.get("source") or "?"]
    handle, author = m.get("handle") or "", m.get("author") or ""
    if handle and author and handle.lstrip("@") != author:
        head.append(f"{handle} ({author})")
    elif handle or author:
        head.append(handle or author)
    if extra.get("reply"):
        head.append("a reply")
    text = (m.get("text") or "").strip()[:TEXT_LIMIT]
    lines = [" · ".join(head), text or "(no text)"]
    art = extra.get("article")
    if art:
        title = " ".join((art.get("title") or "").split())
        body = excerpt(art.get("text") or "", pattern)
        lines.append(
            f"an Article titled {title!r}: {body or '(no text)'}"
            if title
            else f"an Article: {body or '(no text)'}"
        )
    for key, label in (("reply_to", "in reply to"), ("quote_of", "quoting")):
        ref = extra.get(key)
        if ref:
            who = f"@{ref['handle']}" if ref.get("handle") else "a post"
            quoted = " ".join((ref.get("text") or "").split())[:TEXT_LIMIT]
            lines.append(f"{label} {who}: {quoted or '(no text)'}")
    return "\n".join(lines)


def ask(cl: anthropic.Anthropic, topic: Topic, batch: list[dict]) -> dict[int, tuple[bool, str]]:
    """One call for a batch: the verdicts by item number (counted from 1). ValueError when the answer cannot be read."""
    pattern = names(topic)
    response = cl.beta.messages.create(
        model=model(),
        max_tokens=MAX_TOKENS,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # a declined request is retried on another model, server-side
        system=system_prompt(topic),
        messages=[
            {
                "role": "user",
                "content": "\n\n".join(item(n, m, pattern) for n, m in enumerate(batch, 1)),
            }
        ],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": SCHEMA},
        },
    )
    if response.stop_reason != "end_turn":
        raise ValueError(f"no usable answer: {response.stop_reason}")
    text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
    verdicts = json.loads(text)["verdicts"]
    return {
        int(v["n"]): (bool(v["about"]), str(v["why"]))
        for v in verdicts
        if 1 <= int(v["n"]) <= len(batch)
    }


def judge(topic: Topic, mentions: list[dict]) -> Verdicts:
    """Read the mentions in batches and sort them into kept and dropped; a batch whose call fails is kept whole."""
    out = Verdicts()
    if not mentions:
        return out
    cl = client()
    for start in range(0, len(mentions), BATCH):
        batch = mentions[start : start + BATCH]
        try:
            verdicts = ask(cl, topic, batch)
        except anthropic.AuthenticationError:
            out.errors.append("judge: ANTHROPIC_API_KEY was refused")
            out.kept.extend(batch)
            continue
        except anthropic.RateLimitError:
            out.errors.append("judge: rate limited, the batch was kept")
            out.kept.extend(batch)
            continue
        except anthropic.APIStatusError as e:
            out.errors.append(f"judge: HTTP {e.status_code}: {e.message}"[:300])
            out.kept.extend(batch)
            continue
        except anthropic.APIConnectionError as e:
            out.errors.append(f"judge: {e}"[:300])
            out.kept.extend(batch)
            continue
        except (ValueError, KeyError, TypeError) as e:  # the answer was not the JSON asked for
            out.errors.append(f"judge: {e}"[:300])
            out.kept.extend(batch)
            continue
        for n, m in enumerate(batch, 1):
            about, why = verdicts.get(n, (True, ""))  # an item without a verdict is kept
            if about:
                out.kept.append(m)
            else:
                out.dropped.append((m, why))
    return out
